"""Shapes of what the model returns and what we label."""

from __future__ import annotations

from dataclasses import dataclass, field

from pydantic import BaseModel


# ---- Model output (enforced with structured outputs) -------------------------


class FoodEstimate(BaseModel):
    food: str
    grams: float
    kcal: float
    protein_g: float
    carbs_g: float
    fat_g: float
    confidence: float


class ScanResult(BaseModel):
    items: list[FoodEstimate]
    notes: str


# ---- Ground truth -----------------------------------------------------------


@dataclass(frozen=True)
class Nutrition:
    """Per-100 g reference values for one food."""

    kcal: float
    protein_g: float
    carbs_g: float
    fat_g: float

    def for_grams(self, grams: float) -> "Nutrition":
        f = grams / 100.0
        return Nutrition(self.kcal * f, self.protein_g * f, self.carbs_g * f, self.fat_g * f)


@dataclass(frozen=True)
class Food:
    name: str
    aliases: tuple[str, ...]
    per_100g: Nutrition | None
    source: str = ""


@dataclass(frozen=True)
class LabelItem:
    food: str
    grams: float
    visible: bool = True
    notes: str = ""


@dataclass
class Photo:
    photo_id: str
    path: str
    items: list[LabelItem]
    tags: tuple[str, ...] = ()


@dataclass
class Dataset:
    name: str
    root: str
    photos: list[Photo]
    foods: dict[str, Food]
    is_placeholder: bool = False
    warnings: list[str] = field(default_factory=list)
