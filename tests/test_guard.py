import os
import subprocess
from unittest import TestCase, skipUnless
from unittest.mock import patch

from PIL import Image

import gbf_auto
from raid_session import (
    BreakClock,
    Options,
    Resting,
    ep_notice,
    is_battle,
    run_session,
    safe_text,
)
from raid_vision import (
    TEAM_BOXES,
    Card,
    Unsafe,
    choose,
    load_profiles,
    party_check,
    scan,
    uia_rows,
)
from windows_local import uia, uia_args

PROFILE = load_profiles()["pbhl"]
TITLE = PROFILE["title"]
COUNTS = [4, 1, 2, 2, 2]


def list_text(ns=COUNTS):
    return "Backup Requests\nFinder\n" + "\n".join(
        f"{TITLE}\nHP EP {n}/30 01:15:11 EP 1/2 Quest Host: Test" for n in ns
    )


PARTY = "Auto Select\nSet B\nDrop Items\nCancel\nOK"
LIST = os.environ.get("LIST_IMAGE", "")
FIRE = os.environ.get("PARTY_IMAGE", "")


class Timers(TestCase):
    def setUp(self):
        self.now = 0
        self.clock = BreakClock(1, now=lambda: self.now, choose=lambda lo, hi: lo)
        self.clock.start()

    def test_exact_break(self):
        self.now = 60
        with self.assertRaises(Resting):
            self.clock.check()
        self.assertEqual(self.clock.last_minutes, 15)
        self.assertEqual(self.clock.left(), 900)
        self.now += 450
        with self.assertRaises(Resting):
            self.clock.start()
        self.assertEqual(self.clock.elapsed(), 60)

    def test_manual_resume(self):
        self.clock.rest()
        self.now += 905
        with self.assertRaises(Resting):
            self.clock.check()
        self.clock.start()
        self.assertEqual(self.clock.elapsed(), 0)

    def test_accumulated_across_joins(self):
        self.now += 31
        self.clock.pause()
        self.now += 20
        self.clock.start()
        self.now += 29
        with self.assertRaises(Resting):
            self.clock.check()

    def test_max(self):
        clock = BreakClock(45, now=lambda: self.now, choose=lambda lo, hi: hi)
        clock.start()
        clock.rest()
        self.assertEqual(clock.left(), 2700)
        self.now += 2
        clock.rest()
        self.assertEqual(clock.left(), 2698)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            BreakClock(1, 55, 15)


