"""Compatibility mode for the original Japanese six-person raid layout.

The standard launcher opens Raid Desk. This module never starts a live session
on import, and defaults to a read-only check when run without --siete.
"""

import re
import sys
import time
import unicodedata
from threading import Event

import numpy as np
from PIL import Image

from raid_session import BreakClock, safe_text
from raid_vision import ROOT, Unsafe
from windows_local import Desktop, dpi_aware, uia

REF = np.asarray(Image.open(ROOT / "ref_turn1.png").convert("L"), dtype=float).ravel()
CFG = {
    "raid": "シエテHL",
    # (人數上限, 最低 HP%)；人數越少越可以接受低血線
    "hp_thresholds": ((2, 50), (4, 70), (99, 90)),
    "turn_ready_sim": 0.95,  # TURN1 入場門檻（改版面／縮放要重新校）
    "turn_changed_sim": 0.85,  # 低過呢個值就當唔係 TURN 畫面
    "list_refresh": (453, 387),  # list reload button centre
    "candidate_hp_x": 300,  # 候選卡：HP 條中段嘅 x
    "party_confirm": (372, 800),  # 編成畫面：OK
    "party_change_ok": (369, 613),  # パーティ編成変更 confirm OK
    "victory_ok": (272, 545),  # バトルに勝利 OK
    "exp_ok": (270, 675),  # 獲得経験値 OK
    "mission_close": (267, 712),  # ミッション達成 閉じる
    "treasure_close": (142, 650),  # トレジャーアビリティ 閉じる
    "full_attack": (103, 505),  # バトル：FULL
}


def parse_cards(txt):
    txt = unicodedata.normalize("NFKC", txt)
    out = []
    for p in txt.split(CFG["raid"])[1:]:
        m = re.search(
            r"(\d)/6[\s\S]*?(\d{2}:\d{2}:\d{2})[\s\S]*?([^\n\r]+?)からの救援依頼", p
        )
        if m:
            out.append({"count": int(m.group(1)), "time": m.group(2)})
    return out


