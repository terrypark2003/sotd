# 인스타그램 게시 제한과 오류 후 실제 게시 확인을 검증한다.
import json
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError

import approval
import publish
import run_slots as slots
import threads


class PublishTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.pause = self.root / "pause"
        for p in (patch.object(slots, "PAUSE", str(self.pause)),
                  patch.object(publish, "PAUSE", str(self.pause)),
                  patch.object(slots, "POSTS", tmp.name),
                  patch.object(slots, "BUILD", str(self.root / "build")),
                  patch.object(slots, "STATE", str(self.root / "state.json")),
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

    def draft(self, key="nba", video=True):
        kit = self.root / key
        kit.mkdir()
        (kit / "caption.txt").write_text("Same story\nline two\n#tag")
        (kit / "01.jpg").write_bytes(b"image")
        if video:
            (kit / "reel.mp4").write_bytes(b"video")
        return kit

    def approve(self, kit):
        return patch.dict(os.environ, {"SOTD_APPROVED": approval.code(kit)})

    def test_paused_never_posts(self):
        kit = self.draft()
        self.pause.touch()
        with self.approve(kit), patch.object(sys, "argv", ["run", "--post", "nba"]), self.assertRaises(SystemExit):
            slots.main()
        slots.subprocess.run.assert_not_called()

    def test_posted_draft_never_reposts(self):
        kit = self.draft()
        (kit / "published.json").touch()
        with self.approve(kit), patch.object(sys, "argv", ["run", "--post", "nba"]), self.assertRaisesRegex(SystemExit, "Already posted"):
            slots.main()
        slots.subprocess.run.assert_not_called()

    def test_no_or_stale_approval_never_posts(self):
        kit = self.draft()
        with self.approve(self.draft("other")), self.assertRaisesRegex(SystemExit, "Not approved"):
            slots.publish("nba")
        with patch.dict(os.environ, {"SOTD_APPROVED": ""}), self.assertRaisesRegex(SystemExit, "Not approved"):
            slots.publish("nba")
        for name in ("caption.txt", "01.jpg", "reel.mp4"):
            with self.approve(kit):
                (kit / name).write_bytes(b"changed\nline two\n" + name.encode())
                for send in (lambda: slots.publish("nba"), publish.main, threads.main):
                    with patch.object(sys, "argv", ["x", str(kit), "https://example.org"]), self.assertRaisesRegex(SystemExit, "Not approved"):
                        send()
        slots.subprocess.run.assert_not_called()

    def test_hourly_run_only_drafts(self):
        def build(cmd, **kw):
            if "--out" in cmd:
                out = Path(cmd[cmd.index("--out") + 1])
                out.mkdir(parents=True)
                (out / "caption.txt").write_text("c")
                (out / "01.jpg").touch()
                Path(slots.STATE).write_text('[{"pid": "new"}]')
            self.assertNotIn("publish.py", " ".join(cmd))
            self.assertNotIn("threads.py", " ".join(cmd))
            return SimpleNamespace(returncode=0)
        slots.subprocess.run.side_effect = build
        with patch.object(sys, "argv", ["run", "--stage", "--slot", "nba", "--now", "2026-12-15T16:00Z"]), self.assertRaises(SystemExit) as stop:
            slots.main()
        self.assertEqual(stop.exception.code, 0)
        kit = self.root / "2026-12-15-nba"
        self.assertEqual(slots.rows(), [])  # the prediction waits in the draft
        with self.approve(kit):
            slots.subprocess.run.side_effect = None
            slots.subprocess.run.return_value.returncode = 0
            self.assertTrue(slots.publish(kit.name))
        self.assertEqual(slots.rows(), [{"pid": "new"}])

    def test_carousel_and_reel_limit(self):
        for key, codes in [("carousel", [75]), ("reel", [0, 75])]:
            slots.subprocess.run.side_effect = [SimpleNamespace(returncode=c) for c in codes]
            with self.approve(self.draft(key)):
                self.assertFalse(slots.publish(key))
            slots.commit.assert_any_call("sports: pause Instagram publishing", str(self.pause))
            self.pause.unlink()

    def test_success(self):
        slots.subprocess.run.return_value.returncode = 0
        with self.approve(self.draft()):
            self.assertTrue(slots.publish("nba"))
        self.assertEqual(slots.subprocess.run.call_count, 2)
        self.assertFalse(self.pause.exists())

    def test_unfinished_container(self):
        with patch.object(publish, "request", return_value={"status_code": "IN_PROGRESS"}), patch("time.sleep"):
            with self.assertRaises(SystemExit):
                publish.wait("mock", 1)

    def test_recent_duplicate(self):
        caption = "Record watch " * 20
        for reel, kind in [(False, "CAROUSEL_ALBUM"), (True, "VIDEO")]:
            data = {"data": [{"media_type": kind, "caption": caption.replace(" ", "  ") + "#extra"}]}
            with patch.object(publish, "request", return_value=data), patch.object(publish, "call") as send:
                with self.assertRaises(SystemExit):
                    publish.check_recent("user", caption, reel)
                send.assert_not_called()

    def test_different_format_or_content(self):
        data = {"data": [{"media_type": "CAROUSEL_ALBUM", "caption": "same"}]}
        with patch.object(publish, "request", return_value=data) as get:
            publish.check_recent("user", "same", True)
            publish.check_recent("user", "other", False)
            self.assertEqual(get.call_args.args[0].get_method(), "GET")

    def test_failed_lookup(self):
        with patch.object(publish, "request", return_value={"error": {}}):
            with self.assertRaises(SystemExit):
                publish.check_recent("user", "caption", False)

    def test_duplicate_stops_before_upload(self):
        (self.root / "caption.txt").write_text("Same story")
        (self.root / "01.jpg").touch()
        data = {"data": [{"media_type": "CAROUSEL_ALBUM", "caption": "Same  story"}]}
        with self.approve(self.root), patch.object(sys, "argv", ["publish", str(self.root), "https://example.org"]), \
                patch.object(publish, "request", return_value=data) as get, patch.object(publish, "call") as send:
            with self.assertRaisesRegex(SystemExit, "Possible duplicate"):
                publish.main()
            get.assert_called_once()
            send.assert_not_called()

    def test_error_reconciles_once(self):
        item = dict(id="new", permalink="link", timestamp="2026-12-16T04:44:56+0000",
                    media_type="CAROUSEL_ALBUM", caption="Five  straight")
        (self.root / "caption.txt").write_text("Five straight")
        (self.root / "01.jpg").touch()
        (self.root / "02.jpg").touch()
        responses = [{"id": "1"}, {"id": "2"}, {"id": "album"}, SystemExit(75)]
        with self.approve(self.root), patch.object(sys, "argv", ["publish", str(self.root), "https://example.org"]), \
                patch.object(publish, "call", side_effect=responses) as send, patch.object(publish, "wait"), \
                patch.object(publish, "request", side_effect=[{"data": []}, {"data": []}, {"data": [item]}]), \
                patch("time.sleep"), patch("time.time", return_value=1797396295):
            publish.main()
        self.assertEqual(send.call_count, 4)
        proof = json.loads((self.root / "published.json").read_text())
        self.assertEqual((proof["media_id"], proof["slides"], proof["permalink"]), ("new", 2, "link"))

    def test_unverified_never_reposts(self):
        item = dict(id="a", media_type="VIDEO", caption="caption", timestamp="2026-12-16T04:44:56Z")
        for rows in ([], [item, dict(item, id="b")], [dict(item, caption="caption changed")],
                     [dict(item, timestamp="2026-12-15T04:44:56Z")], [dict(item, media_type="CAROUSEL_ALBUM")]):
            with patch.object(publish, "call", side_effect=TimeoutError) as send, patch("time.sleep"), \
                    patch("time.time", return_value=1797396295), patch.object(publish, "request", return_value={"data": rows}):
                with self.assertRaises(SystemExit):
                    publish.finish("user", "container", "caption", True)
                send.assert_called_once()

    def test_reel_lost_response(self):
        item = dict(id="a", media_type="VIDEO", caption="caption", timestamp="2026-12-16T04:44:56Z")
        with patch.object(publish, "call", return_value={}) as send, patch("time.sleep"), \
                patch("time.time", return_value=1797396295), patch.object(publish, "request", return_value={"data": [item]}):
            self.assertEqual(publish.finish("user", "container", "caption", True)["media_id"], "a")
            send.assert_called_once()
