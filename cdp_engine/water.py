"""Local Water PBHL references. Keep pictures, player names and profile data out of Git."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

from raid_vision import (
    ROOT,
    TEAM_BOXES,
    Unsafe,
    crop,
    distance,
    encode,
    normalize,
    party_check,
    runs,
    score,
)

FILE = ROOT / "profiles" / "water.local.json"
BOXES = {key: box for key, box in TEAM_BOXES.items() if key not in {"Set B", "火属性"}}
BOXES.update({"Set A": (20, -126, 117, -90), "水属性": (84, -70, 137, -10)})
# Template coordinates are relative to the centre of the instruction line or Heal.
READY = {
    "logo": (-139, -212, 149, -68),
    "prompt": (-136, -9, 136, 9),
    "enabled": (-78, 15, 75, 46),
}
HUD = {"purple": (-95.5, -483.5, -65.5, -451.5), "quick": (244.5, -4.5, 360.5, 21.5)}
REF_KEYS = set(READY) | set(HUD)


@dataclass(frozen=True)
class Ready:
    enabled: bool
    point: tuple[int, int]


@dataclass(frozen=True)
class Summon:
    purple: bool
    used: bool

    @property
    def matched(self):
        return self.purple and self.used


@lru_cache(maxsize=1)
def reference():
    if not FILE.is_file():
        raise Unsafe("请先登记水大巴的队伍、READY 和召唤参考图")
    data = json.loads(FILE.read_text(encoding="utf-8"))
    if (
        set(data.get("team", {})) != set(BOXES)
        or set(data.get("battle", {})) != REF_KEYS
    ):
        raise Unsafe("水大巴本地资料不完整，请重新登记")
    return data


def party(im, team=None):
    point, _ = party_check(im, False)
    panel = normalize(im, "party")
    team = team or reference()["team"]
    errors = []
    for name, box in BOXES.items():
        limit = 10 if name == "队伍名" else 19 if name in ("Set A", "水属性") else 23
        if score(panel.img, team[name], box, panel.anchors[0]) > limit:
            errors.append(name)
    return point, errors


def anchors(mask, width, height):
    """Coloured regions provide scale and translation independent of browser margins."""
    for top, end in runs(mask.sum(axis=1) > max(8, int(width * 0.065)), gap=4):
        if not height * 0.47 <= end - top <= height * 3.8:
            continue
        for left, right in runs(mask[top:end].any(axis=0), gap=16):
            scale = (right - left) / width
            if 0.57 <= scale <= 3.5 and 0.52 <= (end - top) / (scale * height) <= 1.6:
                yield (left + right) / 2, (top + end) / 2, scale


def region(image, anchor, box):
    cx, cy, k = anchor
    x, y, X, Y = box
    bounds = round(cx + x * k), round(cy + y * k), round(cx + X * k), round(cy + Y * k)
    if (
        bounds[0] < 0
        or bounds[1] < 0
        or bounds[2] > image.width
        or bounds[3] > image.height
    ):
        return None
    return image.crop(bounds)


def ready(image, ref=None):
    ref = ref or reference()["battle"]
    r, g, b = np.asarray(image.convert("RGB"), dtype=np.int16).transpose(2, 0, 1)
    mask = (b > 110) & (g > 100) & (b - r > 20)
    for anchor in anchors(mask, 268, 10):
        x, y, k = anchor
        prompt = region(image, anchor, READY["prompt"])
        logo = region(image, anchor, READY["logo"])
        label = region(image, anchor, READY["enabled"])
        if prompt is None or logo is None or label is None:
            continue
        if distance(prompt, ref["prompt"]) > 30 or distance(logo, ref["logo"]) > 23:
            continue
        pixels = np.asarray(label.convert("RGB"), dtype=np.int16)
        enabled = (
            distance(label, ref["enabled"]) < 21
            and (pixels[:, :, 2] - pixels[:, :, 0] > 36).mean() > 0.5
        )
        # Blank is an explicit visual state. A partial or obscured label is unknown.
        if enabled or (pixels.mean() < 29 and pixels.std() < 8):
            return Ready(enabled, (round(x), round(y - 40 * k)))
    return None


def summon(image, ref=None):
    ref = ref or reference()["battle"]
    r, g, b = np.asarray(image.convert("RGB"), dtype=np.int16).transpose(2, 0, 1)
    mask = (g > 97) & (g - b > 27) & (g - r > 25)
    partial = Summon(False, False)
    for x, y, scale in anchors(mask, 177, 25):
        # Small rounding errors at Heal can shift the distant 30px icon by a few pixels.
        for width_adjust in (0, -1, 1, -2, 2, -3, 3):
            k = scale + width_adjust / 177
            anchor = x, y, k
            call = region(image, anchor, HUD["quick"])
            icon = region(image, anchor, HUD["purple"])
            if call is None or icon is None:
                continue
            call_rgb = np.asarray(call.convert("RGB"))
            used = (
                distance(call, ref["quick"]) < 17
                and (np.ptp(call_rgb, axis=2) < 20).mean() > 0.90
                and call_rgb.std() > 20
            )
            purple = distance(icon, ref["purple"]) < 28
            if used and purple:
                return Summon(True, True)
            if used or purple:
                partial = Summon(purple, used)
    return partial


def register(party_image, ready_on, ready_off, battle):
    """Accept four local samples, persist only the selected cell averages."""

    def read(p):
        with Image.open(p) as src:
            return src.convert("RGB")

    team, on, off, hud = map(read, (party_image, ready_on, ready_off, battle))
    party_check(team, False)
    panel = normalize(team, "party")
    slots = {
        key: encode(crop(panel.img, box, panel.anchors[0]))
        for key, box in BOXES.items()
    }

    def templates(im, mask, w, h, boxes):
        candidates = []
        for anchor in anchors(mask, w, h):
            crops = {key: region(im, anchor, box) for key, box in boxes.items()}
            if all(crops.values()):
                candidates.append({key: encode(value) for key, value in crops.items()})
        if len(candidates) != 1:
            raise Unsafe("参考区域不唯一，请使用完整的英文游戏截图")
        return candidates[0]

    r, g, b = np.asarray(on, dtype=np.int16).transpose(2, 0, 1)
    ref = templates(on, (b > 110) & (g > 100) & (b - r > 20), 268, 10, READY)
    r, g, b = np.asarray(hud, dtype=np.int16).transpose(2, 0, 1)
    ref.update(templates(hud, (g > 97) & (g - b > 27) & (g - r > 25), 177, 25, HUD))
    enabled = ready(on, ref)
    disabled = ready(off, ref)
    if (
        not enabled
        or not enabled.enabled
        or not disabled
        or disabled.enabled
        or not summon(hud, ref).matched
    ):
        raise Unsafe("未能区分 READY 开关或召唤状态，原资料未更改")
    temp = FILE.with_suffix(".tmp")
    temp.write_text(
        json.dumps({"team": slots, "battle": ref}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temp.replace(FILE)
    reference.cache_clear()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Register an English PBHL water setup locally."
    )
    for label in ("party_image", "ready_on", "ready_off", "battle"):
        parser.add_argument(label, type=Path)
    register(**vars(parser.parse_args()))
    print("Saved water setup locally.")
