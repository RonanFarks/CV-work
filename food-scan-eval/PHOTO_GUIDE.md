# Photo guide: building the dataset

How to photograph and label meals for the eval. Aim for **about 30 photos** tonight (20 is enough to start, 50 is great).

## You need

- A kitchen scale that reads in grams, with a tare (zero) button
- Your phone camera set to **JPG** (not HEIC)
- A normal dinner plate and a fork

## Which foods (a good spread)

| Group | How many | Ideas |
|---|---|---|
| Single whole foods | 5 | banana, apple, 2 boiled eggs, a slice of bread, a rusk |
| Starches | 5 | rice, pap, pasta, potato or chips, oats |
| Proteins | 4 | chicken breast, boerewors, mince, steak or fish |
| Full plates (2 to 4 foods) | 8 | chicken + rice + veg, pap + wors + chakalaka, eggs + toast + avo |
| Same food, 3 sizes | 3 | small, medium and large portions of rice (tests whether it scales) |
| Hard cases | 4 | food cooked in visible oil or butter, sauce poured over, milk or juice in a glass, nuts or crisps in a bowl |
| Packaged in a bowl | 2 | yoghurt, cereal with milk |

Eat what you were going to eat anyway; the list is a guide, not a shopping list.

## Weigh, then photograph

1. Put the empty plate (or bowl, or glass) on the scale and press tare.
2. Add the first food, write down the grams, press tare again.
3. Repeat for each food. Weigh food **as served**: cooked weight, no bones or peel.
4. Oil or butter used in cooking: weigh the bottle or block before and after, or count teaspoons (1 tsp of oil is about 4.5 g). Mark it as **hidden**.
5. Then take the photo.

## Taking the photo

- Shoot it the way you would in the app: whole plate in frame, no zoom, normal kitchen light.
- Mostly **from above**. For about 8 meals, also take a second photo at roughly 45 degrees.
- Put a fork next to the plate in about half the photos (we measure whether it helps with scale).
- No faces, receipts or anything with an address in the shot.

## Naming

`001_chicken-rice.jpg`, `002_banana.jpg` ... three digits, then a short name, lowercase with hyphens. A second angle of the same meal gets its own number.

## Labelling

The quickest way: keep a note on your phone and send it with the photos, for example:

```
001 chicken-rice: white rice 182, chicken breast 140, sunflower oil 5 hidden. fork. top
002 chicken-rice: same meal, 45 degrees
003 banana: banana 118. top
```

I'll turn that into `labels.csv` and fill in `foods.csv`. If a food has a nutrition label, snap the label too (it won't go in the repo) so the per-100 g values are exact. For a mixed dish you can't separate (a stew, a lasagne), send the weight of each ingredient going in and the total cooked weight, and I'll work out its per-100 g values.

## Before anything is committed

```bash
python -m foodscan strip datasets/v1   # removes GPS location from the photos
python -m foodscan check datasets/v1   # confirms labels and photos line up
```
