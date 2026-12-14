"""Turn predictions into numbers.

Three questions, scored separately so a failure can be traced to its cause:

1. Identification - did it name the right foods? (precision / recall / F1)
2. Portion size   - for foods it named correctly, how far off were the grams?
3. Nutrition      - how far off is the plate's calorie and macro total?
   * model:    the model's own calorie/macro numbers
   * grounded: the model's grams x the reference per-100 g values in foods.csv.
     This mimics an app that looks foods up in a real database (like Centile)
     and isolates portion error from the model's nutrition knowledge.
"""

from __future__ import annotations

import math
import random
import statistics
from collections import defaultdict
from dataclasses import dataclass, field

from .dataset import food_for
from .matching import match
from .schema import Dataset, Nutrition

WITHIN = 0.20  # "close enough" band for portion and calories
MACROS = ("protein_g", "carbs_g", "fat_g")


@dataclass
class ItemScore:
    photo_id: str
    repeat: int
    label_food: str
    predicted_food: str | None
    match_score: float | None
    visible: bool
    true_grams: float
    pred_grams: float | None

    @property
    def pct_error(self) -> float | None:
        if self.pred_grams is None:
            return None
        return (self.pred_grams - self.true_grams) / self.true_grams


@dataclass
class PhotoScore:
    photo_id: str
    repeat: int
    tags: tuple[str, ...]
    error: str | None
    tp: int = 0
    fn: int = 0
    fp: int = 0
    false_positives: list[str] = field(default_factory=list)
    true_total: Nutrition | None = None
    model_total: Nutrition | None = None
    grounded_total: Nutrition | None = None
    latency_s: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0


def _sum(parts: list[Nutrition]) -> Nutrition:
    return Nutrition(*(sum(getattr(p, f) for p in parts) for f in ("kcal", "protein_g", "carbs_g", "fat_g")))


def _names(dataset: Dataset, food: str) -> list[str]:
    ref = food_for(dataset, food)
    return [food, *(ref.aliases if ref else ())]


def score_prediction(dataset: Dataset, record: dict) -> tuple[PhotoScore, list[ItemScore]]:
    photo = next(p for p in dataset.photos if p.photo_id == record["photo_id"])
    repeat = record.get("repeat", 0)
    ps = PhotoScore(
        photo_id=photo.photo_id,
        repeat=repeat,
        tags=photo.tags,
        error=record.get("error"),
        latency_s=record.get("latency_s", 0.0),
        input_tokens=record.get("input_tokens", 0),
        output_tokens=record.get("output_tokens", 0),
    )

    # Ground truth totals (only if every item has reference nutrition).
    refs = [food_for(dataset, item.food) for item in photo.items]
    if all(r and r.per_100g for r in refs):
        ps.true_total = _sum([r.per_100g.for_grams(i.grams) for r, i in zip(refs, photo.items)])

    items: list[ItemScore] = []
    if ps.error is not None:
        # A failed scan counts as missing everything; nutrition is left unscored
        # and the failure rate is reported on its own.
        for item in photo.items:
            items.append(ItemScore(photo.photo_id, repeat, item.food, None, None, item.visible, item.grams, None))
        ps.fn = sum(i.visible for i in photo.items)
        return ps, items

    preds = record.get("items", [])
    pairs = match([p["food"] for p in preds], [_names(dataset, i.food) for i in photo.items])
    pred_to_label = {i: (j, s) for i, j, s in pairs}
    label_to_pred = {j: (i, s) for i, j, s in pairs}

    for j, label in enumerate(photo.items):
        if j in label_to_pred:
            i, s = label_to_pred[j]
            items.append(ItemScore(photo.photo_id, repeat, label.food, preds[i]["food"], round(s, 3), label.visible, label.grams, preds[i]["grams"]))
            if label.visible:
                ps.tp += 1
        else:
            items.append(ItemScore(photo.photo_id, repeat, label.food, None, None, label.visible, label.grams, None))
            if label.visible:
                ps.fn += 1

    grounded_parts = []
    for i, pred in enumerate(preds):
        own = Nutrition(pred["kcal"], pred["protein_g"], pred["carbs_g"], pred["fat_g"])
        if i in pred_to_label:
            ref = refs[pred_to_label[i][0]]
            grounded_parts.append(ref.per_100g.for_grams(pred["grams"]) if ref and ref.per_100g else own)
        else:
            ps.fp += 1
            ps.false_positives.append(pred["food"])
            grounded_parts.append(own)  # nothing to look it up against
    ps.model_total = _sum([Nutrition(p["kcal"], p["protein_g"], p["carbs_g"], p["fat_g"]) for p in preds])
    ps.grounded_total = _sum(grounded_parts)
    return ps, items


# ---- Aggregation ------------------------------------------------------------


def _pct_stats(errors: list[float]) -> dict:
    if not errors:
        return {"n": 0}
    abs_e = [abs(e) for e in errors]
    return {
        "n": len(errors),
        "mape": statistics.fmean(abs_e),
        "median_ape": statistics.median(abs_e),
        "bias": statistics.fmean(errors),  # >0 means it overestimates
        "within_20pct": sum(a <= WITHIN for a in abs_e) / len(abs_e),
    }


def _plate_errors(photos: list[PhotoScore], which: str, field_: str = "kcal") -> list[float]:
    out = []
    for p in photos:
        pred, true = getattr(p, which), p.true_total
        if p.error is None and pred is not None and true is not None and getattr(true, field_) > 0:
            out.append((getattr(pred, field_) - getattr(true, field_)) / getattr(true, field_))
    return out


