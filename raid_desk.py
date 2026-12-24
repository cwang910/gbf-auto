"""Local GBF helper. Opening the program or inspecting a file never sends input."""

from __future__ import annotations

import argparse
import ctypes
import math
import os
import queue
import sys
import threading
from pathlib import Path

from PIL import Image

from cdp_engine import browser, session as cdp_session, water, notice

from raid_session import BreakClock, Options, run_session
from raid_vision import (
    TEAM_FILE,
    Unsafe,
    VerificationRequired,
    check_heading,
    choose,
    load_profiles,
    normalize,
    party_check,
    scan,
)
from siete_session import SieteOptions, SieteSession, WINDOW
from windows_local import Desktop, dpi_aware


def inspect_image(im, options, text=""):
    check_heading(im)
    match = notice.match(im)
    if match:
        return [
            ("英文" if match[0] == "en" else "日文") + " · 已达同时救援三场上限",
            "只读检查 · 未点击",
        ]
    if isinstance(options, SieteOptions):
        if normalize(im, "party"):
            party_check(im, False)
            return ["七剑 · 参战页编成框、Cancel 和 OK 核对通过", "只读检查 · 未点击"]
        if im.size != WINDOW:
            raise Unsafe(
                "未找到编成框。参战页可用「只读检查窗口」，TURN 截图需 598 × 1004"
            )
        from gbf_auto import turn_sim

        return [
            f"七剑 · TURN 1 模板相似度 {turn_sim(im):.3f}",
            "截图无法读取日文列表位置，请选「只读检查窗口」查看选房结果",
        ]
    if water.FILE.is_file():
        ready = water.ready(im)
        if ready:
            return [
                "水大巴 · READY 已显示 Enabled"
                if ready.enabled
                else "水大巴 · READY 下方为空，FA 尚未开启",
                "只读检查 · 未点击",
            ]
        if water.summon(im).matched:
            return [
                "水大巴 · 左侧紫色召唤图标和灰色 Quick Summon 同时可见",
                "只读检查 · 未刷新",
            ]
    if normalize(im, "party"):
        if water.FILE.is_file() and not water.party(im)[1]:
            return [
                "水大巴 · 已核对大巴 / Set A / 水属性",
                "六个角色、主召和主手均通过图像核对",
                "只读检查 · 未点击",
            ]
        if not TEAM_FILE.is_file():
            party_check(im, False)
            return ["识别到参战页 · OK 和 Cancel 可见", "未登记本地队伍 · 没有点击"]
        _, mismatch = party_check(im, True)
        if mismatch:
            return [
                "识别到参战页",
                "与示例不同 · " + "、".join(mismatch),
                "未点击任何按钮",
            ]
        return [
            "识别到参战页 · OK 和 Cancel 可见",
            "吻合 · 已登记的本地队伍",
            "六个角色、主召和主手均通过图像核对",
        ]
    cards, mode, _ = scan(im, options.profile, text)
    hit = choose(cards, tiered=options.profile.get("tiered", False))
    return (
        [f"{mode} · {len(cards)} 行"]
        + [c.summary() for c in cards]
        + [f"预选第 {hit.index} 行 · 未点击" if hit else "没有符合条件的目标 · 未点击"]
    )


def inspect_file(path, options):
    with Image.open(path) as src:
        if src.width * src.height > 20_000_000:
            raise Unsafe("请使用小于 2000 万像素的截图")
        return inspect_image(src.convert("RGB"), options)


def mmss(seconds):
    mins, secs = divmod(max(0, int(seconds)), 60)
    return f"{mins:02d}:{secs:02d}"


