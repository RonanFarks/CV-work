"""Load and validate a dataset folder.

A dataset folder looks like this:

    datasets/v1/
      photos/            one image per scan (jpg/png/webp)
      labels.csv         one row per food item in a photo
      foods.csv          per-100 g nutrition for every food named in labels.csv
      PLACEHOLDER        (optional) marks the dataset as fake test data
"""

from __future__ import annotations

import csv
import os

from .schema import Dataset, Food, LabelItem, Nutrition, Photo

LABEL_COLUMNS = ["photo", "food", "grams", "visible", "tags", "notes"]
FOOD_COLUMNS = [
    "food",
    "aliases",
    "kcal_per_100g",
    "protein_per_100g",
    "carbs_per_100g",
    "fat_per_100g",
    "source",
]
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


class DatasetError(ValueError):
    pass


def _key(name: str) -> str:
    return " ".join(name.strip().lower().split())


def _float(value: str, what: str) -> float:
    try:
        return float(value)
    except ValueError as e:
        raise DatasetError(f"{what}: expected a number, got {value!r}") from e


def _read_csv(path: str, required: list[str]) -> list[dict[str, str]]:
    if not os.path.exists(path):
        raise DatasetError(f"missing file: {path}")
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        missing = [c for c in required if c not in (reader.fieldnames or [])]
        if missing:
            raise DatasetError(f"{path}: missing columns {missing}")
        rows = []
        for row in reader:
            row = {k: (v or "").strip() for k, v in row.items() if k}
            if any(row.values()) and not row.get(required[0], "").startswith("#"):
                rows.append(row)
        return rows


def load_foods(path: str) -> dict[str, Food]:
    foods: dict[str, Food] = {}
    for i, row in enumerate(_read_csv(path, FOOD_COLUMNS[:1]), start=2):
        name = row["food"]
        values = [row.get(c, "") for c in FOOD_COLUMNS[2:6]]
        per_100g = None
        if all(values):
            per_100g = Nutrition(*(_float(v, f"foods.csv line {i}") for v in values))
        aliases = tuple(a.strip() for a in row.get("aliases", "").split("|") if a.strip())
        foods[_key(name)] = Food(name=name, aliases=aliases, per_100g=per_100g, source=row.get("source", ""))
    return foods


def load_dataset(root: str) -> Dataset:
    root = os.path.normpath(root)
    foods = load_foods(os.path.join(root, "foods.csv"))
    rows = _read_csv(os.path.join(root, "labels.csv"), LABEL_COLUMNS[:3])
    photos: dict[str, Photo] = {}
    warnings: list[str] = []

    for i, row in enumerate(rows, start=2):
        photo_file = row["photo"]
        path = os.path.join(root, "photos", photo_file)
        grams = _float(row["grams"], f"labels.csv line {i} grams")
        if grams <= 0:
            raise DatasetError(f"labels.csv line {i}: grams must be above 0")
        visible = row.get("visible", "").lower() not in {"no", "n", "false", "0", "hidden"}
        tags = tuple(t.strip().lower() for t in row.get("tags", "").replace(",", ";").split(";") if t.strip())
        food = row["food"]
        if _key(food) not in foods:
            warnings.append(f"labels.csv line {i}: '{food}' is not in foods.csv, so its calories can't be scored")
        elif foods[_key(food)].per_100g is None:
            warnings.append(f"foods.csv: '{food}' has no per-100 g values, so its calories can't be scored")

        photo_id = os.path.splitext(photo_file)[0]
        photo = photos.setdefault(photo_id, Photo(photo_id=photo_id, path=path, items=[]))
        photo.items.append(LabelItem(food=food, grams=grams, visible=visible, notes=row.get("notes", "")))
        photo.tags = tuple(sorted(set(photo.tags) | set(tags)))

    for photo in photos.values():
        if not os.path.exists(photo.path):
            warnings.append(f"photo listed in labels.csv but not found: {photo.path}")
        if os.path.splitext(photo.path)[1].lower() not in IMAGE_EXTS:
            warnings.append(f"{photo.path}: use .jpg, .png or .webp")

    labelled = {os.path.basename(p.path) for p in photos.values()}
    photo_dir = os.path.join(root, "photos")
    if os.path.isdir(photo_dir):
        for name in sorted(os.listdir(photo_dir)):
            if os.path.splitext(name)[1].lower() in IMAGE_EXTS and name not in labelled:
                warnings.append(f"photo has no labels yet: {name}")

    return Dataset(
        name=os.path.basename(root),
        root=root,
        photos=sorted(photos.values(), key=lambda p: p.photo_id),
        foods=foods,
        is_placeholder=os.path.exists(os.path.join(root, "PLACEHOLDER")),
        warnings=warnings,
    )


def food_for(dataset: Dataset, name: str):
    return dataset.foods.get(_key(name))
