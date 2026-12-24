import queue
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from raid_desk import Desk, mmss
from raid_session import BreakClock, Options, Resting
from raid_vision import Unsafe, load_profiles
from windows_local import Desktop


class GuardTests(unittest.TestCase):
    def test_stop_event_no_mouse(self):
        d = object.__new__(Desktop)
        d.clock = BreakClock()
        d.u = MagicMock()
        d.stopped = lambda: True
        with self.assertRaises(Unsafe):
            d.click((250, 650), None)
        d.u.mouse_event.assert_not_called()
        d.u.SetCursorPos.assert_not_called()

    def test_can_stop_on_focus_change(self):
        d = object.__new__(Desktop)
        d.clock = BreakClock()
        d.hwnd = 232
        d.u = MagicMock()
        d.u.GetAsyncKeyState.return_value = 0
        d.u.GetForegroundWindow.return_value = 678
        d.stopped = lambda: False
        with self.assertRaises(Unsafe):
            d.click((250, 650), None)
        d.u.mouse_event.assert_not_called()
        d.u.SetCursorPos.assert_not_called()

    def test_rest_can_never_click(self):
        d = object.__new__(Desktop)
        d.clock = BreakClock()
        d.clock.rest()
        d.u = MagicMock()
        with self.assertRaises(Resting):
            d.click((250, 650), None)
        d.u.mouse_event.assert_not_called()

    def test_timer_only(self):
        state = SimpleNamespace(
            clock=BreakClock(), stop=threading.Event(), bus=queue.Queue()
        )
        state.stop.set()
        with patch("raid_desk.Desktop") as desk:
            Desk.worker(state, "timer", Options(load_profiles()["pbhl"]), None)
            desk.assert_not_called()
        self.assertFalse(state.bus.empty())
        self.assertEqual(mmss(2700), "45:00")

    def test_ui_worker_default(self):
        opts = Options(load_profiles()["pbhl"])
        self.assertFalse(opts.fire or opts.repeat or opts.refresh)
        state = SimpleNamespace(
            clock=BreakClock(), stop=threading.Event(), bus=queue.Queue()
        )
        state.stop.set()
        with patch("raid_desk.Desktop") as desk:
            Desk.worker(state, "join", opts, None)
            desk.assert_not_called()
