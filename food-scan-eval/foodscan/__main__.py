"""Command line entry point: python -m foodscan <command> ..."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor

from . import images
from .dataset import DatasetError, load_dataset
from .report import write_items, write_photos, write_summary
from .scanner import ClaudeScanner, MockScanner
from .scoring import score_prediction, summarise

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# The model Centile's food scan runs on in production, so results describe the real feature.
DEFAULT_MODEL = "claude-sonnet-5-5"


def _load(path: str):
    try:
        return load_dataset(path)
    except DatasetError as e:
        sys.exit(f"Dataset problem: {e}")


def cmd_check(args) -> int:
    ds = _load(args.dataset)
    n_items = sum(len(p.items) for p in ds.photos)
    print(f"{ds.name}: {len(ds.photos)} photos, {n_items} labelled items, {len(ds.foods)} foods in foods.csv")
    if ds.is_placeholder:
        print("Marked as PLACEHOLDER data.")
    located = [p.path for p in ds.photos if os.path.exists(p.path) and images.has_location(p.path)]
    for path in located:
        print(f"WARNING: {path} has GPS location in its metadata. Run `python -m foodscan strip {args.dataset}` before committing.")
    for w in ds.warnings:
        print(f"warning: {w}")
    return 1 if located else 0


def cmd_strip(args) -> int:
    ds = _load(args.dataset)
    changed = [p.path for p in ds.photos if os.path.exists(p.path) and images.strip_metadata(p.path)]
    print(f"Removed metadata from {len(changed)} of {len(ds.photos)} photos.")
    return 0


def _run_dir(args, scanner_name: str, dataset_name: str) -> str:
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    slug = re.sub(r"[^a-zA-Z0-9.-]+", "-", f"{stamp}_{dataset_name}_{scanner_name}")
    path = os.path.join(args.out, slug)
    os.makedirs(path, exist_ok=True)
    return path


def cmd_run(args) -> int:
    ds = _load(args.dataset)
    if not ds.photos:
        sys.exit("No labelled photos in this dataset yet.")
    prompt_path = args.prompt
    with open(prompt_path, encoding="utf-8") as f:
        system_prompt = f.read().strip()

    if args.mock:
        scanner = MockScanner(ds)
    else:
        model = args.model or os.environ.get("FOODSCAN_MODEL") or DEFAULT_MODEL
        scanner = ClaudeScanner(model, system_prompt, effort=args.effort)

    photos = ds.photos[: args.limit] if args.limit else ds.photos
    run_dir = _run_dir(args, scanner.name, ds.name)
    meta = {
        "dataset": ds.name,
        "scanner": scanner.name,
        "prompt": os.path.relpath(prompt_path, HERE),
        "effort": args.effort,
        "repeats": args.repeats,
        "placeholder": ds.is_placeholder,
        "started_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
    }
    with open(os.path.join(run_dir, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)

    jobs = [(p, r) for p in photos for r in range(args.repeats)]

    def work(job):
        photo, repeat = job
        image, media_type = images.prepare(photo.path)
        out = scanner.scan(image, media_type, photo)
        return {
            "photo_id": photo.photo_id,
            "repeat": repeat,
            "scanner": scanner.name,
            "error": out.error,
            "stop_reason": out.stop_reason,
            "latency_s": round(out.latency_s, 3),
            "input_tokens": out.input_tokens,
            "output_tokens": out.output_tokens,
            "items": [i.model_dump() for i in out.result.items] if out.result else [],
            "notes": out.result.notes if out.result else "",
        }

    print(f"Scanning {len(jobs)} image(s) with {scanner.name} ...")
    with ThreadPoolExecutor(max_workers=max(1, args.concurrency)) as pool:
        records = list(pool.map(work, jobs))
    with open(os.path.join(run_dir, "predictions.jsonl"), "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r) + "\n")

    _score(run_dir, ds, meta, records)
    return 0


def _score(run_dir: str, ds, meta: dict, records: list[dict]) -> None:
    photos, items = [], []
    for r in records:
        ps, its = score_prediction(ds, r)
        photos.append(ps)
        items.extend(its)
    summary = summarise(photos, items)
    write_items(os.path.join(run_dir, "items.csv"), items)
    write_photos(os.path.join(run_dir, "photos.csv"), photos)
    print(write_summary(run_dir, meta, summary, items, ds.warnings))
    print(f"Saved to {run_dir}")


def cmd_score(args) -> int:
    """Re-score saved predictions (free: no API calls). Useful after fixing a label or alias."""
    with open(os.path.join(args.run_dir, "meta.json"), encoding="utf-8") as f:
        meta = json.load(f)
    with open(os.path.join(args.run_dir, "predictions.jsonl"), encoding="utf-8") as f:
        records = [json.loads(line) for line in f if line.strip()]
    ds = _load(args.dataset or os.path.join(HERE, "datasets", meta["dataset"]))
    _score(args.run_dir, ds, meta, records)
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="foodscan", description="Food photo scan evaluation")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("check", help="validate a dataset and look for photos with GPS metadata")
    c.add_argument("dataset")
    c.set_defaults(fn=cmd_check)

    s = sub.add_parser("strip", help="remove metadata (including GPS) from a dataset's photos, in place")
    s.add_argument("dataset")
    s.set_defaults(fn=cmd_strip)

    r = sub.add_parser("run", help="scan every photo and score the results")
    r.add_argument("dataset")
    r.add_argument("--model", help=f"model id to test (default {DEFAULT_MODEL}, or set FOODSCAN_MODEL)")
    r.add_argument("--prompt", default=os.path.join(HERE, "prompts", "scan_v1.md"))
    r.add_argument("--effort", choices=["low", "medium", "high", "xhigh", "max"])
    r.add_argument("--repeats", type=int, default=1, help="scan each photo N times to measure consistency")
    r.add_argument("--limit", type=int, help="only the first N photos (for a cheap smoke test)")
    r.add_argument("--concurrency", type=int, default=4)
    r.add_argument("--out", default=os.path.join(HERE, "results"))
    r.add_argument("--mock", action="store_true", help="fake scanner: tests the pipeline, no API key or cost")
    r.set_defaults(fn=cmd_run)

    sc = sub.add_parser("score", help="re-score a saved run without calling the API")
    sc.add_argument("run_dir")
    sc.add_argument("--dataset")
    sc.set_defaults(fn=cmd_score)

    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
