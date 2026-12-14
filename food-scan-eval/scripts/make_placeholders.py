"""Draw the placeholder test images (coloured shapes, not real food).

They exist only so the pipeline can run end to end before real photos are in.
Run from the food-scan-eval folder: python scripts/make_placeholders.py
"""

import os

from PIL import Image, ImageDraw

OUT = os.path.join(os.path.dirname(__file__), "..", "datasets", "placeholder", "photos")

SHAPES = {
    "p001_banana.jpg": [("ellipse", (180, 330, 620, 450), (240, 210, 60))],
    "p002_chicken-rice.jpg": [
        ("ellipse", (120, 220, 680, 600), (235, 235, 235)),
        ("ellipse", (200, 300, 420, 500), (250, 248, 240)),
        ("rectangle", (440, 320, 600, 470), (200, 150, 90)),
    ],
    "p003_eggs.jpg": [
        ("ellipse", (220, 300, 380, 500), (250, 250, 245)),
        ("ellipse", (420, 300, 580, 500), (250, 250, 245)),
    ],
    "p004_apple.jpg": [("ellipse", (290, 280, 510, 500), (190, 30, 40))],
}


def main():
    os.makedirs(OUT, exist_ok=True)
    for name, shapes in SHAPES.items():
        im = Image.new("RGB", (800, 800), (120, 90, 60))
        d = ImageDraw.Draw(im)
        for kind, box, colour in shapes:
            getattr(d, kind)(box, fill=colour)
        d.text((20, 20), "PLACEHOLDER - not a real food photo", fill=(255, 255, 255))
        im.save(os.path.join(OUT, name), quality=85)
        print("wrote", name)


if __name__ == "__main__":
    main()
