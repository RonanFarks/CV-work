"""ClaudeScanner request shape and stop-reason handling, with the API client faked out."""

from types import SimpleNamespace

import pytest

anthropic = pytest.importorskip("anthropic")

from foodscan.scanner import ClaudeScanner  # noqa: E402
from foodscan.schema import FoodEstimate, Photo, ScanResult  # noqa: E402


class FakeMessages:
    def __init__(self, stop_reason="end_turn"):
        self.stop_reason = stop_reason
        self.calls = []

    def parse(self, **kwargs):
        self.calls.append(kwargs)
        parsed = ScanResult(items=[FoodEstimate(food="apple", grams=180, kcal=94, protein_g=0.5, carbs_g=25, fat_g=0.3, confidence=0.8)], notes="")
        return SimpleNamespace(
            stop_reason=self.stop_reason,
            parsed_output=parsed if self.stop_reason == "end_turn" else None,
            usage=SimpleNamespace(input_tokens=1200, output_tokens=90),
        )


def scanner(monkeypatch, stop_reason="end_turn", effort=None):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-not-a-real-key")
    s = ClaudeScanner("test-model", "SYSTEM", effort=effort)
    s.client = SimpleNamespace(messages=FakeMessages(stop_reason))
    return s


def test_request_has_image_prompt_and_schema(monkeypatch):
    s = scanner(monkeypatch, effort="high")
    out = s.scan(b"\xff\xd8fake", "image/jpeg", Photo("p", "p.jpg", []))
    call = s.client.messages.calls[0]
    assert call["model"] == "test-model" and call["system"] == "SYSTEM"
    assert call["output_format"] is ScanResult
    assert call["output_config"] == {"effort": "high"}
    assert call["messages"][0]["content"][0]["type"] == "image"
    assert out.result.items[0].food == "apple" and out.input_tokens == 1200 and out.error is None


def test_refusal_is_a_failed_scan(monkeypatch):
    out = scanner(monkeypatch, stop_reason="refusal").scan(b"x", "image/jpeg", Photo("p", "p.jpg", []))
    assert out.result is None and out.error == "model declined"
