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

from raid_session import BreakClock, Options, run_session
from raid_vision import (
    TEAM_FILE,
    Unsafe,
    choose,
    load_profiles,
    normalize,
    party_check,
    scan,
)
from windows_local import Desktop, dpi_aware


def inspect_image(im, options, text=""):
    if normalize(im, "party"):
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
    hit = choose(cards)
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
        root.title("GBF   /   救援助手")
        root.configure(bg="#f1f4f8")
        root.resizable(True, True)
        root.minsize(586, 635)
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
        self.status = tk.StringVar(value="就绪 · 尚未操作游戏")
        self.timing = tk.StringVar(value="00:00")
        self.label = tk.StringVar(value="本地运行时长")
        self.kind = ""
        font = ("Microsoft YaHei UI", 10)
        root.option_add("*Font", font)
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TCombobox", fieldbackground="#ffffff", padding=6)
        style.configure("TSpinbox", padding=4, fieldbackground="#ffffff")
        style.configure("TCheckbutton", background="#ffffff", font=font)
        style.map("TCheckbutton", background=[("active", "#edf6fb")])
        header = tk.Frame(root, bg="#122745", padx=22, pady=15)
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
            text="英文 Finder    /    Chrome 前台窗口",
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
        form = tk.Frame(root, bg="white", padx=16, pady=12)
        form.pack(fill="x", padx=16, pady=(14, 10))
        form.columnconfigure(1, weight=1)

        def caption(label, row):
            tk.Label(form, text=label, bg="white", fg="#374a61", anchor="w").grid(
                row=row, column=0, sticky="w", padx=(0, 15), pady=5
            )

        caption("目标副本", 0)
        self.combo = ttk.Combobox(
            form,
            width=34,
            state="readonly",
            values=[p["display"] for p in self.profiles.values()],
        )
        self.combo.current(0)
        self.combo.bind(
            "<<ComboboxSelected>>", lambda _: self.hp.set(self.profile()["min_hp"])
        )
        self.combo.grid(row=0, column=1, sticky="ew")
        caption("最低血量 %", 1)
        caption("休息前运行分钟", 2)
        self.controls = []
        for row, var, upper, lower, desc in [
            (1, self.hp, 100, 0, "优先剩余血量最高的未满员救援"),
            (2, self.minutes, 600, 1, "达到后暂停 15–45 分钟，手动恢复"),
        ]:
            line = tk.Frame(form, bg="white")
            line.grid(row=row, column=1, sticky="w", pady=4)
            spin = ttk.Spinbox(line, textvariable=var, from_=lower, to=upper, width=5)
            spin.pack(side="left")
            self.controls.append(spin)
            tk.Label(line, text=desc, fg="#4c6175", bg="white").pack(
                side="left", padx=10
            )
        ttk.Separator(form).grid(row=3, column=0, columnspan=2, pady=6, sticky="ew")
        checks = [
            ("核对本地队伍截图　关闭时沿用游戏当前队伍", self.fire),
            ("全部满员或低血量时刷新已识别的列表", self.refresh),
            ("入场后保持等待，手动回到 Finder 时继续选本", self.repeat),
        ]
        for i, (label, var) in enumerate(checks):
            cb = ttk.Checkbutton(form, text=label, variable=var)
            cb.grid(row=4 + i, column=0, columnspan=2, sticky="w", pady=2)
            self.controls.append(cb)
        actions = tk.Frame(root, bg="#f1f4f8")
        actions.pack(fill="x", padx=16)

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
            btn.grid(row=row, column=col, sticky="ew", padx=3, pady=3)
            actions.columnconfigure(col, weight=1, uniform="cols")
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
        ]
        self.rest_btn = button("现在休息", self.rest, 1, 1, "#234567", "white")
        button("停止  F8", self.stop.set, 1, 2, "#9c394b", "white")
        tk.Label(
            root,
            textvariable=self.status,
            bg="#f1f4f8",
            fg="#162f4a",
            wraplength=555,
            font=("Microsoft YaHei UI", 10, "bold"),
            anchor="w",
            justify="left",
        ).pack(fill="x", padx=19, pady=(10, 4))
        self.log = tk.Text(
            root,
            wrap="word",
            width=62,
            height=7,
            bg="white",
            fg="#344c64",
            padx=11,
            pady=7,
            bd=0,
            font=font,
        )
        self.log.pack(fill="both", expand=True, padx=17, pady=(0, 4))
        self.append("建议先打开截图或只读检查。实机开始前有 5 秒切换到游戏。")
        self.append("出现验证、失焦或不明画面将停止。F8 可停止，休息结束不会自动点按。")
        tk.Label(
            root,
            text="外部自动操作可能导致账号受限。计时仅统计本工具，不代表服务器在线时间。",
            fg="#53687f",
            bg="#f1f4f8",
            font=("Microsoft YaHei UI", 9),
            wraplength=565,
        ).pack(pady=(1, 10))
        root.after(100, self.tick)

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

        message = (
            "将在 5 秒后读取前台 Chrome，选择救援并点击参战确认。\n"
            + (
                "需要通过本地队伍画面核对。"
                if self.fire.get()
                else "将直接使用当前队伍。"
            )
            + (
                "\n返回 Finder 时会继续选择下一场。"
                if self.repeat.get()
                else "\n只尝试一次。"
            )
            + "\n会消耗游戏内 EP，并可能导致账号受限。"
        )
        if messagebox.askokcancel("确认开启自动参战", message, default="cancel"):
            self.begin("join")

    def begin(self, kind, path=None):
        from tkinter import TclError

        if self.thread or self.clock.left() > 0:
            return
        try:
            hp = self.hp.get()
            mins = self.minutes.get()
            if not 0 <= hp <= 100 or not 1 <= mins <= 600:
                raise ValueError
        except (TclError, ValueError, OverflowError):
            self.status.set("血量请输入 0 至 100，运行分钟请输入 1 至 600")
            return
        self.clock.limit = mins * 60
        self.finished = False
        self.kind = kind
        self.stop.clear()
        opts = Options(
            dict(self.profile(), min_hp=hp),
            self.fire.get(),
            self.repeat.get(),
            self.refresh.get(),
        )
        self.thread = threading.Thread(
            target=self.worker, args=(kind, opts, path), daemon=True
        )
        self.lock(True)
        self.thread.start()

    def worker(self, kind, options, path):
        emit = self.bus.put
        try:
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
            for t in range(5, 0, -1):
                emit(f"{t} 秒后检查 · 请切到游戏所在的 Chrome 窗口")
                if self.stop.wait(1):
                    raise Unsafe("已停止")
            io = Desktop(self.stop.is_set, self.clock)
            if kind == "preview":
                text = io.read()
                for line in inspect_image(io.frame(), options, text):
                    emit(line)
                return
            run_session(io, options, emit)
        except Unsafe as e:
            emit("已停止 · " + str(e))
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
                if self.stop.is_set():
                    self.status.set("已停止")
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
            self.label.set("本地运行时长")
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
