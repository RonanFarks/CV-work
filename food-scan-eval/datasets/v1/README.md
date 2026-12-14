# Dataset v1 (real photos)

Empty until the first batch of weighed photos is in. See [PHOTO_GUIDE.md](../../PHOTO_GUIDE.md) for how to fill it.

- `photos/`: one image per scan, named like `001_chicken-rice.jpg`
- `labels.csv`: one row per food in a photo
- `foods.csv`: per-100 g nutrition for every food named in `labels.csv`

Run `python -m foodscan check datasets/v1` after adding photos, and `python -m foodscan strip datasets/v1` before committing them (removes GPS location from the files).
