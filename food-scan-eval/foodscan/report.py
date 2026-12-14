"""Write per-item, per-photo and summary files for a run."""

from __future__ import annotations

import csv
import json
import os

from .scoring import ItemScore, PhotoScore

PLACEHOLDER_BANNER = (
    "> **NOT REAL RESULTS.** This run used placeholder data and/or the mock scanner. "
    "The numbers only show that the pipeline works end to end. They say nothing about any model."
)


def _pct(x):
    return "n/a" if x is None else f"{x * 100:.1f}%"


def _num(x, digits=1):
    return "n/a" if x is None else f"{x:.{digits}f}"


def _secs(x):
    return "n/a" if x is None else f"{x:.1f}s"


def _ci(ci):
    return "" if not ci else f" (95% CI {ci[0] * 100:.1f}-{ci[1] * 100:.1f}%)"


def write_items(path: str, items: list[ItemScore]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["photo", "repeat", "label_food", "predicted_food", "match_score", "visible", "true_grams", "pred_grams", "pct_error"])
        for i in items:
            w.writerow([
                i.photo_id, i.repeat, i.label_food, i.predicted_food or "", i.match_score if i.match_score is not None else "",
                "yes" if i.visible else "no", i.true_grams, i.pred_grams if i.pred_grams is not None else "",
                f"{i.pct_error:.3f}" if i.pct_error is not None else "",
            ])


def write_photos(path: str, photos: list[PhotoScore]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["photo", "repeat", "tags", "error", "tp", "fn", "fp", "extra_items", "true_kcal", "model_kcal", "grounded_kcal", "latency_s"])
        for p in photos:
            w.writerow([
                p.photo_id, p.repeat, ";".join(p.tags), p.error or "", p.tp, p.fn, p.fp, ";".join(p.false_positives),
                _num(p.true_total.kcal if p.true_total else None, 0),
                _num(p.model_total.kcal if p.model_total else None, 0),
                _num(p.grounded_total.kcal if p.grounded_total else None, 0),
                f"{p.latency_s:.2f}",
            ])


def write_summary(run_dir: str, meta: dict, summary: dict, items: list[ItemScore], warnings: list[str]) -> str:
    with open(os.path.join(run_dir, "summary.json"), "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "summary": summary, "warnings": warnings}, f, indent=2)

    s = summary
    ident, portion = s["identification"], s["portion"]
    model_kcal, grounded_kcal = s["plate_calories_model"], s["plate_calories_grounded"]
    lines = []
    if meta.get("placeholder") or meta.get("scanner") == "mock":
        lines += [PLACEHOLDER_BANNER, ""]
    lines += [
        f"# Food scan eval: {meta['dataset']} / {meta['scanner']}",
        "",
        f"Prompt `{meta['prompt']}`, effort {meta.get('effort') or 'default'}, "
        f"{s['photos']} photos x {meta['repeats']} run(s) = {s['scans']} scans, {s['failed_scans']} failed. Run at {meta['started_at']}.",
        "",
        "| Question | Metric | Result |",
        "|---|---|---|",
        f"| Did it name the right foods? | F1 (precision / recall) | {_pct(ident['f1'])}{_ci(ident['f1_ci95'])} ({_pct(ident['precision'])} / {_pct(ident['recall'])}) |",
        f"| How close were the grams? | Mean abs % error on correctly named foods | {_pct(portion.get('mape'))}{_ci(portion.get('mape_ci95'))} |",
        f"| | Median abs % error / within 20% | {_pct(portion.get('median_ape'))} / {_pct(portion.get('within_20pct'))} |",
        f"| | Bias (+ means overestimates) | {_pct(portion.get('bias'))} |",
        f"| How close were plate calories? (model's own numbers) | Mean abs % error | {_pct(model_kcal.get('mape'))}{_ci(model_kcal.get('mape_ci95'))}, bias {_pct(model_kcal.get('bias'))}, within 20%: {_pct(model_kcal.get('within_20pct'))} |",
        f"| ...grounded in the food database | Mean abs % error | {_pct(grounded_kcal.get('mape'))}{_ci(grounded_kcal.get('mape_ci95'))}, bias {_pct(grounded_kcal.get('bias'))}, within 20%: {_pct(grounded_kcal.get('within_20pct'))} |",
    ]
    for which, label in (("plate_macro_mae_grams_model", "model"), ("plate_macro_mae_grams_grounded", "grounded")):
        m = s[which]
        lines.append(f"| Plate macros, mean abs error ({label}) | protein / carbs / fat | {_num(m['protein_g'])} g / {_num(m['carbs_g'])} g / {_num(m['fat_g'])} g |")
    lines.append(f"| Speed and size | p50 / p95 latency, tokens in / out per scan | {_secs(s['latency_s']['p50'])} / {_secs(s['latency_s']['p95'])}, {_num(s['tokens_per_scan']['input'], 0)} / {_num(s['tokens_per_scan']['output'], 0)} |")
    if s["consistency"]:
        c = s["consistency"]
        lines.append(f"| Run-to-run wobble | Mean / max coefficient of variation of plate kcal | {_pct(c['mean_cv_kcal'])} / {_pct(c['max_cv_kcal'])} |")

    if s["by_tag"]:
        lines += ["", "## By photo tag", "", "| Tag | Photos | F1 | Portion MAPE | Plate kcal MAPE (model) | Plate kcal MAPE (grounded) |", "|---|---|---|---|---|---|"]
        for tag, t in s["by_tag"].items():
            lines.append(f"| {tag} | {t['photos']} | {_pct(t['f1'])} | {_pct(t['portion_mape'])} | {_pct(t['plate_kcal_mape_model'])} | {_pct(t['plate_kcal_mape_grounded'])} |")

    worst_by_item = {}
    for i in items:
        if i.pct_error is None:
            continue
        key = (i.photo_id, i.label_food)
        if key not in worst_by_item or abs(i.pct_error) > abs(worst_by_item[key].pct_error):
            worst_by_item[key] = i
    worst = sorted(worst_by_item.values(), key=lambda i: -abs(i.pct_error))[:8]
    if worst:
        lines += ["", "## Biggest portion misses", "", "| Photo | Food | True g | Estimated g | Error |", "|---|---|---|---|---|"]
        for i in worst:
            lines.append(f"| {i.photo_id} | {i.label_food} (called \"{i.predicted_food}\") | {i.true_grams:g} | {i.pred_grams:g} | {_pct(i.pct_error)} |")

    missed = {}
    for i in items:
        if i.pred_grams is None and i.visible:
            missed[(i.photo_id, i.label_food)] = missed.get((i.photo_id, i.label_food), 0) + 1
    if missed:
        lines += ["", f"## Missed foods ({sum(missed.values())} misses)", ""]
        lines += [f"- {pid}: {food}" + (f" (missed in {n} runs)" if n > 1 else "") for (pid, food), n in list(missed.items())[:20]]

    if warnings:
        lines += ["", "## Dataset warnings", ""] + [f"- {w}" for w in warnings]

    text = "\n".join(lines) + "\n"
    with open(os.path.join(run_dir, "summary.md"), "w", encoding="utf-8") as f:
        f.write(text)
    return text
