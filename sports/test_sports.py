# 축구 대회별 전적과 야구·미식축구의 선수 기록 변환을 검증한다.
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

import live
import milestones as m


class SportsRecords(unittest.TestCase):
    def test_negative_yards(self):
        self.assertEqual(live.num("-3"), -3)
        self.assertEqual(live.num("3-7"), 3)
        with patch("milestones.safe", return_value={"categories": [
                dict(name="rushing", labels=["GP", "YDS"], totals=["1", "-3"])]}):
            self.assertEqual(m.career("nfl", "1", None)["rushYards"], -3)

    def test_pitching(self):
        for name in ("pitching", "career-pitching"):
            with patch("milestones.safe", return_value={"categories": [
                    dict(name=name, labels=["W", "K"], totals=["20", "358"])]}):
                self.assertEqual(m.career("mlb", "1", None), {"wins": 20, "strikeouts": 358})

    def test_two_way_player(self):
        blocks = [dict(type=role, keys=["hits", "homeRuns", "strikeouts"],
                       athletes=[dict(athlete={"id": "1"}, stats=stats)])
                  for role, stats in [("batting", ["2", "1", "0"]), ("pitching", ["6", "0", "4"])]]
        with patch("live.safe", return_value={"boxscore": {"players": [{"statistics": blocks}]}}):
            self.assertEqual(live.box("mlb", "game")["1"], {"hits": 2, "homeRuns": 1, "strikeouts": 4})

    def test_competition_form(self):
        events = []
        for day, outcome in enumerate("LLWWWWWW", 1):
            sides = [dict(team={"id": "1"}, winner=outcome == "W"), dict(team={"id": "2"}, winner=outcome == "L")]
            events.append(dict(date=f"2026-12-0{day}T20:00Z", competitions=[
                dict(status={"type": {"completed": day != 7}}, competitors=sides)]))
        game = dict(league="ucl", start_utc=events[-1]["date"])
        team = dict(id="1", short="Real Madrid", form="WWDWL")
        with patch("milestones.safe", return_value={"events": events[::-1]}):
            fact, = m.streak_facts(game, team, {})
            self.assertIn("5 straight wins", fact["headline"])
            self.assertIn("LWWWW", fact["detail"])
        for event in events:
            sides = event["competitions"][0]["competitors"]
            sides[0]["winner"], sides[1]["winner"] = True, False
        with patch("milestones.safe", return_value={"events": events}):
            fact, = m.streak_facts(game, team, {})
            self.assertIn("7 straight wins", fact["headline"])
            self.assertEqual(fact["detail"], "Last five: WWWWW")
        with patch("milestones.safe", return_value=None):
            self.assertEqual(m.streak_facts(game, dict(team, form="WWWWW"), {}), [])

    def test_soccer_missing_middle_season(self):
        season = {"splits": {"categories": [{"stats": [{"name": "totalGoals", "value": 8}]}]}}
        with patch("milestones.safe", side_effect=[season, None, season, None, None, None]):
            self.assertIsNone(m.career("epl", "1", datetime(2026, 12, 1, tzinfo=timezone.utc)))

    def test_epl_partial_totals_cannot_lower_target(self):
        table = dict(league="epl", title="Premier League goals", stat="goals", entries=[
            dict(name="Leader", id="1", total=193), dict(name="Player", id="2", total=170)])
        facts = m.alltime_facts(table, "2", "Player", {"goals": 170}, {"1": {"goals": 171}})
        self.assertEqual(facts, [])
