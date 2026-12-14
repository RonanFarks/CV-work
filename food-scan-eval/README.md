# Food Scan Eval

**How accurately can a vision model log a meal from a single photo?**

This is the evaluation suite for the photo food-logging feature in [Centile](https://centileapp.com), a fitness app I build. A user snaps their plate and the app fills in the foods, the portion sizes and the calories. If those numbers are quietly wrong, every calorie target and coaching decision built on them is wrong too, and nobody notices because the output *looks* plausible. This repo replaces "looks right to me" with measured error on a hand-weighed test set.

> **Status:** the harness is built and tested. The first real dataset (meals weighed on a kitchen scale, then photographed) is being collected now. **No real results are published yet.** The only data in the repo is clearly marked placeholder data used to test the pipeline.

## What it measures

A scan can go wrong in three different ways, so each one is scored on its own:

| Question | Metric | Why it matters |
|---|---|---|
| Did it name the right foods? | Precision, recall and F1 over food items | A missed item is a silent gap in the log; an invented one inflates it. |
| For the foods it named correctly, how close were the grams? | Mean and median absolute % error, bias, share within ±20% | Portion size is the hardest part of photo logging and drives most calorie error. |
| How close is the plate's calorie and macro total? | Plate-level % error for calories, mean absolute error in grams for protein, carbs and fat | This is the number the user actually sees and acts on. |

Calories are scored two ways on every run:

- **Model:** the model's own calorie and macro estimates.
- **Grounded:** the model's estimated grams multiplied by reference per-100 g values from a food database. This is how a production app should work (Centile looks foods up in its own database), and the gap between the two numbers shows whether error comes from **portion estimation** or from the model's **nutrition knowledge**.

Also recorded: failed or declined scans (counted, never silently dropped), latency, tokens per scan, and run-to-run consistency when each photo is scanned several times.

## Design choices

- **Ground truth from a kitchen scale.** Every item in every photo is weighed in grams before it is photographed. Nutrition per 100 g comes from the pack label or a named reference, and the source is recorded per food.
- **Hidden ingredients are realistic and handled fairly.** Cooking oil or butter you cannot see is labelled `visible: no`: it counts toward the plate's true calories (users eat it) but the model is not penalised for failing to *see* it.
- **Schema-enforced output.** The model must return a typed list of foods (Pydantic model + structured outputs), so a scan never fails on JSON parsing and every field is present.
- **Deterministic, auditable matching.** Predicted names are matched to labels with normalised token matching plus per-food aliases (`pap|maize meal porridge`), not an LLM judge. The same predictions always score the same, and `items.csv` shows every pairing so mismatches are easy to audit and fix without re-running the model (`python -m foodscan score`).
- **Tests the production model by default.** Runs use `claude-sonnet-5-5`, the model behind Centile's food scan, so the numbers describe the shipped feature; `--model` compares others.
- **Prompts are versioned files** (`prompts/scan_v1.md`), so a result always says exactly which prompt produced it, and prompt changes can be compared run against run.
- **Honest uncertainty.** With 20 to 50 photos, a single percentage is noisy, so headline metrics carry 95% bootstrap confidence intervals (resampling whole photos).
- **Slices, not just averages.** Photos are tagged (`plate`, `hidden-fat`, `angle-45`, `fork`...) and results are broken down by tag, e.g. does a fork in the frame help it judge scale?
- **Privacy.** Phone photos carry GPS location in their metadata. `python -m foodscan strip` removes it, `check` flags any photo that still has it, and every image is re-encoded without metadata before it is sent to the API.

## Quickstart

```bash
cd food-scan-eval
pip install -r requirements.txt

# 1. Test the pipeline end to end: fake scanner, placeholder data, no API key, no cost
python -m foodscan run datasets/placeholder --mock

# 2. Check a real dataset (labels, missing foods, GPS metadata)
python -m foodscan check datasets/v1

# 3. Real run. Credentials: `ant auth login`, or set ANTHROPIC_API_KEY
python -m foodscan run datasets/v1 --limit 3          # cheap smoke test first
python -m foodscan run datasets/v1 --repeats 3         # full run, 3 scans per photo
python -m foodscan run datasets/v1 --model <model-id>  # compare another model

# 4. Fixed a label or alias? Re-score the saved predictions for free
python -m foodscan score results/<run-folder>

python -m pytest -q
```

Each run writes a folder under `results/` with `predictions.jsonl` (raw model output), `items.csv`, `photos.csv`, `summary.json` and a readable `summary.md`. Results are git-ignored; selected runs get copied to `results/published/`.

## Layout

```
food-scan-eval/
  foodscan/            the harness
    dataset.py         loads and validates labels.csv / foods.csv
    images.py          rotation, resizing, metadata stripping
    scanner.py         the system under test (Claude vision call) + a mock
    matching.py        predicted name -> labelled food
    scoring.py         identification, portion and nutrition metrics, bootstrap CIs
    report.py          summary.md / csv output
  prompts/scan_v1.md   the scan prompt
  datasets/
    placeholder/       fake data for pipeline tests (marked PLACEHOLDER)
    v1/                the real hand-weighed dataset
  tests/
  PHOTO_GUIDE.md       how the dataset is photographed and labelled
```

## Labels format

`labels.csv`, one row per food in a photo:

| photo | food | grams | visible | tags | notes |
|---|---|---|---|---|---|
| 002_chicken-rice.jpg | white rice | 182 | yes | plate;fork | |
| 002_chicken-rice.jpg | chicken breast | 140 | yes | plate;fork | |
| 002_chicken-rice.jpg | sunflower oil | 5 | no | plate;fork | used in the pan |

`foods.csv`, one row per food: name, `|`-separated aliases, kcal / protein / carbs / fat per 100 g, and the source.

## Results

*Coming with the first real dataset.* This section will hold the headline table, the per-tag breakdown, the biggest misses with photos, and what changed between prompt versions.

## Limitations

- One kitchen, one phone, one person's meals: results show how the approach behaves, not a universal accuracy figure.
- 20 to 50 photos gives wide confidence intervals; the intervals are reported for exactly that reason.
- The prompt here is a vision-only baseline. Centile's production pipeline also grounds foods in its database; the "grounded" metric approximates that, but this suite does not call the production app.
- Name matching is rule-based. Rare misses are fixed with aliases and visible in `items.csv`.

## Next steps

- Compare prompt versions and models on the same dataset (accuracy vs. latency vs. cost).
- Measure an LLM judge for food-name matching against the rule-based matcher and human review.
- Add photos from other people's phones and kitchens.
