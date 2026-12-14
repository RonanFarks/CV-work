from foodscan.schema import Dataset, Food, LabelItem, Nutrition, Photo
from foodscan.scoring import score_prediction, summarise


def make_dataset():
    foods = {
        "white rice": Food("white rice", ("rice",), Nutrition(130, 2.7, 28.2, 0.3)),
        "chicken breast": Food("chicken breast", (), Nutrition(165, 31, 0, 3.6)),
        "sunflower oil": Food("sunflower oil", ("oil",), Nutrition(884, 0, 0, 100)),
    }
    photo = Photo(
        "p1",
        "unused.jpg",
        [LabelItem("white rice", 200), LabelItem("chicken breast", 100), LabelItem("sunflower oil", 10, visible=False)],
        tags=("plate",),
    )
    return Dataset("t", ".", [photo], foods)


def pred(food, grams, kcal):
    return {"food": food, "grams": grams, "kcal": kcal, "protein_g": 0, "carbs_g": 0, "fat_g": 0, "confidence": 1}


def test_perfect_identification_and_portion_errors():
    ds = make_dataset()
    record = {"photo_id": "p1", "items": [pred("rice", 220, 300), pred("chicken", 90, 150)]}
    ps, items = score_prediction(ds, record)
    assert (ps.tp, ps.fn, ps.fp) == (2, 0, 0)  # hidden oil is not counted as missed
    errors = {i.label_food: round(i.pct_error, 3) for i in items if i.pct_error is not None}
    assert errors == {"white rice": 0.1, "chicken breast": -0.1}


def test_plate_totals_model_vs_grounded():
    ds = make_dataset()
    record = {"photo_id": "p1", "items": [pred("rice", 200, 300), pred("chicken", 100, 150)]}
    ps, _ = score_prediction(ds, record)
    true_kcal = 260 + 165 + 88.4
    assert abs(ps.true_total.kcal - true_kcal) < 1e-6
    assert ps.model_total.kcal == 450
    assert abs(ps.grounded_total.kcal - (260 + 165)) < 1e-6  # right grams, oil missed


def test_extra_item_is_false_positive_and_failed_scan_is_counted():
    ds = make_dataset()
    ps, _ = score_prediction(ds, {"photo_id": "p1", "items": [pred("rice", 200, 260), pred("parsley", 2, 1)]})
    assert (ps.tp, ps.fn, ps.fp) == (1, 1, 1)
    failed, items = score_prediction(ds, {"photo_id": "p1", "error": "model declined"})
    assert failed.fn == 2 and all(i.pred_grams is None for i in items)
    s = summarise([ps, failed], [])
    assert s["failed_scans"] == 1