def _macro_mae(photos: list[PhotoScore], which: str) -> dict:
    out = {}
    for m in MACROS:
        diffs = [
            abs(getattr(getattr(p, which), m) - getattr(p.true_total, m))
            for p in photos
            if p.error is None and getattr(p, which) is not None and p.true_total is not None
        ]
        out[m] = statistics.fmean(diffs) if diffs else None
    return out


def _bootstrap(photos: list[PhotoScore], items: list[ItemScore], fn, n: int = 1000, seed: int = 0) -> tuple[float, float] | None:
    """95% interval, resampling whole photos (repeats of a photo stay together)."""
    ids = sorted({p.photo_id for p in photos})
    if len(ids) < 5:
        return None
    by_photo = defaultdict(list)
    by_photo_items = defaultdict(list)
    for p in photos:
        by_photo[p.photo_id].append(p)
    for it in items:
        by_photo_items[it.photo_id].append(it)
    rng = random.Random(seed)
    values = []
    for _ in range(n):
        pick = [rng.choice(ids) for _ in ids]
        v = fn([p for pid in pick for p in by_photo[pid]], [it for pid in pick for it in by_photo_items[pid]])
        if v is not None and not math.isnan(v):
            values.append(v)
    if len(values) < n * 0.5:
        return None
    values.sort()
    return values[int(0.025 * len(values))], values[int(0.975 * len(values)) - 1]


def _portion_mape(photos, items):
    errs = [abs(i.pct_error) for i in items if i.pct_error is not None]
    return statistics.fmean(errs) if errs else None


def _plate_kcal_mape(which):
    def fn(photos, items):
        errs = [abs(e) for e in _plate_errors(photos, which)]
        return statistics.fmean(errs) if errs else None
    return fn


def _f1(photos, items):
    tp = sum(p.tp for p in photos)
    fp = sum(p.fp for p in photos)
    fn = sum(p.fn for p in photos)
    return 2 * tp / (2 * tp + fp + fn) if tp else 0.0


def summarise(photos: list[PhotoScore], items: list[ItemScore]) -> dict:
    tp = sum(p.tp for p in photos)
    fp = sum(p.fp for p in photos)
    fn = sum(p.fn for p in photos)
    scored = [p for p in photos if p.error is None]
    latencies = sorted(p.latency_s for p in scored if p.latency_s)

    summary = {
        "scans": len(photos),
        "photos": len({p.photo_id for p in photos}),
        "failed_scans": len(photos) - len(scored),
        "identification": {
            "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None,
            "f1": _f1(photos, items),
            "f1_ci95": _bootstrap(photos, items, _f1),
            "true_positives": tp,
            "false_positives": fp,
            "false_negatives": fn,
        },
        "portion": {
            **_pct_stats([i.pct_error for i in items if i.pct_error is not None]),
            "mape_ci95": _bootstrap(photos, items, _portion_mape),
            "abs_grams_mae": (
                statistics.fmean(abs(i.pred_grams - i.true_grams) for i in items if i.pred_grams is not None)
                if any(i.pred_grams is not None for i in items)
                else None
            ),
        },
        "plate_calories_model": {
            **_pct_stats(_plate_errors(photos, "model_total")),
            "mape_ci95": _bootstrap(photos, items, _plate_kcal_mape("model_total")),
        },
        "plate_calories_grounded": {
            **_pct_stats(_plate_errors(photos, "grounded_total")),
            "mape_ci95": _bootstrap(photos, items, _plate_kcal_mape("grounded_total")),
        },
        "plate_macro_mae_grams_model": _macro_mae(photos, "model_total"),
        "plate_macro_mae_grams_grounded": _macro_mae(photos, "grounded_total"),
        "latency_s": {
            "p50": latencies[len(latencies) // 2] if latencies else None,
            "p95": latencies[min(len(latencies) - 1, int(0.95 * len(latencies)))] if latencies else None,
        },
        "tokens_per_scan": {
            "input": statistics.fmean(p.input_tokens for p in scored) if scored else None,
            "output": statistics.fmean(p.output_tokens for p in scored) if scored else None,
        },
        "consistency": _consistency(photos),
        "by_tag": _by_tag(photos, items),
    }
    return summary


def _consistency(photos: list[PhotoScore]) -> dict | None:
    """With --repeats > 1: how much does the plate calorie estimate wobble run to run?"""
    groups = defaultdict(list)
    for p in photos:
        if p.error is None and p.model_total is not None:
            groups[p.photo_id].append(p.model_total.kcal)
    cvs = [statistics.pstdev(v) / statistics.fmean(v) for v in groups.values() if len(v) > 1 and statistics.fmean(v) > 0]
    if not cvs:
        return None
    return {"photos": len(cvs), "mean_cv_kcal": statistics.fmean(cvs), "max_cv_kcal": max(cvs)}


def _by_tag(photos: list[PhotoScore], items: list[ItemScore]) -> dict:
    tags = sorted({t for p in photos for t in p.tags})
    out = {}
    for tag in tags:
        ids = {p.photo_id for p in photos if tag in p.tags}
        ph = [p for p in photos if p.photo_id in ids]
        it = [i for i in items if i.photo_id in ids]
        out[tag] = {
            "photos": len(ids),
            "f1": _f1(ph, it),
            "portion_mape": _portion_mape(ph, it),
            "plate_kcal_mape_model": _plate_kcal_mape("model_total")(ph, it),
            "plate_kcal_mape_grounded": _plate_kcal_mape("grounded_total")(ph, it),
        }
    return out
