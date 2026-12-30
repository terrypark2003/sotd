# PGA 투어 최종 순위표의 상위권 기록을 ESPN과 TheSportsDB 두 출처로 대조하는 모듈
"""
python3 sports/golf.py YYYY-MM-DD   # any day of a finished PGA Tour tournament; run by hand only

Compares score to par and every round of the players thesportsdb.com lists (about the top 10) and writes sports/build/golf.json:
  status     verified  every listed player matches, the winner included
             mismatch  at least one player differs: do not use the tournament until it is settled
             pending   no final result at the second source yet, or a team event
  confirmed / disputed  players        unchecked  what only one source has
Hole scores, shot distances and lower places have no second source here: check them by eye.
"""
import json
import os
import re
import sys

from config import BUILD, ESPN
from fetch import get_json
from verify import plain, sportsdb

DAY = "https://www.thesportsdb.com/api/v1/json/123/eventsday.php?d={d}&l=4425"  # 4425 = PGA Tour


def to_par(s):
    return 0 if s == "E" else int(s)


def espn_player(c):
    """Full 18-hole rounds only: ESPN also adds play-off holes to the score, the official result does not."""
    rounds = [r for r in c.get("linescores", []) if len(r.get("linescores") or []) == 18]
    return {"name": c["athlete"]["displayName"], "to_par": sum(to_par(r["displayValue"]) for r in rounds), "rounds": [int(r["value"]) for r in rounds]}


def table(text):
    """Lines such as "T3 <tab> Taylor Moore <tab> -14 <tab> 65 68 66 <tab> 199" → [{place, name, to_par, rounds}]"""
    out = []
    for line in (text or "").splitlines():
        m = re.match(r"\s*(T?\d+)\s+(.+?)\s+([+-]?\d{1,2}|E)\s+((?:\d{2,3}\s+)+)(\d{2,3})\s*$", line)
        if m:
            rounds = [int(n) for n in m[4].split()]
            if sum(rounds) == int(m[5]):
                out.append({"place": m[1], "name": re.sub(r"\s*\(a\)", "", m[2]), "to_par": to_par(m[3]), "rounds": rounds})
    return out


def second(event):
    """The final table at thesportsdb.com. Majors are listed by round, so the last day is asked first and tables of single rounds are skipped."""
    waits, name = [60], set(plain(event["name"]).split())
    for day in dict.fromkeys((event["endDate"][:10], event["date"][:10])):
        events = sportsdb(DAY.format(d=day), waits)
        if events is None:
            print("  ! thesportsdb.com: request limit reached, try again in a few minutes")
            break
        for e in events:
            other = set(plain(re.sub(r"Final Round|\d{4}", "", e["strEvent"])).split())
            if not re.search(r"Round \d", e["strEvent"]) and (other <= name or name <= other) and table(e.get("strResult")):
                return table(e["strResult"])
    return []


def compare(players, rows):
    """players = ESPN's field in finishing order"""
    result = {"status": "pending", "confirmed": [], "disputed": [], "unchecked": []}
    if not players or not rows:
        return result
    ours = {plain(p["name"]): p for p in players}
    for r in rows:
        p = ours.get(plain(r["name"]))
        if not p:
            result["unchecked"].append(f"{r['name']} (name not found at ESPN)")
        elif (p["to_par"], p["rounds"]) == (r["to_par"], r["rounds"]):
            result["confirmed"].append(p["name"])
        else:
            result["disputed"].append({"name": p["name"], "espn": [p["to_par"], p["rounds"]], "second": [r["to_par"], r["rounds"]]})
    first, winner = [plain(r["name"]) for r in rows if r["place"] in ("1", "T1")], players[0]["name"]
    if plain(winner) not in first:
        result["disputed"].append({"name": "winner", "espn": winner, "second": first})
    elif len(first) > 1:
        result["unchecked"].append("play-off winner")
    result["status"] = "mismatch" if result["disputed"] else "verified" if winner in result["confirmed"] else "pending"
    return result


def main():
    out = []
    for e in get_json(ESPN.format(source="golf/pga", ymd=sys.argv[1].replace("-", ""))).get("events", []):
        field = sorted(e["competitions"][0].get("competitors") or [], key=lambda c: c["order"])
        if not e["status"]["type"]["completed"]:
            print("not finished:", e["name"])
            continue
        singles = bool(field) and "athlete" in field[0]
        players = [espn_player(c) for c in field] if singles else []
        check = compare(players, second(e) if singles else [])
        out.append({"id": e["id"], "name": e["name"], "start": e["date"][:10], "end": e["endDate"][:10], "players": players[:30], "check": check})
        print(f"{check['status']:8} {e['name']} ({e['endDate'][:10]}) | {len(check['confirmed'])} players match"
              + (f" | DIFFERS: {check['disputed']}" if check["disputed"] else "") + (f" | unchecked: {', '.join(check['unchecked'])}" if check["unchecked"] else "")
              + ("" if singles else " | team event, not compared"))
    os.makedirs(BUILD, exist_ok=True)
    with open(os.path.join(BUILD, "golf.json"), "w", encoding="utf8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
