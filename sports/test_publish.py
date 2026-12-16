# ????? ??? ??? ?? ?? ?? ??? ????.
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError

import publish
import run_slots as slots


class PublishTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.pause = self.root / "pause"
        for p in (patch.object(slots, "PAUSE", str(self.pause)),
                  patch.object(publish, "PAUSE", str(self.pause)),
                  patch.object(slots, "POSTS", tmp.name),
                  patch.object(slots, "BUILD", tmp.name),
                  patch.dict(os.environ, {"IG_ACCESS_TOKEN": "test", "IG_USER_ID": "test",
                                          "GITHUB_REPOSITORY": "test", "THREADS_USER_ID": ""}),
                  patch.object(slots, "commit"), patch.object(slots.subprocess, "run")):
            p.start()
            self.addCleanup(p.stop)

    def test_refusal(self):
        for status, body, expected in [(403, b'{"error":{"code":4,"error_subcode":2207051}}', 75),
                                       (429, b"busy", 75), (400, b"bad", 1)]:
            error = HTTPError("mock", status, "", {}, io.BytesIO(body))
            with patch("urllib.request.urlopen", side_effect=error), self.assertRaises(SystemExit) as stop:
                publish.call("user/media_publish")
            self.assertEqual(stop.exception.code, expected)

    def test_stop_and_stay_paused(self):
        run = slots.subprocess.run
        run.return_value.returncode = 0
        with patch.object(sys, "argv", ["run", "--publish", "--now", "2026-12-15T16:00Z"]), patch.object(slots, "publish", return_value=False) as post:
            self.pause.touch()
            with self.assertRaises(SystemExit):
                slots.main()
            post.assert_not_called()

    def test_carousel_and_reel_limit(self):
        out = self.root / "kit"
        out.mkdir()
        (out / "reel.mp4").touch()
        for key, codes in [("carousel", [0, 75]), ("reel", [0, 0, 75])]:
            slots.subprocess.run.side_effect = [SimpleNamespace(returncode=c) for c in codes]
            self.assertFalse(slots.publish(key, out, True))
            self.assertTrue(self.pause.exists())
            slots.commit.assert_any_call("sports: pause Instagram publishing", str(self.pause))
            self.pause.unlink()

    def test_live_keep_receipt(self):
        slots.subprocess.run.return_value.returncode = 0
        def extra_failed(key, out, manual):
            Path(out).mkdir()
            (Path(out) / "published.json").touch()
            return False
        with patch.object(slots, "watching", return_value=True), patch.object(slots, "publish", extra_failed):
            self.assertTrue(slots.watch(1))
        self.assertTrue(list(self.root.glob("*/published.json")))

    def test_limit_stops_remaining_slots(self):
        def refused(*args):
            self.pause.touch()
            return False
        slots.subprocess.run.return_value.returncode = 0
        with patch.object(sys, "argv", ["run", "--publish", "--now", "2026-12-15T16:00Z"]), patch.object(slots, "publish", side_effect=refused) as post:
            with self.assertRaises(SystemExit) as stop:
                slots.main()
            self.assertEqual(stop.exception.code, 1)
            post.assert_called_once()

    def test_success(self):
        out = self.root / "kit"
        out.mkdir()
        (out / "reel.mp4").touch()
        slots.subprocess.run.return_value.returncode = 0
        self.assertTrue(slots.publish("nba", out, True))
        self.assertEqual(slots.subprocess.run.call_count, 3)
        self.assertFalse(self.pause.exists())

    def test_unfinished_container(self):
        with patch.object(publish, "request", return_value={"status_code": "IN_PROGRESS"}), patch("time.sleep"):
            with self.assertRaises(SystemExit):
                publish.wait("mock", 1)
