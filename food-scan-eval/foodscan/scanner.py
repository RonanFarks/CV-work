"""The thing under test: photo in, list of foods with grams and nutrition out."""

from __future__ import annotations

import base64
import random
import time
from dataclasses import dataclass, field
from typing import Protocol

from .schema import FoodEstimate, Photo, ScanResult

USER_TEXT = "Log the food in this photo."


@dataclass
class ScanOutcome:
    result: ScanResult | None
    error: str | None = None
    latency_s: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    stop_reason: str | None = None
    extra: dict = field(default_factory=dict)


class Scanner(Protocol):
    name: str

    def scan(self, image: bytes, media_type: str, photo: Photo) -> ScanOutcome: ...


class ClaudeScanner:
    """Calls the Claude API with the image and a versioned prompt, enforcing ScanResult as JSON."""

    def __init__(self, model: str, system_prompt: str, effort: str | None = None, max_tokens: int = 8000):
        import anthropic  # imported here so mock runs and tests need no API package or key

        self.client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY or an `ant auth login` profile
        self.anthropic = anthropic
        self.model = model
        self.system_prompt = system_prompt
        self.effort = effort
        self.max_tokens = max_tokens
        self.name = model

    def scan(self, image: bytes, media_type: str, photo: Photo) -> ScanOutcome:
        content = [
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": media_type,
                    "data": base64.standard_b64encode(image).decode("ascii"),
                },
            },
            {"type": "text", "text": USER_TEXT},
        ]
        kwargs = {}
        if self.effort:
            kwargs["output_config"] = {"effort": self.effort}
        start = time.perf_counter()
        try:
            response = self.client.messages.parse(
                model=self.model,
                max_tokens=self.max_tokens,
                system=self.system_prompt,
                messages=[{"role": "user", "content": content}],
                output_format=ScanResult,
                **kwargs,
            )
        except self.anthropic.APIStatusError as e:
            return ScanOutcome(None, error=f"API {e.status_code}: {e.message}", latency_s=time.perf_counter() - start)
        except self.anthropic.APIConnectionError as e:
            return ScanOutcome(None, error=f"connection: {e}", latency_s=time.perf_counter() - start)
        latency = time.perf_counter() - start

        usage = response.usage
        outcome = ScanOutcome(
            None,
            latency_s=latency,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            stop_reason=response.stop_reason,
        )
        if response.stop_reason == "refusal":
            outcome.error = "model declined"
        elif response.stop_reason == "max_tokens":
            outcome.error = "output cut off at max_tokens"
        elif response.parsed_output is None:
            outcome.error = "no parsable output"
        else:
            outcome.result = response.parsed_output
        return outcome


class MockScanner:
    """Fake scanner for testing the pipeline without an API key or cost.

    It peeks at the labels and adds seeded noise, so its scores mean nothing
    about any real model. Every report from a mock run says so at the top.
    """

    name = "mock"

    RENAMES = {"chicken breast": "grilled chicken", "white rice": "rice", "boiled egg": "eggs"}

    def __init__(self, dataset, seed: int = 7):
        import threading

        self.dataset = dataset
        self.seed = seed
        self._calls: dict[str, int] = {}
        self._lock = threading.Lock()

    def scan(self, image: bytes, media_type: str, photo: Photo) -> ScanOutcome:
        from .dataset import food_for

        with self._lock:
            call = self._calls.get(photo.photo_id, 0)
            self._calls[photo.photo_id] = call + 1
        rng = random.Random(f"{self.seed}:{photo.photo_id}:{call}")
        items = []
        for label in photo.items:
            if not label.visible:
                continue
            if rng.random() < 0.1:  # sometimes miss an item
                continue
            grams = label.grams * rng.uniform(0.7, 1.35)
            food = food_for(self.dataset, label.food)
            per = food.per_100g.for_grams(grams) if food and food.per_100g else None
            wobble = rng.uniform(0.85, 1.15)
            items.append(
                FoodEstimate(
                    food=self.RENAMES.get(label.food.lower(), label.food),
                    grams=round(grams, 1),
                    kcal=round((per.kcal if per else 100) * wobble, 1),
                    protein_g=round((per.protein_g if per else 3) * wobble, 1),
                    carbs_g=round((per.carbs_g if per else 10) * wobble, 1),
                    fat_g=round((per.fat_g if per else 3) * wobble, 1),
                    confidence=round(rng.uniform(0.5, 0.95), 2),
                )
            )
        if rng.random() < 0.15:  # sometimes invent a garnish
            items.append(FoodEstimate(food="parsley", grams=2, kcal=1, protein_g=0, carbs_g=0, fat_g=0, confidence=0.3))
        return ScanOutcome(ScanResult(items=items, notes="mock"), latency_s=0.0)
