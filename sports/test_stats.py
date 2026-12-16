# NBA 순위 계산과 카드의 기록 비교 문구를 검증한다.
import json
import unittest
from pathlib import Path

from cards import fact_picture
from milestones import alltime_facts


class RecordTests(unittest.TestCase):
    def test_active_ids(self):
        tables = json.loads(Path(__file__).with_name("data").joinpath("alltime.json").read_text(encoding="utf8"))["tables"]
        for table in tables:
            if table["league"] == "nba":
                for entry in table["entries"]:
                    if entry.get("active"):
                        self.assertTrue(entry.get("id"), entry["name"])

    def test_use_rebounds_not_points_or_old_total(self):
        table = dict(league="nba", title="NBA rebounds", stat="rebounds", entries=[
            dict(name="Rudy Gobert", id="3032976", total=10787, active=True)])
        def facts(live):
            return alltime_facts(table, "6478", "Nikola Vucevic", {"rebounds": 10782}, live)
        self.assertEqual(facts({}), [])
        self.assertEqual(facts({"3032976": {"points": 11507, "rebounds": 10828}}), [])
        fact, = facts({"3032976": {"points": 11507, "rebounds": 10788}})
        self.assertEqual(fact["target"], 10788)
        self.assertIn("6 rebounds", fact["headline"])

    def test_tied_players_share_rank(self):
        table = dict(league="nba", title="NBA points", stat="points", entries=[
            dict(name="Other", total=100), dict(name="Leader", total=105)])
        facts = alltime_facts(table, "1", "Player", {"points": 100}, {})
        self.assertEqual(facts[0]["target"], 105)

    def test_comparison_shows_current_and_target(self):
        table = dict(league="nba", title="NBA points", stat="points", entries=[
            dict(name="Leader", total=26946), dict(name="Player", id="1", total=26940)])
        fact, = alltime_facts(table, "1", "Player", {"points": 26940}, {})
        self.assertEqual(fact_picture(fact), ("ladder", [
            ("1st", "Leader", "26,946", False), ("2nd", "Player", "26,940", True)]))
