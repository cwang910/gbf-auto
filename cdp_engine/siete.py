"""Japanese Siete list and party flow, using the same HP rules as the GUI."""

from __future__ import annotations

import random

import gbf_auto as legacy
from raid_session import Stalled, ep_notice
from raid_vision import Unsafe

from .battle import battle_page, full_turn
from .page import ASSIST, PENDING, loading


def is_list(state):
    return (
        state["url"] == ASSIST
        and legacy.is_list_screen(state["text"])
        and "シエテHL" in state["text"]
    )


def eligible(row):
    n, hp = row["count"], row["hp"]
    return (
        row.get("key")
        and isinstance(n, int)
        and isinstance(hp, (int, float))
        and 0 < hp <= 100
        and legacy.ok_cand(dict(row, ym=row["point"][1]))
    )


def recheck(old, rows):
    matches = [
        r for r in rows if all(r[k] == old[k] for k in ("i", "name", "key", "count"))
    ]
    if len(matches) != 1 or not eligible(matches[0]):
        raise Unsafe("房间、人数或血量已经变化，未点击旧位置")
    return matches[0]


def preview(state, emit):
    if legacy.is_max3_dialog(state["text"]):
        emit("七剑 · 已达三场上限 · 未操作")
        return
    if not is_list(state):
        raise Unsafe("请打开日文救援検索并选中設定4 的シエテＨＬ")
    for r in state["cards"]:
        label = "跳过"
        if eligible(r):
            label = "优先" if legacy.is_priority_candidate(r) else "可选"
        emit(f"第 {r['i'] + 1} 行　{r['count'] or '?'}/6　HP {r['hp']}%　{label}")
    emit(f"七剑 · 可见 {len(state['cards'])} 行 · 未翻页或点击")


class Siete:
    def __init__(self, page, options, emit):
        self.page, self.opts, self.emit = page, options, emit

    def wait_list(self):
        for _ in range(40):
            self.page.sleep(0.5)
            state = self.page.state("list")
            if is_list(state) and not state["ok"]:
                return state
        raise Stalled("未能返回七剑列表")

    def back(self):
        self.page.navigate(ASSIST)
        return self.wait_list()

    def handle_limit(self, state):
        text = state["text"]
        maximum = legacy.is_max3_dialog(text)
        if not maximum and not (
            "終了しているマルチバトル" in text
            or ("参戦人数" in text and "上限" in text)
        ):
            return False
        self.page.press(state, "ok")
        self.page.pending_entry = False
        if maximum:
            delay = random.randint(*self.opts.game.max3_rest)
            self.emit(f"同时救援已达三场 · 等待 {delay} 秒后返回")
            self.page.sleep(delay)
        else:
            self.page.sleep(0.6)
        self.back()
        return True

    def select(self):
        page = self.page
        page.state("top")
        page.sleep(0.3)
        fallback = None
        for step in range(legacy.CFG["list_scroll_max"] + 1):
            state = page.state("list")
            if loading(state):
                state = self.wait_list()
            if self.handle_limit(state):
                return False
            if not is_list(state) or state["ok"]:
                raise Unsafe("七剑列表无法确认")
            for row in state["cards"]:
                if not eligible(row):
                    continue
                if legacy.is_priority_candidate(row):
                    page.select_row(row)
                    return True
                if fallback is None:
                    fallback = (step, row)
            if not state["more"] or step == legacy.CFG["list_scroll_max"]:
                break
            page.state("next")
            page.sleep(0.35)
        if fallback:
            steps, row = fallback
            if steps != step:
                page.state("top")
                page.sleep(0.35)
                for _ in range(steps):
                    page.state("next")
                    page.sleep(0.35)
            page.select_row(row)
            return True
        self.emit("目前没有合适的七剑救援")
        page.sleep(6)
        return False

    def one(self):
        page = self.page
        state = page.state("list")
        if self.handle_limit(state):
            return False
        if not is_list(state) or state["ok"]:
            raise Unsafe("请选择日文七剑救援列表")
        if not state["refresh"]:
            raise Stalled("找不到列表刷新按钮")
        page.press(state, "refresh")
        page.sleep(1)
        if not self.select():
            return False
        confirmed = False
        for _ in range(80):
            page.sleep(0.5)
            state = page.state()
            if self.handle_limit(state):
                return False
            text = state["text"]
            if "サポーター" in text:
                if not confirmed and state["ok"]:
                    page.pending_entry = True
                    page.press(state, "ok")
                    confirmed = True
                    self.emit("七剑 · 已确认当前编成，等待入场")
                continue
            if battle_page(state) or state["done"]:
                if not confirmed:
                    raise Unsafe("未核实参战确认，未执行战斗")
                full_turn(
                    page, self.emit, skip_cutin=self.opts.skip_cutin, initial=state
                )
                page.pending_entry = False
                return True
            if state["ok"] and not ep_notice(text):
                raise Unsafe("出现未知弹窗，请手动处理")
        raise Stalled("等待编成或入场超时")

    def cleanup(self):
        """An explicit option. Only select entries on the exact pending results URL."""
        self.emit("正在查看未确认战斗")
        for _ in range(20):
            self.page.navigate(PENDING)
            self.page.sleep(2.5)
            state = self.page.state()
            if state["url"] != PENDING or state["ok"]:
                raise Unsafe("未能确认未领取列表")
            if not state["pending"]:
                break
            self.page.press(state, "pending")
            for _ in range(20):
                self.page.sleep(0.5)
                if self.page.state()["done"]:
                    break
            else:
                raise Stalled("未能确认结算")
        self.back()
