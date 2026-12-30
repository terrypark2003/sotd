# 두 출처의 점수, 득점자, 통계 대조와 보류 처리를 테스트한다.
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

import verify

GAME = {"id": "1", "league": "epl", "sport": "soccer", "start_utc": "2026-12-08T20:00Z",
        "home": {"name": "AFC Bournemouth", "score": "1", "stats": {}}, "away": {"name": "Atlético Madrid", "score": "1", "stats": {}},
        "goals": [{"player": "Luka Jovic", "minute": "45'+2'", "own_goal": False}, {"player": "Zini", "minute": "66'", "own_goal": True}]}
OTHER = {"score": [1, 1], "goals": [("Luka Jović", 45, False), ("Zini", 67, True)]}


class VerifyTests(unittest.TestCase):
    def setUp(self):
        self.game = copy.deepcopy(GAME)

    def check(self, **change):
        return verify.compare(self.game, dict(OTHER, **change))

    def test_match(self):
        c = self.check()
        self.assertEqual((c["status"], c["confirmed"]), ("verified", ["score", "scorers"]))

    def test_differences_reject(self):
        for change in ({"score": [2, 1]}, {"score": [1, 0]}, {"goals": OTHER["goals"][:1]}, {"goals": OTHER["goals"] + [("X", 80, False)]},
                       {"goals": [("Someone Else", 45, False), ("Zini", 67, True)]}, {"goals": [("Luka Jović", 49, False), ("Zini", 67, True)]},
                       {"goals": [("Luka Jović", 45, False), ("Zini", 67, False)]}, {"stats": {"box score total": ([1, 1], [1, 0])}}):
            self.assertEqual(self.check(**change)["status"], "mismatch", change)

    def test_side_stat_only_bars_itself(self):
        c = self.check(goals=None, stats={"fouls": (["9", "8"], ["9", "10"]), "shots": (["3", "4"], ["3", "4"])})
        self.assertEqual((c["status"], c["confirmed"], c["disputed"], c["unchecked"]), ("verified", ["score", "shots"], ["fouls"], ["scorers"]))

    def test_names_and_day(self):
        rows = [("Bournemouth", "Ath Madrid", date(2026, 12, 8), "hit")]
        self.assertEqual(verify.find([self.game], rows), {"1": "hit"})
        self.assertEqual(verify.find([self.game], [("Ath Madrid", "Bournemouth", date(2026, 12, 8), "reversed")]), {})
        self.assertEqual(verify.find([self.game], [("Bournemouth", "Ath Madrid", date(2026, 11, 8), "old")]), {})

    def test_missing_or_broken_source_is_pending(self):
        for second in ({"return_value": {}}, {"side_effect": OSError("down")}):
            with patch.dict(verify.SECOND, {"epl": unittest.mock.Mock(**second)}):
                verify.verify([self.game])
            self.assertEqual(self.game["check"]["status"], "pending")

    def test_request_limit_keeps_confirmed_games(self):
        def nba(i, home):
            return {"id": i, "league": "nba", "sport": "basketball", "start_utc": "2026-12-23T00:00Z",
                    "home": {"name": home, "score": "109"}, "away": {"name": "Toronto Raptors", "score": "102"}}
        games = [nba("1", "Washington Wizards"), nba("2", "Miami Heat")]
        hit = {"event": [{"strStatus": "FT", "intHomeScore": "109", "intAwayScore": "102", "dateEvent": "2026-12-23",
                          "strHomeTeam": "Washington Wizards", "strAwayTeam": "Toronto Raptors"}]}
        limit = HTTPError("mock", 429, "", {}, None)
        with patch.object(verify, "get_json", side_effect=[limit, hit] + [limit] * 5) as get, patch.object(verify.time, "sleep"), \
                patch.object(verify, "box_total", return_value=[109, 102]):
            verify.verify(games)
        self.assertEqual([g["check"]["status"] for g in games], ["verified", "pending"])
        self.assertEqual(get.call_count, 7)

    def test_cards_refuse_unverified(self):
        with tempfile.TemporaryDirectory() as tmp:
            for check in ({}, {"check": {"status": "pending"}}, {"check": {"status": "mismatch"}}):
                Path(tmp, "g.json").write_text(json.dumps({"results": [dict(GAME, **check)]}))
                run = subprocess.run([sys.executable, str(Path(__file__).with_name("postgame.py")), f"{tmp}/g.json", "1", f"{tmp}/out"], capture_output=True, text=True)
                self.assertIn("Not verified", run.stderr)
                self.assertFalse(Path(tmp, "out").exists())


if __name__ == "__main__":
    unittest.main()
