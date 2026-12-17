"""CLI and Qt integration tests with isolated, offline local state."""

import fcntl
import importlib.util
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch


class Clients(unittest.TestCase):
    def setUp(self) -> None:
        folder = self.enterContext(TemporaryDirectory())
        self.enterContext(
            patch.dict(os.environ, XDG_CONFIG_HOME=folder, XDG_CACHE_HOME=folder)
        )
        # Simulate a second widget syncing. The test process must never reach a feed.
        cache = Path(folder) / "model-pulse"
        cache.mkdir()
        lock = self.enterContext((cache / "sync.lock").open("w"))
        fcntl.flock(lock, fcntl.LOCK_EX)

    def cli(self, *args: str) -> str:
        return subprocess.check_output(
            [sys.executable, "-m", "which_llm_today", *args], text=True
        )

    def test_entry_points_share_preferences(self) -> None:
        self.assertIn("Quality + cost", self.cli("view", "qc"))
        self.cli("add", "Another Model")
        report = json.loads(self.cli("--json", "show"))
        self.assertEqual(report["version"], 2)
        legacy = subprocess.check_output(
            [sys.executable, str(Path(__file__).with_name("pulse.py")), "show"]
        )
        self.assertEqual(json.loads(legacy), report)
        self.assertIn("* Another Model", self.cli("models"))
        self.assertIn("Another Model", self.cli("sources"))
        self.assertIn("Agent Arena (index)", self.cli("history", "arena"))
        self.assertIn("No current pick", self.cli())

    def test_radar_comparison(self) -> None:
        history = self.cli("--demo", "history", "radar")
        self.assertRegex(history, r"Medium +High +XHigh")
        self.assertRegex(
            history,
            r"2026-12-14 +GPT-6.3 Astra +120.00 / 3.00 +127.00 / 8.00 +132.00 / 10.00",
        )
        self.assertEqual(history.count("GPT-6.3 Astra"), 3)
        latest = self.cli("--demo", "sources")
        self.assertIn("127.00 / 8.00", latest)
        self.assertNotIn("125.00 / 6.00", latest)

    def test_errors_leave_preferences_unchanged(self) -> None:
        before = self.cli("show", "--json")
        for args in (["view", "x"], ["add"], ["penalty", "-1"], ["remove", "missing"]):
            with self.assertRaises(subprocess.CalledProcessError):
                subprocess.run(
                    [sys.executable, "-m", "which_llm_today", *args],
                    capture_output=True,
                    check=True,
                )
        self.assertEqual(self.cli("show", "--json"), before)

    @unittest.skipUnless(
        importlib.util.find_spec("PySide6"), "optional tray dependencies"
    )
    def test_shared_panel_toggles_all_seven_views(self) -> None:
        with patch.dict(
            os.environ, QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software"
        ):
            from PySide6.QtCore import QPoint, QProcess, Qt
            from PySide6.QtTest import QTest
            from PySide6.QtWidgets import QApplication

            from which_llm_today.report import VIEWS
            from which_llm_today.tray import Tray

            app = QApplication.instance() or QApplication([])
            tray = Tray(app)
            self.addCleanup(tray.stop)
            self.addCleanup(tray.view.close)
            tray.view.show()
            tray.root.reopened.emit()

            def wait_for_report(mode: str) -> None:
                for _ in range(120):
                    QTest.qWait(20)
                    if (
                        tray.process.state() == QProcess.NotRunning
                        and tray.item.toolTip().startswith(VIEWS[mode] + " ·")
                    ):
                        break
                self.assertEqual(json.loads(self.cli("show", "--json"))["view"], mode)
                self.assertTrue(tray.item.toolTip().startswith(VIEWS[mode] + " ·"))

            wait_for_report("q")
            for x, mode in [
                (95, "q"),
                (260, "qc"),
                (425, "qct"),
                (95, "ct"),
                (425, "c"),
                (95, "qc"),
                (260, "q"),
                (425, "qt"),
                (95, "t"),
            ]:
                QTest.mouseClick(
                    tray.view, Qt.LeftButton, Qt.NoModifier, QPoint(x, 148)
                )
                wait_for_report(mode)
            for x, y, workload in [
                (255, 107, "general"),
                (425, 107, "creative"),
                (96, 144, "terminal"),
                (255, 144, "web"),
                (425, 144, "migration"),
                (96, 107, "coding"),
            ]:
                QTest.mouseClick(
                    tray.view, Qt.LeftButton, Qt.NoModifier, QPoint(453, 66)
                )
                QTest.qWait(70)
                QTest.mouseClick(tray.view, Qt.LeftButton, Qt.NoModifier, QPoint(x, y))
                QTest.qWait(65)
                wait_for_report("t")
                self.assertEqual(
                    json.loads(self.cli("show", "--json"))["workload"], workload
                )
            self.cli("view", "q")
            tray.root.reopened.emit()
            wait_for_report("q")
