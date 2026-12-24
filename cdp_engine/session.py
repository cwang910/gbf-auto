"""Connect Raid Desk controls to one isolated CDP tab per run."""

from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass

from raid_session import Options, Stalled, is_finder, run_session
from raid_vision import Unsafe, scan
from siete_session import SieteOptions

from . import browser, siete, water
from .battle import full_turn, water_turn
from .page import ASSIST, Page, loading


@dataclass(frozen=True)
class Config:
    game: Options | SieteOptions | None
    full: bool = False
    skip_cutin: bool = True
    cleanup: bool = False
    maximum: int = 0
    water_pbhl: bool = False

    def __post_init__(self):
        if self.water_pbhl and (
            not isinstance(self.game, Options)
            or self.game.profile.get("reference") != "pbhl"
            or self.game.fire
        ):
            raise ValueError("水大巴仅适用于英文大巴，不能同时核对火队")
        if not 0 <= self.maximum <= 9999:
            raise ValueError("场数上限应为 0–9999，0 表示不限")


def redetect(page, config, emit):
    """At most one F5 and one return to assist. No implicit entry confirmation."""
    before = page.state(recovery=True)
    if before["done"] or not before.get("epoch"):
        raise Unsafe("页面状态无法安全刷新")
    emit("未响应或连接异常 · 刷新一次")
    page.reload(before, recovery=True)
    for _ in range(40):
        page.sleep(0.5)
        state = page.state(recovery=True)
        if state["epoch"] != before["epoch"] and not loading(state):
            break
    else:
        raise Unsafe("刷新后仍无响应，停止重试")
    emit("返回救援列表，重新检测副本")
    page.navigate(ASSIST, recovery=True)
    for _ in range(40):
        page.sleep(0.5)
        state = page.state("list")
        if state["ok"] or state["url"] != ASSIST:
            continue
        if isinstance(config.game, SieteOptions):
            if siete.is_list(state):
                siete.preview(state, emit)
                return
        elif is_finder(state["text"]):
            cards, _, _ = scan(page.frame(), config.game.profile, state["text"])
            if any(
                c.title == config.game.profile["title"]
                and c.capacity == config.game.profile["capacity"]
                for c in cards
            ):
                emit(f"大巴 · 重新检测到 {len(cards)} 行")
                return
    raise Unsafe("救援列表或副本未确认，未继续操作")


class Controller:
    def __init__(self, page, config, emit):
        self.page, self.config, self.emit = page, config, emit
        self.count = 0
        self.recovered = False

    def complete(self):
        self.page.pending_entry = False
        self.count += 1
        limit = self.config.maximum
        self.emit(f"已核实 {self.count} 场" + (f" / {limit}" if limit else ""))
        if limit and self.count >= limit:
            self.emit("已达本次场数上限，停止")
            return True
        return False

    def english_joined(self):
        if self.config.full and not self.config.water_pbhl:
            full_turn(self.page, self.emit, skip_cutin=self.config.skip_cutin)
        return self.complete()

    def run(self):
        cfg = self.config
        jp = isinstance(cfg.game, SieteOptions)
        script = siete.Siete(self.page, cfg, self.emit) if jp else None
        english = {}
        if cfg.water_pbhl:
            water.reference()
            english = {
                "verify_party": water.party,
                "wait_entry": lambda: water_turn(self.page, self.emit),
            }
        cleanup_due = jp and cfg.cleanup
        while True:
            self.page.check()
            try:
                for _ in range(20):
                    if not loading(self.page.state()):
                        break
                    self.page.sleep(0.5)
                else:
                    raise Stalled("救援页面长时间没有响应")
                if jp:
                    if cleanup_due:
                        initial = self.page.state("list")
                        if not siete.is_list(initial) or initial["ok"]:
                            raise Unsafe("请先选中日文七剑救援列表")
                        cleanup_due = False
                        script.cleanup()
                    if script.one():
                        if self.complete():
                            return
                        script.back()
                        cleanup_due = cfg.cleanup and self.count % 2 == 0
                else:
                    run_session(
                        self.page,
                        cfg.game,
                        self.emit,
                        after_join=self.english_joined,
                        **english,
                    )
                    return
            except (Stalled, TimeoutError) as exc:
                if self.recovered:
                    raise Unsafe("本次已恢复过一次，再次异常，已停止") from exc
                self.recovered = True
                self.emit(str(exc) if isinstance(exc, Stalled) else "页面响应超时")
                redetect(self.page, cfg, self.emit)
                if self.page.pending_entry:
                    raise Unsafe("参战结果不明，已复查列表，请手动确认，未重复参战")
                self.emit("列表复查通过，继续检测")


def work(kind, config, emit, stop, clock, inspect_image):
    if kind not in ("join", "preview", "watch"):
        raise ValueError("不支持的 CDP 操作")
    jp = isinstance(config.game, SieteOptions)

    def log(message):
        emit(message.replace("UI Automation", "CDP 页面文字"))

    with closing(browser.connect()) as tab:
        page = Page(
            tab, stop, clock, siete=jp or kind == "watch", readonly=kind != "join"
        )
        if kind == "watch":
            emit("正在监测专用 Chrome 验证提示 · 按 F8 停止")
            while not stop.is_set():
                page.read()
                page.frame()
                page.sleep(3)
            return
        if kind == "preview":
            if jp:
                siete.preview(page.state("list"), log)
            else:
                text = page.read()
                for line in inspect_image(page.frame(), config.game, text):
                    log(line)
            return
        Controller(page, config, log).run()
