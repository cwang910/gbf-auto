"""Save local team descriptors from one screenshot. No upload or input actions."""

import argparse
import json
from pathlib import Path

from PIL import Image

from raid_vision import TEAM_BOXES, TEAM_FILE, crop, encode, normalize, party_check


def register(path):
    with Image.open(path) as src:
        im = src.convert("RGB")
    party_check(im, False)
    panel = normalize(im, "party")
    local = {
        k: encode(crop(panel.img, box, panel.anchors[0]))
        for k, box in TEAM_BOXES.items()
    }
    temp = TEAM_FILE.with_suffix(".tmp")
    temp.write_text(
        json.dumps(local, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    temp.replace(TEAM_FILE)
    print("Saved the reference locally. No game inputs were sent.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("image", type=Path)
    register(parser.parse_args().image)