def hp_slots(img):
    arr = np.asarray(img.convert("RGB")).astype(np.int32)
    xa = arr[:, 232:352, :]
    r, g, b = xa[:, :, 0], xa[:, :, 1], xa[:, :, 2]
    R = (r > 110) & ((r - g) > 30)
    D = (r + g + b) < 260
    rc = R.sum(1)
    dc = D.sum(1)
    ok = (rc + dc > 60) & (rc > 1) & (rc < 129) & (dc > 5)
    ys = np.where(ok)[0]
    ys = ys[(ys >= 500) & (ys < 1000)]
    bands = []
    cur = []
    for y in ys:
        if cur and y - cur[-1] > 3:
            bands.append(cur)
            cur = []
        cur.append(int(y))
    if cur:
        bands.append(cur)
    bands = [bb for bb in bands if len(bb) >= 3]
    bl = []
    for bb in bands:
        # 只信真正 HP bar 嗰幾行：去除 120+120 嘅底色行（永遠 50%）同邊框雜訊
        pcts = sorted(
            [
                round(rc[y] / (rc[y] + dc[y]) * 100, 1)
                for y in bb
                if rc[y] >= 5 and rc[y] + dc[y] <= 135
            ]
        )
        if not pcts:
            pcts = sorted([round(rc[y] / (rc[y] + dc[y]) * 100, 1) for y in bb])
        bl.append(((bb[0] + bb[-1]) // 2, pcts[len(pcts) // 2]))
    slots = [None] * 4
    for i, s in enumerate([555, 669, 785, 901]):
        c = [x for x in bl if abs(x[0] - s) <= 25]
        if c:
            slots[i] = min(c, key=lambda t: abs(t[0] - s))
    return slots


def turn_sim(img):
    c = np.asarray(img.crop((150, 118, 235, 150)).convert("L"), dtype=float).ravel()
    a = (c - c.mean()) / (c.std() + 1e-6)
    b = (REF - REF.mean()) / (REF.std() + 1e-6)
    return float((a * b).mean())


def ok_cand(v):
    hp, ym = v.get("hp"), v.get("ym")
    if hp is None or ym is None:
        return False
    n = v["count"]
    if not 1 <= n < 6 or not 0 < hp <= 100:
        return False
    for max_n, min_hp in CFG["hp_thresholds"]:
        if n <= max_n:
            return hp >= min_hp
    return hp >= CFG["hp_thresholds"][-1][1]


def build_view(txt, img):
    cards = parse_cards(txt)
    hp = hp_slots(img)
    return [
        {
            "i": i,
            "count": c["count"],
            "time": c["time"],
            "hp": hp[i][1] if i < len(hp) and hp[i] else None,
            "ym": hp[i][0] if i < len(hp) and hp[i] else None,
        }
        for i, c in enumerate(cards[:4])
    ]


def play(io, live=False):
    def snapshot():
        text = safe_text(io.read())
        img = io.frame()
        if img.size != (598, 1004):
            raise Unsafe("旧版七剑模式仅支持 598 × 1004 窗口")
        return text, img

    def reload_battle():
        text, img = snapshot()
        if turn_sim(img) < CFG["turn_ready_sim"] or not any(
            x in text for x in ("攻撃", "奥義温存", "回復")
        ):
            raise Unsafe("不能确认战斗画面")
        io.check()
        try:
            io.u.keybd_event(0x74, 0, 0, 0)
        finally:
            io.u.keybd_event(0x74, 0, 2, 0)

    def click_confirmed(marker, key):
        txt, img = snapshot()
        if marker not in txt:
            raise Unsafe("当前画面已经改变")
        io.click(CFG[key], img)

    def list_visible(txt):
        return (
            "救援依頼一覧" in txt and CFG["raid"] in txt and "救援依頼一覧へ" not in txt
        )

    if not live:
        txt, img = snapshot()
        print(
            "可识别卡片",
            len(build_view(txt, img)),
            "TURN 相似度",
            round(turn_sim(img), 3),
        )
        return

    dialogs = (
        ("バトルに勝利", "victory_ok"),
        ("獲得経験値", "exp_ok"),
        ("ミッション達成", "mission_close"),
        ("トレジャーアビリティ", "treasure_close"),
    )
    while True:
        txt, img = snapshot()
        if not list_visible(txt):
            raise Unsafe("请在日文救援列表中手动选择七剑搜索条件")
        io.click(CFG["list_refresh"], img)
        io.sleep(1.5)
        text, img = snapshot()
        if not list_visible(text) or text == txt:
            raise Unsafe("列表未更新或不可识别")
        cards = build_view(text, img)
        if not cards:
            raise Unsafe("未读出可用卡片")
        target = next((c for c in cards if ok_cand(c)), None)
        if not target:
            io.sleep(5)
            continue
        refreshed, frame = snapshot()
        current = build_view(refreshed, frame)
        if not list_visible(refreshed) or [
            (c["i"], c["hp"], c["count"], c["ym"]) for c in current
        ] != [(c["i"], c["hp"], c["count"], c["ym"]) for c in cards]:
            raise Unsafe("卡片已经变化")
        io.click((CFG["candidate_hp_x"], target["ym"]), frame)
        io.sleep(1.5)
        click_confirmed("サポーター", "party_confirm")
        io.sleep(1.5)
        txt, img = snapshot()
        if "パーティ編成変更" in txt:
            click_confirmed("パーティ編成変更", "party_change_ok")
            io.sleep(1)
        timeout = time.monotonic() + 35
        while turn_sim(io.frame()) < CFG["turn_ready_sim"]:
            if time.monotonic() > timeout:
                raise Unsafe("等待战斗超时")
            io.read()
            io.sleep(0.5)
        reload_battle()
        io.sleep(2)
        for _ in range(25):
            txt, img = snapshot()
            if list_visible(txt):
                break
            dialog = next(
                ((label, key) for label, key in dialogs if label in txt), None
            )
            if dialog:
                click_confirmed(*dialog)
                io.sleep(2)
                continue
            if "救援依頼一覧へ" in txt:
                io.check()
                uia(io.hwnd, "clickname", "救援依頼一覧へ")
                io.sleep(2)
                break
            similarity = turn_sim(img)
            if (
                not any(x in txt for x in ("攻撃", "奥義温存", "回復"))
                or similarity < CFG["turn_changed_sim"]
            ):
                raise Unsafe("无法确认战斗画面")
            if similarity < CFG["turn_ready_sim"]:
                io.check()
                uia(io.hwnd, "bookmark")
                io.sleep(2)
                break
            io.click(CFG["full_attack"], img)
            deadline = time.monotonic() + 45
            while time.monotonic() < deadline:
                io.sleep(0.8)
                if turn_sim(io.frame()) < CFG["turn_ready_sim"]:
                    break
            else:
                reload_battle()
            io.sleep(1)
        else:
            raise Unsafe("未确认回合变化")


def main():
    dpi_aware()
    clock = BreakClock()
    live = sys.argv[1:] == ["--siete"]
    if live:
        print("旧版七剑模式将使用当前队伍，可能消耗 EP 并造成账号限制。F8 停止。")
    print("5 秒内切换到游戏窗口")
    time.sleep(5)
    clock.start()
    try:
        play(Desktop(Event().is_set, clock), live)
    except (Unsafe, KeyboardInterrupt) as exc:
        print("已停止", str(exc))
        return 1
    finally:
        clock.pause()
    return 0


if __name__ == "__main__":
    sys.exit(main())