class Rules(TestCase):
    def test_local_alert(self):
        for sample in (
            "",
            "CAPTCHA",
            "Access Verification",
            "Enter the verification below.",
            "Enter verification here",
            "画像認証",
            "Maintenance",
            "Verification required",
            "security check",
            "maximum number",
            "参戦人数が上限",
            "認証",
            "验证码",
        ):
            with self.subTest(sample=sample), self.assertRaises(Unsafe):
                safe_text(sample)

    def test_ep(self):
        self.assertTrue(ep_notice(safe_text("EP has been automatically restored.")))
        self.assertTrue(is_battle(safe_text("EP Auto-Refill\nTURN 2")))
        for text in ("Refill EP?", "Not enough EP", "Use a soul berry"):
            with self.assertRaises(Unsafe):
                safe_text(text)

    def test_uia_multidigit(self):
        self.assertEqual(
            uia_rows(list_text([15, 29, 30]), PROFILE), [(15, 30), (29, 30), (30, 30)]
        )
        self.assertEqual(uia_rows(TITLE + " 3/6", PROFILE), [])

    def test_desk_reader_only(self):
        args = uia_args(987654)
        self.assertEqual(args[args.index("-Hwnd") + 1], "987654")
        self.assertTrue(args[args.index("-File") + 1].endswith("raid_reader.ps1"))
        self.assertNotIn("-Action", args)
        self.assertNotIn("Bypass", args)
        with self.assertRaises(Unsafe):
            uia_args(0)
        with (
            patch(
                "windows_local.subprocess.run",
                return_value=subprocess.CompletedProcess([], 13, b""),
            ),
            self.assertRaises(Unsafe),
        ):
            uia(11)

    def test_desk_reader_verification(self):
        with (
            patch(
                "windows_local.subprocess.run",
                return_value=subprocess.CompletedProcess([], 0, b"Access Verification"),
            ),
            self.assertRaises(Unsafe),
        ):
            uia(11)

    def test_legacy_stops_before_initial_input(self):
        for sample in (
            "Unexpected page",
            "画像認証",
            "",
            "救援依頼一覧 新着マルチ 救援検索 CAPTCHA",
        ):
            with (
                self.subTest(sample=sample),
                patch.object(gbf_auto, "find_hwnd", return_value=42),
                patch.object(gbf_auto, "is_window", return_value=True),
                patch.object(gbf_auto, "is_gbf_window", return_value=True),
                patch.object(gbf_auto, "ensure_fg", return_value=True),
                patch.object(gbf_auto, "read_text", return_value=sample),
                patch.object(gbf_auto, "log"),
                patch.object(
                    gbf_auto, "ctrl_home", side_effect=KeyboardInterrupt
                ) as key,
                patch("sys.argv", ["gbf_auto.py"]),
            ):
                with self.assertRaises(gbf_auto.ManualCheck):
                    gbf_auto.run()
                key.assert_not_called()

    def test_legacy_text_uses_stdout(self):
        with (
            patch.object(gbf_auto.os, "remove"),
            patch.object(gbf_auto, "is_window", return_value=True),
            patch.object(
                gbf_auto.subprocess,
                "run",
                return_value=subprocess.CompletedProcess(
                    [], 0, "救援依頼一覧".encode()
                ),
            ) as run,
        ):
            self.assertEqual(gbf_auto.checked_text(22), "救援依頼一覧")
            self.assertNotIn("-OutFile", run.call_args.args[0])
            self.assertEqual(run.call_args.args[0][-2:], ["-Hwnd", "22"])

    def test_legacy_card_log_omits_player_name(self):
        cards = [
            {
                "i": 2,
                "name": "Private host",
                "time": "01:00:00",
                "hp": 75,
                "count": 3,
                "ym": 16,
            }
        ]
        self.assertEqual(
            gbf_auto.log_cards(cards), [{"i": 2, "hp": 75, "count": 3, "ym": 16}]
        )

    def test_legacy_read_failure_stops(self):
        with (
            patch.object(
                gbf_auto,
                "read_text",
                side_effect=subprocess.TimeoutExpired("reader", 10),
            ),
            self.assertRaises(gbf_auto.ManualCheck),
        ):
            gbf_auto.checked_text(14)

    def test_legacy_captcha_no_screenshot_by_default(self):
        with patch.object(gbf_auto, "grab") as grab, patch.object(gbf_auto, "log"):
            gbf_auto.handle_captcha_stop(42)
            grab.assert_not_called()

    def test_legacy_empty_page_blocks_input(self):
        with (
            patch.object(gbf_auto, "is_gbf_window", return_value=True),
            patch.object(gbf_auto, "user32") as user32,
            patch.object(gbf_auto, "read_text", return_value=""),
        ):
            user32.GetForegroundWindow.return_value = 42
            with self.assertRaises(gbf_auto.ManualCheck):
                gbf_auto.input_allowed(42)
            user32.mouse_event.assert_not_called()
            user32.keybd_event.assert_not_called()

    def test_legacy_bookmark_bad_exit_code(self):
        with (
            patch.object(gbf_auto, "log"),
            patch.object(
                gbf_auto.subprocess,
                "run",
                return_value=subprocess.CompletedProcess([], 1, b"BOOKMARK_INVOKED"),
            ),
        ):
            self.assertFalse(gbf_auto.do_bookmark(22))

    def test_ties(self):
        a = [
            Card(i, "name", n, 30, h, (0, 0), s, 0)
            for i, (n, h, s) in enumerate([(30, 99, "full"), (5, 23, ""), (4, 23, "")])
        ]
        self.assertEqual(choose(a).index, 2)

    def test_no_text_before_click(self):
        for bad in [
            "",
            "Images",
            "Backup Requests Finder verification code",
            "Access Verification",
        ]:
            io = FakeIO([bad], [])
            with self.assertRaises(Unsafe):
                run_session(io, Options(PROFILE), lambda m: None)
            self.assertEqual(io.clicked, [])


class FakeIO:
    def __init__(self, texts, frames, stop_at=None):
        self.texts = iter(texts)
        self.frames = iter(frames)
        self.clicked = []
        self.now = 0
        self.stop_at = stop_at

    def check(self):
        if self.stop_at is not None and self.now >= self.stop_at:
            raise Resting("stop")

    def read(self):
        self.check()
        return next(self.texts)

    def frame(self):
        self.check()
        return next(self.frames)

    def sleep(self, t):
        self.now += t
        self.check()

    def click(self, point, img):
        self.check()
        self.clicked.append(point)


