# 결과 카드의 점수 검증과 시리즈 선택, 기존 초안 보호를 테스트한다.
import tempfile
import unittest
from pathlib import Path

from PIL import Image

import cards
import postgame


class PostgameTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name) / "kit"
        self.game = dict(league="nba", sport="basketball", completed=True, state="post",
                         start_utc="2026-12-16T01:00Z",
                         away=dict(short="Spurs", score="117", leaders=[dict(stat="points", value="39", name="Victor Wembanyama")]),
                         home=dict(short="Cavaliers", score="113", leaders=[dict(stat="points", value="24", name="James Harden")]))

    def test_score_and_star(self):
        postgame.build(self.game, self.out)
        for name in ["01-score.jpg", "02-star.jpg"]:
            with Image.open(self.out / name) as image:
                self.assertEqual(image.size, (1080, 1350))
        caption = (self.out / "caption.txt").read_text(encoding="utf8")
        self.assertIn("33.3%", caption)
        self.assertIn("15 Dec 2026", caption)
        with self.assertRaises(FileExistsError):
            postgame.build(self.game, self.out)

    def test_unsafe_data(self):
        self.game["completed"] = False
        with self.assertRaises(ValueError):
            postgame.build(self.game, self.out)
        self.game["completed"] = True
        self.game["away"]["leaders"][0]["value"] = "118"
        with self.assertRaises(ValueError):
            postgame.build(self.game, self.out)
        self.assertFalse(self.out.exists())

    def test_story_checks_total(self):
        g = dict(self.game, league="epl", sport="soccer", goals=[])
        g["away"].update(score="1", id="a", abbr="AAA")
        g["home"].update(score="0", id="b", abbr="BBB")
        with self.assertRaises(ValueError):
            postgame.build(g, self.out)
        g["goals"].append(dict(team_id="a", minute="45'+3'", short="A. Test", own_goal=False, penalty=True))
        postgame.build(g, self.out)
        self.assertTrue((self.out / "02-story.jpg").exists())
        self.assertIn("45+3'", (self.out / "caption.txt").read_text(encoding="utf8"))

    def test_series(self):
        self.assertEqual(cards.series({"kind": "streak"}), "Streak")
        self.assertEqual(cards.series({"kind": "alltime"}), "Stat")
