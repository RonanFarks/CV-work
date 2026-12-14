"""Match what the model named to what is really on the plate.

Deterministic on purpose: the same predictions always score the same. Each label
can list aliases in foods.csv (e.g. "pap|maize meal porridge|mieliepap"), which
is the main lever for fixing a missed match. matches.csv in every run shows each
pairing so mistakes are easy to spot.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher

THRESHOLD = 0.6

STOPWORDS = {
    "a", "an", "the", "of", "with", "and", "in", "on", "some", "plain", "fresh",
    "cooked", "grilled", "boiled", "baked", "roasted", "fried", "steamed", "raw",
    "piece", "pieces", "slice", "slices", "portion", "serving", "whole", "small",
    "medium", "large", "sliced", "chopped", "diced",
}


def _stem(word: str) -> str:
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("es") and word[-3] in "sxzh":
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def tokens(name: str) -> frozenset[str]:
    words = re.findall(r"[a-z]+", name.lower())
    kept = [_stem(w) for w in words if w not in STOPWORDS]
    return frozenset(kept or [_stem(w) for w in words])


def similarity(a: str, b: str) -> float:
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return 0.0
    if ta == tb:
        return 1.0
    jaccard = len(ta & tb) / len(ta | tb)
    contained = 0.85 if (ta <= tb or tb <= ta) else 0.0
    chars = SequenceMatcher(None, " ".join(sorted(ta)), " ".join(sorted(tb))).ratio()
    return max(jaccard, contained, chars if chars >= 0.85 else 0.0)


def label_similarity(predicted: str, names: list[str]) -> float:
    return max(similarity(predicted, n) for n in names)


def match(predicted: list[str], labels: list[list[str]], threshold: float = THRESHOLD) -> list[tuple[int, int, float]]:
    """Greedy one-to-one matching. labels[j] is [canonical name, *aliases].

    Returns (pred_index, label_index, score) for each accepted pair.
    """
    pairs = [
        (label_similarity(p, names), i, j)
        for i, p in enumerate(predicted)
        for j, names in enumerate(labels)
    ]
    pairs.sort(key=lambda t: (-t[0], t[1], t[2]))
    used_p, used_l, out = set(), set(), []
    for score, i, j in pairs:
        if score < threshold:
            break
        if i in used_p or j in used_l:
            continue
        used_p.add(i)
        used_l.add(j)
        out.append((i, j, score))
    return sorted(out)