@skipUnless(LIST and FIRE, "Optional sample tests need LIST_IMAGE and PARTY_IMAGE")
class Samples(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.f = Image.open(LIST).convert("RGB")
        cls.p = Image.open(FIRE).convert("RGB")

    def run_io(self, io, **kw):
        log = []
        run_session(io, Options(PROFILE, **kw), log.append, now=lambda: io.now)
        return log

    def test_real_ocr(self):
        cards, mode, _ = scan(self.f, PROFILE)
        self.assertEqual(mode, "Tesseract")
        self.assertEqual([c.count for c in cards], COUNTS)
        self.assertEqual([c.title for c in cards], [TITLE] * 5)
        self.assertTrue(all(c.capacity == 30 and not c.reason for c in cards))
        self.assertEqual(choose(cards).index, 1)
        self.assertTrue(36 < cards[0].hp < 42)

    def test_full(self):
        cards, _, _ = scan(self.f, PROFILE, list_text([30] * 5))
        self.assertIsNone(choose(cards))

    def test_different_raid(self):
        cards, _, _ = scan(
            self.f, {**PROFILE, "title": "Wings of Terror", "reference": None}
        )
        self.assertIsNone(choose(cards))

    def test_threshold(self):
        cards, _, _ = scan(self.f, {**PROFILE, "min_hp": 75}, list_text())
        self.assertIsNone(choose(cards))

    def test_formation(self):
        self.assertEqual(party_check(self.p), ((345, 752), []))
        for name, (l, t, r, b) in TEAM_BOXES.items():
            altered = self.p.copy()
            altered.paste((50, 45, 37), (l, t + 187, r, b + 187))
            self.assertIn(name, party_check(altered)[1])
            self.assertEqual(party_check(altered, False)[1], [])

    def test_friend_ignored(self):
        altered = self.p.copy()
        altered.paste((72, 34, 98), (22, 450, 431, 546))
        self.assertEqual(party_check(altered)[1], [])

    def test_missing_button(self):
        altered = self.p.copy()
        altered.paste((50, 40, 30), (235, 730, 446, 771))
        with self.assertRaises(Unsafe):
            party_check(altered, False)

    def test_dpi(self):
        for scale in [0.8, 0.9, 1, 1.1, 1.25, 1.5, 2]:
            with self.subTest(scale=scale):

                def placed(im, scale=scale):
                    s = im.resize(
                        tuple(round(k * scale) for k in im.size),
                        Image.Resampling.LANCZOS,
                    )
                    wide = Image.new("RGB", (s.width + 70, s.height + 137), "#141418")
                    wide.paste(s, (20, 111))
                    return wide

                cards, _, _ = scan(placed(self.f), PROFILE, list_text())
                self.assertEqual(choose(cards).index, 1)
                self.assertLess(abs(choose(cards).point[0] - (20 + 274 * scale)), 5)
                point, errors = party_check(placed(self.p), True)
                self.assertEqual(errors, [])
                self.assertLess(abs(point[1] - (111 + 752 * scale)), 5)

    def test_join(self):
        for fire in [True, False]:
            io = FakeIO(
                [list_text(), list_text(), PARTY, PARTY, "TURN 1"],
                [self.f, self.f, self.p, self.p],
            )
            out = self.run_io(io, fire=fire)
            self.assertEqual(io.clicked, [(274, 453), (345, 752)])
            self.assertNotIn("Test", str(out))

    def test_automatic_ep(self):
        io = FakeIO(
            [
                list_text(),
                list_text(),
                "EP has been automatically restored.",
                PARTY,
                PARTY,
                "EP Auto-Refill",
                "TURN 1",
            ],
            [self.f, self.f, self.p, self.p],
        )
        self.run_io(io)
        self.assertEqual(len(io.clicked), 2)

    def test_stop_before_ok(self):
        for case in [
            "Access Verification",
            "Refill EP?",
            "Unknown page",
            "Raid is full",
            "",
        ]:
            io = FakeIO(
                [list_text(), list_text(), PARTY, case], [self.f, self.f, self.p]
            )
            with self.assertRaises(Unsafe):
                self.run_io(io)
            self.assertEqual(len(io.clicked), 1)

    def test_break_before_ok(self):
        io = FakeIO(
            [list_text(), list_text(), PARTY, PARTY],
            [self.f, self.f, self.p, self.p],
            0.7,
        )
        with self.assertRaises(Resting):
            self.run_io(io)
        self.assertEqual(len(io.clicked), 1)

    def test_no_double_confirm(self):
        io = FakeIO(
            [list_text(), list_text(), PARTY, PARTY] + [PARTY] * 30,
            [self.f, self.f, self.p, self.p],
        )
        with self.assertRaises(Unsafe):
            self.run_io(io)
        self.assertEqual(len(io.clicked), 2)

    def test_changed_card(self):
        alt = self.f.copy()
        alt.paste((0, 0, 0), (164, 515, 378, 527))
        io = FakeIO([list_text(), list_text()], [self.f, alt])
        with self.assertRaises(Unsafe):
            self.run_io(io)
        self.assertEqual(io.clicked, [])

    def test_count_changed(self):
        io = FakeIO([list_text(), list_text([30, 1, 2, 2, 2])], [self.f, self.f])
        with self.assertRaises(Unsafe):
            self.run_io(io)
        self.assertEqual(io.clicked, [])

    def test_wait_and_return(self):
        one = [list_text(), list_text(), PARTY, PARTY, "TURN 1"]
        frames = [self.f, self.f, self.p, self.p]
        io = FakeIO(
            one
            + ["TURN 2", "QUEST RESULT", list_text()]
            + one
            + ["Access verification"],
            frames * 2,
        )
        with self.assertRaises(Unsafe):
            self.run_io(io, repeat=True)
        self.assertEqual(io.clicked, [(274, 453), (345, 752)] * 2)

    def test_refresh(self):
        full = list_text([30] * 5)
        io = FakeIO([full, full, "Access Verification"], [self.f] * 3)
        with self.assertRaises(Unsafe):
            self.run_io(io, refresh=True)
        self.assertEqual(io.clicked, [(437, 292)])