class Desk:
    def __init__(self, root):
        import tkinter as tk
        from tkinter import ttk

        self.root = root
        root.title("GBF   /   救援助手   ·   双语搜怪版 2")
        root.configure(bg="#f1f4f8")
        root.resizable(True, True)
        root.minsize(600, 665)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.bus = queue.Queue()
        self.stop = threading.Event()
        self.thread = None
        self.clock = BreakClock()
        self.finished = False
        self.profiles = load_profiles()
        self.keys = list(self.profiles)
        self.hp = tk.IntVar(value=self.profiles[self.keys[0]]["min_hp"])
        self.minutes = tk.IntVar(value=45)
        self.fire = tk.BooleanVar(value=False)
        self.repeat = tk.BooleanVar(value=False)
        self.refresh = tk.BooleanVar(value=False)
        self.tiered = tk.BooleanVar(value=True)
        self.status = tk.StringVar(value="就绪 · 尚未操作游戏")
        self.timing = tk.StringVar(value="00:00")
        self.label = tk.StringVar(value="本地运行时长")
        self.mode = tk.StringVar(value="finder")
        self.backend = tk.StringVar(value="cdp")
        self.english_full = tk.BooleanVar(value=False)
        self.water_profile = tk.BooleanVar(value=water.FILE.is_file())
        self.skip_cutin = tk.BooleanVar(value=True)
        self.cleanup = tk.BooleanVar(value=False)
        self.maximum = tk.IntVar(value=0)
        defaults = SieteOptions()
        self.idle = tk.IntVar(value=defaults.idle_refresh)
        self.low = tk.IntVar(value=defaults.max3_rest[0])
        self.high = tk.IntVar(value=defaults.max3_rest[1])
        self.subtitle = tk.StringVar()
        self.alert = False
        font = ("Microsoft YaHei UI", 10)
        root.option_add("*Font", font)
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TCombobox", fieldbackground="#ffffff", padding=6)
        style.configure("TSpinbox", padding=4, fieldbackground="#ffffff")
        style.configure("TCheckbutton", background="#ffffff", font=font)
        style.map("TCheckbutton", background=[("active", "#edf6fb")])
        header = tk.Frame(root, bg="#122745", padx=22, pady=10)
        header.pack(fill="x")
        tk.Label(
            header,
            text="GBF    救援助手",
            font=("Microsoft YaHei UI", 16, "bold"),
            bg="#122745",
            fg="#f5fbff",
        ).grid(row=0, column=0, sticky="w")
        tk.Label(
            header,
            textvariable=self.subtitle,
            bg="#122745",
            fg="#abcede",
        ).grid(row=1, column=0, sticky="w")
        header.columnconfigure(0, weight=1)
        tk.Label(
            header,
            textvariable=self.timing,
            bg="#122745",
            fg="#76dbc7",
            font=("Consolas", 18, "bold"),
        ).grid(row=0, column=1, sticky="e")
        tk.Label(header, textvariable=self.label, bg="#122745", fg="#abcede").grid(
            row=1, column=1, sticky="e"
        )
        self.controls = []
        connection = tk.Frame(root, bg="#f1f4f8")
        connection.pack(fill="x", padx=17, pady=(10, 0))
        for value, label in (("cdp", "后台 CDP"), ("desktop", "前台窗口")):
            radio = tk.Radiobutton(
                connection,
                text=label,
                variable=self.backend,
                value=value,
                command=self.switch_mode,
                bg="#f1f4f8",
                fg="#1c4364",
                activebackground="#f1f4f8",
                selectcolor="white",
            )
            radio.pack(side="left", padx=(0, 14))
            self.controls.append(radio)
        self.chrome_btn = tk.Button(
            connection,
            text="打开专用 Chrome",
            command=lambda: self.begin("open"),
            bg="#234567",
            fg="white",
            bd=0,
            padx=14,
            pady=4,
            cursor="hand2",
        )
        self.chrome_btn.pack(side="right")
        tabs = tk.Frame(root, bg="#e0e9f2", padx=3, pady=3)
        tabs.pack(fill="x", padx=16, pady=(8, 0))
        for value, name in (
            ("finder", "英文  ·  大巴 / Finder"),
            ("siete", "七剑  ·  Seofon / シエテHL"),
        ):
            tab = tk.Radiobutton(
                tabs,
                text=name,
                value=value,
                variable=self.mode,
                indicatoron=False,
                command=self.switch_mode,
                selectcolor="#ffffff",
                bg="#e0e9f2",
                activebackground="#f7fafc",
                fg="#143858",
                disabledforeground="#63798d",
                font=("Microsoft YaHei UI", 10, "bold"),
                bd=0,
                pady=6,
                cursor="hand2",
            )
            tab.pack(side="left", expand=True, fill="x")
            self.controls.append(tab)

        form = tk.Frame(root, bg="white", padx=16, pady=9)
        form.pack(fill="x", padx=16, pady=(0, 8))
        form.columnconfigure(0, weight=1)
        self.en = tk.Frame(form, bg="white")
        self.jp = tk.Frame(form, bg="white")
        for panel in (self.en, self.jp):
            panel.grid(row=0, column=0, sticky="ew")
            panel.columnconfigure(1, weight=1)

        def caption(parent, label, row, col=0, color="#374a61"):
            tk.Label(parent, text=label, bg="white", fg=color, anchor="w").grid(
                row=row, column=col, sticky="w", padx=(0, 12), pady=3
            )

        def field(parent, row, label):
            caption(parent, label, row)
            line = tk.Frame(parent, bg="white")
            line.grid(row=row, column=1, sticky="w", pady=3)
            return line

        def spin(parent, var, lower, upper):
            widget = ttk.Spinbox(
                parent, textvariable=var, from_=lower, to=upper, width=5
            )
            widget.pack(side="left")
            self.controls.append(widget)

        def hint(parent, label):
            tk.Label(parent, text=label, fg="#4c6175", bg="white").pack(
                side="left", padx=8
            )

        caption(self.en, "目标副本", 0)
        self.combo = ttk.Combobox(
            self.en,
            width=34,
            state="readonly",
            values=[p["display"] for p in self.profiles.values()],
        )
        self.combo.current(0)
        self.combo.bind("<<ComboboxSelected>>", self.select_profile)
        self.combo.grid(row=0, column=1, sticky="ew")
        self.tier_choice = ttk.Checkbutton(
            self.en,
            text="按人数跨页搜怪 · 优先 1/30 且 HP ≥ 90%，无合适房间时自动刷新",
            variable=self.tiered,
            command=self.sync_cutin,
        )
        self.tier_choice.grid(row=1, column=0, columnspan=2, sticky="w", pady=1)
        self.controls.append(self.tier_choice)
        self.hp_form = tk.Frame(self.en, bg="white")
        self.hp_form.grid(row=2, column=0, columnspan=2, sticky="ew")
        self.rules = tk.Label(
            self.en,
            text="1–2 人 ≥ 50%       3–4 人 ≥ 70%       5–29 人 ≥ 90%",
            bg="white",
            fg="#08786c",
        )
        self.rules.grid(row=2, column=0, columnspan=2, sticky="w", pady=3)
        line = field(self.hp_form, 0, "最低 HP")
        spin(line, self.hp, 0, 100)
        hint(line, "%    优先剩余血量最高的未满员救援")
        checks = [
            ("核对火队截图（沿用当前编成，不切队）", self.fire),
            ("全部满员或低血量时刷新已识别的列表", self.refresh),
            ("入场后保持等待，手动回到 Finder 时继续选本", self.repeat),
        ]
        for i, (label, var) in enumerate(checks):
            cb = ttk.Checkbutton(self.en, text=label, variable=var)
            cb.grid(row=3 + i, column=0, columnspan=2, sticky="w", pady=1)
            self.controls.append(cb)
            if var is self.refresh:
                self.refresh_choice = cb
            if var is self.fire:
                self.fire_choice = cb
        self.water_choice = ttk.Checkbutton(
            self.en,
            variable=self.water_profile,
            command=self.sync_cutin,
            text="水大巴 · 核对 Set A，READY 开 FA，召唤后刷新并复查 FA"
            if water.FILE.is_file()
            else "水大巴 · 需先登记水队与 READY 截图",
        )
        self.water_choice.grid(row=6, column=0, columnspan=2, sticky="w", pady=1)
        self.controls.append(self.water_choice)

        self.full_choice = ttk.Checkbutton(
            self.en,
            text="大巴入场后开启 FULL，观察至下一回合或结算",
            variable=self.english_full,
            command=self.sync_cutin,
        )
        self.full_choice.grid(row=7, column=0, columnspan=2, sticky="w", pady=1)
        self.controls.append(self.full_choice)
        caption(self.jp, "优先选择", 0)
        caption(self.jp, "跨页查找   1/6 人  ·  HP ≥ 90%", 0, 1, "#08786c")
        caption(self.jp, "其他房间", 1)
        caption(self.jp, "1–2 人 ≥ 50%     3–4 人 ≥ 70%     5 人 ≥ 90%", 1, 1)
        self.jp_desktop = tk.Frame(self.jp, bg="white")
        self.jp_desktop.grid(row=2, column=0, columnspan=2, sticky="ew")
        line = field(self.jp_desktop, 0, "FULL 无进展")
        spin(line, self.idle, 1, 60)
        hint(line, "秒后刷新　首次 FULL 前等待 3.5–5 秒")
        caption(
            self.jp_desktop, "598 × 1004 像素窗口，显示书签「本」", 1, color="#8b5c20"
        )
        self.jp_desktop.grid_slaves(row=1, column=0)[0].grid_configure(columnspan=2)
        self.jp_cdp = tk.Frame(self.jp, bg="white")
        self.jp_cdp.grid(row=2, column=0, columnspan=2, sticky="ew")
        caption(
            self.jp_cdp,
            "英文 Seofon (Impossible) 或日文 シエテＨＬ · 当前队伍 FULL",
            0,
            color="#08786c",
        )
        cleanup = ttk.Checkbutton(
            self.jp_cdp,
            text="开始前及每两场检查未确认战斗并打开结算",
            variable=self.cleanup,
        )
        cleanup.grid(row=1, column=0, sticky="w", pady=1)
        self.controls.append(cleanup)
        line = field(self.jp, 3, "三场上限")
        spin(line, self.low, 1, 3600)
        hint(line, "至")
        spin(line, self.high, 1, 3600)
        hint(line, "秒后返回列表")

        ttk.Separator(form).grid(row=1, column=0, sticky="ew", pady=(7, 4))
        shared = tk.Frame(form, bg="white")
        shared.grid(row=2, column=0, sticky="ew")
        line = field(shared, 0, "累计运行")
        spin(line, self.minutes, 1, 600)
        hint(line, "分钟后休息 15–45 分钟，手动恢复")
        self.cdp_form = tk.Frame(shared, bg="white")
        self.cdp_form.grid(row=1, column=0, columnspan=2, sticky="ew")
        line = field(self.cdp_form, 0, "场数上限")
        spin(line, self.maximum, 0, 9999)
        hint(line, "场　0 不限")
        self.cutin_choice = ttk.Checkbutton(
            line, text="帕西瓦尔三技能动画刷新", variable=self.skip_cutin
        )
        self.cutin_choice.pack(side="left", padx=(8, 0))
        self.controls.append(self.cutin_choice)
        actions = tk.Frame(root, bg="#f1f4f8")
        actions.pack(fill="x", padx=16)

        for index in range(12):
            actions.columnconfigure(index, weight=1, uniform="cols")

        def button(label, cmd, row, col, color, fg):
            btn = tk.Button(
                actions,
                text=label,
                command=cmd,
                pady=6,
                bd=0,
                bg=color,
                fg=fg,
                activebackground="#bfdce7",
                cursor="hand2",
                font=("Microsoft YaHei UI", 10, "bold"),
            )
            span = 3 if row == 0 else 4
            btn.grid(
                row=row, column=col * span, columnspan=span, sticky="ew", padx=3, pady=3
            )
            return btn

        self.start_buttons = [
            button("打开截图检查", self.select_file, 0, 0, "#dce8f2", "#1c4364"),
            button(
                "只读检查窗口",
                lambda: self.begin("preview"),
                0,
                1,
                "#dce8f2",
                "#1c4364",
            ),
            button("只计时", lambda: self.begin("timer"), 0, 2, "#dce8f2", "#1c4364"),
            button("开始参战", self.confirm, 1, 0, "#0a7168", "white"),
            button(
                "只监测验证", lambda: self.begin("watch"), 0, 3, "#dce8f2", "#1c4364"
            ),
        ]
        self.rest_btn = button("现在休息", self.rest, 1, 1, "#234567", "white")
        button("停止  F8", self.stop.set, 1, 2, "#9c394b", "white")
        self.banner = tk.Label(
            root,
            textvariable=self.status,
            bg="#f1f4f8",
            fg="#162f4a",
            wraplength=555,
            font=("Microsoft YaHei UI", 10, "bold"),
            anchor="w",
            justify="left",
        )
        self.banner.pack(fill="x", padx=19, pady=(8, 4))
        self.log = tk.Text(
            root,
            wrap="word",
            width=62,
            height=5,
            bg="white",
            fg="#344c64",
            padx=11,
            pady=7,
            bd=0,
            font=font,
        )
        self.log.pack(fill="both", expand=True, padx=17, pady=(0, 4))
        self.switch_mode()
        self.append("识别到验证提示会停止并响铃。F8 可随时停止，休息结束请手动继续。")
        tk.Label(
            root,
            text="外部自动操作可能导致账号受限。计时仅统计本工具，不代表服务器在线时间。",
            fg="#53687f",
            bg="#f1f4f8",
            font=("Microsoft YaHei UI", 9),
            wraplength=565,
        ).pack(pady=(1, 10))
        root.after(100, self.tick)

    def select_profile(self, event):
        self.hp.set(self.profile()["min_hp"])
        self.sync_cutin()

    def water_mode(self):
        return (
            self.backend.get() == "cdp"
            and self.mode.get() == "finder"
            and self.water_profile.get()
            and self.profile().get("reference") == "pbhl"
        )

    def tiered_mode(self):
        return (
            self.backend.get() == "cdp"
            and self.mode.get() == "finder"
            and self.profile().get("reference") == "pbhl"
            and self.tiered.get()
        )

    def sync_cutin(self):
        if self.backend.get() == "cdp" and self.profile().get("reference") == "pbhl":
            self.tier_choice.grid()
        else:
            self.tier_choice.grid_remove()
        if self.tiered_mode():
            self.rules.grid()
            self.hp_form.grid_remove()
            self.refresh_choice.grid_remove()
        else:
            self.rules.grid_remove()
            self.hp_form.grid()
            self.refresh_choice.grid()
        active = self.water_mode()
        if active:
            self.full_choice.grid_remove()
            self.fire_choice.grid_remove()
        else:
            self.fire_choice.grid()
            if self.backend.get() == "cdp":
                self.full_choice.grid()
        self.water_choice.configure(
            state="normal"
            if water.FILE.is_file() and self.profile().get("reference") == "pbhl"
            else "disabled"
        )
        available = self.mode.get() == "siete" or (
            self.english_full.get() and not active
        )
        self.cutin_choice.configure(state="normal" if available else "disabled")

    def switch_mode(self):
        jp = self.mode.get() == "siete"
        cdp = self.backend.get() == "cdp"
        (self.en if jp else self.jp).grid_remove()
        (self.jp if jp else self.en).grid()
        (self.jp_desktop if cdp else self.jp_cdp).grid_remove()
        (self.jp_cdp if cdp else self.jp_desktop).grid()
        for widget in (self.water_choice, self.full_choice, self.cdp_form):
            if cdp:
                widget.grid()
            else:
                widget.grid_remove()
        self.sync_cutin()
        self.chrome_btn.configure(state="normal" if cdp else "disabled")
        self.subtitle.set(
            (
                ("英日七剑   /   " if cdp else "日文七剑   /   ")
                if jp
                else "英文大巴   /   "
            )
            + ("后台 CDP" if cdp else "前台窗口")
        )
        self.start_buttons[0].configure(
            text="检查 TURN 截图" if jp and not cdp else "打开截图检查"
        )
        self.start_buttons[3].configure(text="开始七剑循环" if jp else "开始参战")
        if not self.alert:
            self.status.set(
                "请打开专用 Chrome，手动进入游戏列表，再点「只读检查窗口」"
                if cdp
                else "请先只读检查前台 Chrome 窗口"
            )
        self.append(
            (
                "七剑 · 选择 Seofon (Impossible) 或 シエテＨＬ。只读检查不翻页。"
                if cdp
                else "七剑 · 日文設定4，使用当前编成。只读检查不翻页。"
            )
            if jp
            else (
                "水大巴 · Set A，自动确认 READY Enabled。EP 由游戏处理。"
                if self.water_mode()
                else "大巴 · EP 由游戏处理，默认只参战一次，沿用当前队伍。"
            )
        )

    def append(self, msg):
        self.log.config(state="normal")
        self.log.insert("end", msg + "\n")
        if int(self.log.index("end-1c").split(".")[0]) > 100:
            self.log.delete("1.0", "10.0")
        self.log.see("end")
        self.log.config(state="disabled")

    def profile(self):
        return self.profiles[self.keys[self.combo.current()]]

    def select_file(self):
        from tkinter import filedialog

        path = filedialog.askopenfilename(
            title="本地截图", filetypes=[("截图", "*.webp *.png *.jpg *.jpeg *.bmp")]
        )
        if path:
            self.begin("file", path)

    def confirm(self):
        from tkinter import messagebox

        jp = self.mode.get() == "siete"
        cdp = self.backend.get() == "cdp"
        lines = [
            "即将操作专用 Chrome，切换窗口不会停止。"
            if cdp
            else "5 秒后操作前台 Chrome，切换窗口将停止。"
        ]
        if jp:
            lines.append("七剑将使用当前编成，开启 FULL 后返回列表并继续。")
            if cdp and self.cleanup.get():
                lines.append("会打开未确认战斗的结算页。")
        else:
            lines.append(
                "水大巴将核对 Set A 水队，进场确认 READY Enabled。"
                if self.water_mode()
                else "大巴将核对本地火队后参战。"
                if self.fire.get()
                else "大巴将直接使用当前队伍参战。"
            )
            lines.append(
                "回到 Finder 后会继续参战。" if self.repeat.get() else "只尝试一场。"
            )
            if self.water_mode():
                lines.append(
                    "左侧紫色召唤图标和灰色 Call 同时出现后，刷新一次并重新确认 READY Enabled。"
                )
            elif cdp and self.english_full.get():
                lines.append("入场后开启游戏 FULL，工具观察至回合变化或结算。")
        if cdp:
            if (
                not self.water_mode()
                and self.skip_cutin.get()
                and (jp or self.english_full.get())
            ):
                lines.append("识别到帕西瓦尔三技能动画会刷新一次并复查 FULL。")
            if self.tiered_mode():
                lines.append(
                    "将刷新并跨页查找大巴，按人数分档筛选，优先 1/30 且 HP ≥ 90%。"
                )
            lines.append(
                "达到三场上限会等待。按钮失效或超时会尝试刷新一次并返回救援列表。"
            )
        lines.append("可能消耗 EP 并导致账号受限。F8 停止工具，不会关闭游戏内 FULL。")
        message = "\n".join(lines)
        if messagebox.askokcancel("确认开启自动参战", message, default="cancel"):
            self.begin("join")

    def options(self):
        if self.mode.get() == "siete":
            idle = (
                SieteOptions().idle_refresh
                if self.backend.get() == "cdp"
                else self.idle.get()
            )
            return SieteOptions(idle, (self.low.get(), self.high.get()))
        tiered = self.backend.get() == "cdp" and self.tiered_mode()
        hp = 0 if tiered else self.hp.get()
        if not 0 <= hp <= 100:
            raise ValueError("血量请输入 0 至 100")
        return Options(
            dict(self.profile(), min_hp=hp, tiered=tiered),
            self.fire.get() and not self.water_mode(),
            self.repeat.get(),
            self.refresh.get(),
        )

    def begin(self, kind, path=None):
        from tkinter import TclError

        if self.thread or self.clock.left() > 0:
            return
        try:
            mins = self.minutes.get()
            if not 1 <= mins <= 600:
                raise ValueError("运行分钟请输入 1 至 600")
            opts = self.options() if kind in ("join", "file", "preview") else None
            if self.backend.get() == "cdp" and kind in ("join", "preview", "watch"):
                opts = cdp_session.Config(
                    opts,
                    full=self.english_full.get() or self.water_mode(),
                    water_pbhl=kind != "watch" and self.water_mode(),
                    tiered_pbhl=kind != "watch" and self.tiered_mode(),
                    skip_cutin=self.skip_cutin.get(),
                    cleanup=self.cleanup.get(),
                    maximum=self.maximum.get() if kind == "join" else 0,
                )
        except (TclError, OverflowError):
            self.status.set("请检查数字设置，输入范围内的整数")
            return
        except ValueError as exc:
            self.status.set(str(exc))
            return
        self.alert = False
        self.banner.configure(bg="#f1f4f8", fg="#162f4a")
        self.clock.limit = mins * 60
        self.finished = False
        self.stop.clear()
        self.thread = threading.Thread(
            target=self.worker, args=(kind, opts, path), daemon=True
        )
        self.lock(True)
        self.thread.start()

    def worker(self, kind, options, path):
        emit = self.bus.put
        try:
            if kind == "open":
                emit("正在打开独立的游戏窗口…")
                emit(browser.open_browser(self.stop))
                return
            if kind == "file":
                for line in inspect_file(path, options):
                    emit(line)
                return
            if kind in ("join", "timer"):
                self.clock.start()
            if kind == "timer":
                emit("仅本地计时 · 不读取浏览器或发送输入")
                while not self.stop.wait(0.1):
                    self.clock.check()
                return
            if isinstance(options, cdp_session.Config):
                emit("正在连接专用 Chrome · 按 F8 停止")
                cdp_session.work(
                    kind, options, emit, self.stop, self.clock, inspect_image
                )
                return
            for t in range(5, 0, -1):
                emit(f"{t} 秒后检查 · 请切到游戏所在的 Chrome 窗口")
                if self.stop.wait(1):
                    raise Unsafe("已停止")
            io = Desktop(self.stop.is_set, self.clock)
            if kind == "watch":
                emit("正在监测验证提示 · 仅读取当前游戏窗口 · 按 F8 停止")
                while not self.stop.is_set():
                    io.read(siete=True)
                    io.frame()
                    io.sleep(3)
                return
            if isinstance(options, SieteOptions):
                SieteSession(io, options, emit).start(preview=kind == "preview")
                return
            if kind == "preview":
                text = io.read()
                for line in inspect_image(io.frame(), options, text):
                    emit(line)
                return
            run_session(io, options, emit)
        except VerificationRequired:
            self.stop.set()
            emit(VerificationRequired())
        except Unsafe as e:
            emit("已停止 · " + str(e))
        except (ConnectionError, TimeoutError):
            emit("已停止 · 专用 Chrome 无响应或断开，无法确认页面，请手动检查")
        except Exception as e:  # noqa: BLE001 - stop the worker and keep private page data out of the UI
            emit(f"已停止 · {type(e).__name__}，未重试")
        finally:
            if kind in ("join", "timer"):
                self.clock.pause()
            emit(None)

    def rest(self):
        self.stop.set()
        self.clock.rest()
        self.finished = False
        self.lock(True)
        self.append(f"本次休息 {self.clock.last_minutes} 分钟。保留浏览器。")

    def lock(self, on):
        for c in self.controls + self.start_buttons:
            c.configure(state="disabled" if on else "normal")
        self.combo.config(state="disabled" if on else "readonly")
        self.chrome_btn.configure(
            state="disabled" if on or self.backend.get() != "cdp" else "normal"
        )
        if not on:
            self.sync_cutin()
        self.rest_btn.config(
            state="disabled"
            if self.clock.until is not None and self.clock.left() > 0
            else "normal"
        )

    def tick(self):
        if (
            os.name == "nt"
            and self.thread
            and ctypes.windll.user32.GetAsyncKeyState(0x77) & 0x8001
        ):
            self.stop.set()
        while not self.bus.empty():
            msg = self.bus.get_nowait()
            if msg is None:
                self.thread = None
                self.lock(self.clock.left() > 0)
                if self.stop.is_set() and not self.alert:
                    self.status.set("已停止")
                continue
            if isinstance(msg, VerificationRequired):
                self.alert = True
                self.banner.configure(bg="#941e35", fg="white")
                self.status.set(str(msg))
                self.append(str(msg))
                self.root.bell()
                continue
            self.status.set(msg if len(msg) <= 70 else "正在分析救援列表")
            if "秒后检查" not in msg:
                self.append(msg)
        if self.clock.until is not None:
            self.label.set("剩余休息时间")
            self.timing.set(mmss(math.ceil(self.clock.left())))
            if self.clock.left() > 0:
                self.status.set(
                    f"休息中 · 本次 {self.clock.last_minutes} 分钟 · 停止所有输入"
                )
                self.rest_btn.config(state="disabled")
            elif not self.finished and not self.thread:
                self.finished = True
                self.clock.until = None
                self.clock.accumulated = 0
                self.lock(False)
                self.status.set("休息结束 · 请手动选择是否继续")
                self.root.bell()
        else:
            self.label.set("累计运行时长")
            self.timing.set(mmss(self.clock.elapsed()))
        self.root.after(100, self.tick)

    def close(self):
        self.stop.set()
        self.root.destroy()


def main():
    ap = argparse.ArgumentParser(description="GBF 救援助手。命令行仅支持离线检查。")
    ap.add_argument("--inspect", nargs="+", type=Path)
    ap.add_argument("--raid", default="pbhl")
    ns = ap.parse_args()
    if ns.inspect:
        options = Options(load_profiles()[ns.raid])
        for path in ns.inspect:
            try:
                print("\n".join(inspect_file(path, options)))
            except Unsafe as e:
                print(str(e))
                return 1
        return 0
    dpi_aware()
    import tkinter as tk

    root = tk.Tk()
    Desk(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
