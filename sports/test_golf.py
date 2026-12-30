# 골프 순위표 읽기, 연장전 타수 제외, 불일치와 보류 판정을 테스트한다.
import unittest
from unittest.mock import patch

import golf
import verify

TEXT = ("After Final Round\r\nPos. /Player /R1 /R2 /Total\r\n\r\n1\tAustin Smotherman\t-11\t65\t66\t131\t\t\r\n"
        "T2 \tSeamus Power (a) \tE \t72 \t70 \t142 \t\r\n10 Alex Fitzpatrick 2 73 71 144\r\n")


def espn(name, *rounds):
    return {"athlete": {"displayName": name}, "linescores": [{"value": float(v), "displayValue": d, "linescores": [{}] * holes} for v, d, holes in rounds]}


class GolfTests(unittest.TestCase):
    def setUp(self):
        self.rows = golf.table(TEXT)
        self.players = [golf.espn_player(p) for p in (
            espn("Austin Smotherman", (65, "-6", 18), (66, "-5", 18), (9, "-1", 3), (0, "-", 0)),
            espn("Séamus Power", (72, "E", 18), (70, "E", 18)), espn("Alex Fitzpatrick", (73, "+1", 18), (71, "+1", 18)))]

    def test_table(self):
        self.assertEqual([(r["place"], r["name"], r["to_par"], r["rounds"]) for r in self.rows],
                         [("1", "Austin Smotherman", -11, [65, 66]), ("T2", "Seamus Power", 0, [72, 70]), ("10", "Alex Fitzpatrick", 2, [73, 71])])
        self.assertEqual(golf.table("1 Bad Total -11 65 66 999"), [])
        self.assertEqual(golf.table("Rory won at 11 under."), [])

    def test_match_without_playoff_holes(self):
        c = golf.compare(self.players, self.rows)
        self.assertEqual((c["status"], len(c["confirmed"]), c["disputed"], c["unchecked"]), ("verified", 3, [], []))

    def test_differences(self):
        self.players[1]["rounds"][0] = 71
        self.assertEqual(golf.compare(self.players, self.rows)["status"], "mismatch")

    def test_winner(self):
        self.assertEqual(golf.compare(self.players[::-1], self.rows)["status"], "mismatch")
        self.rows[1]["place"] = "1"
        self.assertEqual(golf.compare(self.players, self.rows)["unchecked"], ["play-off winner"])

    def test_pending(self):
        self.assertEqual(golf.compare(self.players, [])["status"], "pending")
        self.assertEqual(golf.compare([], self.rows)["status"], "pending")
        self.players[0]["name"] = "Someone Else"
        self.assertNotEqual(golf.compare(self.players, self.rows)["status"], "verified")

    def test_only_the_final_table_of_this_tournament(self):
        event = {"name": "Masters Tournament", "date": "2026-04-09T04:00Z", "endDate": "2026-04-12T04:00Z"}
        for name, found in [("Masters Tournament Round 1", 0), ("Other Open", 0), ("Masters Tournament Final Round", 3)]:
            with patch.object(verify, "get_json", return_value={"events": [{"strEvent": name, "strResult": TEXT}]}), patch.object(verify.time, "sleep"):
                self.assertEqual(len(golf.second(event)), found, name)


if __name__ == "__main__":
    unittest.main()
