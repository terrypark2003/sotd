# ESPN 경기 기록을 대회별 두 번째 출처와 대조해 검증된 숫자만 표시하는 모듈
"""
python3 sports/verify.py [YYYY-MM-DD ...]   # ESPN days (US Eastern); default = the last three days

Writes sports/build/verified.json: every finished NBA, Premier League, La Liga and Champions League game with
  check.status     verified  the score (and the goalscorers, where the source has them) match the second source
                   mismatch  they differ: do not use this game
                   pending   the second source has nothing yet, or could not be read: do not use it yet
  check.confirmed  fields both sources agree on      check.disputed  fields that differ (never quote these)
  check.unchecked  fields only ESPN has
"""
import csv
import io
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from config import BUILD, ESPN, LEAGUES
from fetch import get_json, normalize, parse_dt

PL = "https://footballapi.pulselive.com/football/fixtures"
UEFA = "https://match.uefa.com/v5/matches?competitionId=1&fromDate={a}&toDate={b}&limit=100&offset=0&order=ASC"
LALIGA = "https://www.football-data.co.uk/mmz4281/{season}/SP1.csv"  # only the match columns are read
SPORTSDB = "https://www.thesportsdb.com/api/v1/json/123/searchevents.php?e={e}&d={d}"  # 123 = its public free key
SOURCE = {"epl": "premierleague.com", "ucl": "uefa.com", "laliga": "football-data.co.uk", "nba": "thesportsdb.com"}

# the second source's team name → ESPN's
ALIAS = {
    "Bournemouth": "AFC Bournemouth",
    "Ath Bilbao": "Athletic Club", "Ath Madrid": "Atlético Madrid", "Betis": "Real Betis", "Celta": "Celta Vigo", "Espanol": "Espanyol",
    "La Coruna": "Deportivo", "Santander": "Racing Santander", "Sociedad": "Real Sociedad", "Vallecano": "Rayo Vallecano",
    "Atleti": "Atlético Madrid", "B. Dortmund": "Borussia Dortmund", "Bayern München": "Bayern Munich", "Feyenoord": "Feyenoord Rotterdam",
    "Inter": "Internazionale", "LASK": "LASK Linz", "Leipzig": "RB Leipzig", "Man City": "Manchester City", "Man Utd": "Manchester United",
    "PSV": "PSV Eindhoven", "Paris": "Paris Saint-Germain", "Porto": "FC Porto", "Roma": "AS Roma", "S. Bratislava": "Slovan Bratislava",
    "Sabah": "Sabah FK", "Shakhtar": "Shakhtar Donetsk", "Slavia Praha": "Slavia Prague", "Stuttgart": "VfB Stuttgart", "Viking": "Viking FK",
    "Los Angeles Clippers": "LA Clippers",
}
LALIGA_STATS = {"shots": ("totalShots", "HS", "AS"), "shots on target": ("shotsOnTarget", "HST", "AST"),
                "corners": ("wonCorners", "HC", "AC"), "fouls": ("foulsCommitted", "HF", "AF")}


def plain(s):
    s = (s or "").translate(str.maketrans("øØłŁıđĐ", "oOlLidD")).replace("ß", "ss").replace("æ", "ae")
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return " ".join(re.findall(r"[a-z0-9]+", s))


def team(name):
    return plain(ALIAS.get(name, name))


def same_goals(ours, theirs):
    """Same scorers in the same minutes. Names count as the same if they share a word, minutes may be one apart."""
    left = list(theirs)
    for name, minute, own in ours:
        words = set(plain(name).split())
        hit = next((x for x in left if words & set(plain(x[0]).split()) and abs(x[1] - minute) <= 1 and x[2] == own), None)
        if not hit:
            return False
        left.remove(hit)
    return not left


def compare(game, other):
    """other = {"score": [home, away], "goals": [(name, minute, own goal)] or None, "stats": {label: (ours, theirs)}}; None = not found"""
    source = SOURCE[game["league"]]
    if other is None:
        return {"status": "pending", "source": source, "confirmed": [], "disputed": [], "unchecked": ["score"]}
    yes, no, only = [], [], []
    score = [int(game["home"]["score"]), int(game["away"]["score"])]
    (yes if score == other["score"] else no).append("score")
    if game["sport"] == "soccer":
        if other.get("goals") is None:
            only.append("scorers")
        else:
            ours = [(g["player"], int(re.match(r"\d+", g["minute"]).group()), g["own_goal"]) for g in game["goals"]]
            (yes if same_goals(ours, other["goals"]) else no).append("scorers")
    else:
        only.append("player stats")
    for label, (a, b) in other.get("stats", {}).items():
        (yes if a == b else no).append(label)
    bad = {"score", "scorers", "box score total"} & set(no)
    return {"status": "mismatch" if bad else "verified", "source": source, "confirmed": yes, "disputed": no, "unchecked": only, "second_score": other["score"]}


def find(games, rows):
    """{ESPN id: row} where row = (home name, away name, UTC date or None, value); teams and day must agree."""
    out = {}
    for g in games:
        day = parse_dt(g["start_utc"]).date()
        for home, away, when, value in rows:
            if (team(home), team(away)) == (plain(g["home"]["name"]), plain(g["away"]["name"])) and abs((when - day).days) <= 1:
                out[g["id"]] = value
    return out


def epl(games):
    rows = [(f["teams"][0]["team"]["name"], f["teams"][1]["team"]["name"], datetime.fromtimestamp(f["kickoff"]["millis"] / 1000, ZoneInfo("UTC")).date(), f)
            for f in get_json(PL + "?comps=1&pageSize=60&sort=desc&statuses=C")["content"]]
    out = {}
    for gid, f in find(games, rows).items():
        d = get_json(f"{PL}/{int(f['id'])}")
        names = {p["id"]: p["name"]["display"] for t in d["teamLists"] for p in t["lineup"] + t["substitutes"]}
        goals = [(names.get(int(e["personId"]), ""), int(re.match(r"\d+", e["clock"]["label"]).group()), e["type"] == "O")
                 for e in d["events"] if e["type"] in ("G", "P", "O")]
        out[gid] = {"score": [int(t["score"]) for t in f["teams"]], "goals": goals}
    return out


def ucl(games):
    days = sorted(parse_dt(g["start_utc"]).date() for g in games)
    rows = [(m["homeTeam"]["internationalName"], m["awayTeam"]["internationalName"], parse_dt(m["kickOffTime"]["dateTime"][:16] + "Z").date(), m)
            for m in get_json(UEFA.format(a=days[0], b=days[-1])) if m["status"] == "FINISHED"]
    return {gid: {"score": [m["score"]["total"]["home"], m["score"]["total"]["away"]],
                  "goals": [(s["player"]["internationalName"], s["time"]["minute"], "OWN" in (s.get("goalType") or ""))
                            for s in (m.get("playerEvents") or {}).get("scorers", [])]}
            for gid, m in find(games, rows).items()}


def laliga(games):
    first = min(parse_dt(g["start_utc"]) for g in games)
    y = first.year - (first.month < 7)
    req = urllib.request.Request(LALIGA.format(season=f"{y % 100:02}{(y + 1) % 100:02}"), headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        table = csv.DictReader(io.StringIO(r.read().decode("utf-8-sig")))
        rows = [(q["HomeTeam"], q["AwayTeam"], datetime.strptime(q["Date"], "%d/%m/%Y").date(), q) for q in table if q.get("FTHG")]
    by_id, out = {g["id"]: g for g in games}, {}
    for gid, q in find(games, rows).items():
        g = by_id[gid]
        stats = {label: ([g["home"]["stats"].get(k), g["away"]["stats"].get(k)], [q[h], q[a]]) for label, (k, h, a) in LALIGA_STATS.items()}
        out[gid] = {"score": [int(q["FTHG"]), int(q["FTAG"])], "goals": None, "stats": stats}
    return out


def box_total(gid):
    """[home, away] points added up player by player from ESPN's box score."""
    d = get_json(f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event={gid}")
    side = {c["team"]["id"]: c["homeAway"] for c in d["header"]["competitions"][0]["competitors"]}
    total = {"home": 0, "away": 0}
    for t in d["boxscore"]["players"]:
        i = t["statistics"][0]["keys"].index("points")
        total[side[t["team"]["id"]]] += sum(int(a["stats"][i]) for a in t["statistics"][0]["athletes"] if a.get("stats"))
    return [total["home"], total["away"]]


def sportsdb(url, waits):
    """The free key allows 30 requests a minute, shared by everyone on this address: go slowly and wait out refusals
    (`waits` = seconds still to be used for that, one list for the whole run). None = still refused."""
    while True:
        time.sleep(2.1)
        try:
            return get_json(url).get("event") or []
        except urllib.error.HTTPError as e:
            if e.code != 429:
                raise
            if not waits:
                return None
            time.sleep(waits.pop())


def nba(games):
    back, rows = {plain(v): k for k, v in ALIAS.items() if v == "LA Clippers"}, []
    waits = [60] * 5
    for g in games:
        home, away = (back.get(plain(t["name"]), t["name"]) for t in (g["home"], g["away"]))
        q = urllib.parse.quote(f"{home} vs {away}".replace(" ", "_"))
        events = sportsdb(SPORTSDB.format(e=q, d=g["start_utc"][:10]), waits)
        if events is None:  # keep what is confirmed so far; the rest stays pending until the next run
            print("  ! thesportsdb.com: request limit reached, remaining NBA games stay pending")
            break
        for e in events:
            if e["strStatus"] in ("FT", "AOT") and e["intHomeScore"] is not None:
                rows.append((e["strHomeTeam"], e["strAwayTeam"], datetime.fromisoformat(e["dateEvent"]).date(), [int(e["intHomeScore"]), int(e["intAwayScore"])]))
    by_id = {g["id"]: g for g in games}
    return {gid: {"score": s, "stats": {"box score total": ([int(by_id[gid]["home"]["score"]), int(by_id[gid]["away"]["score"])], box_total(gid))}}
            for gid, s in find(games, rows).items()}


SECOND = {"nba": nba, "epl": epl, "laliga": laliga, "ucl": ucl}


def verify(games):
    """Adds `check` to every game."""
    for lid, second in SECOND.items():
        mine = [g for g in games if g["league"] == lid]
        if not mine:
            continue
        try:
            found, error = second(mine), None
        except Exception as e:  # one unreadable source must not hide the other leagues; its games stay pending
            found, error = {}, f"{type(e).__name__}: {e}"
        for g in mine:
            g["check"] = compare(g, found.get(g["id"]))
            if error:
                g["check"]["error"] = error
    return games


def collect(days):
    games = {}
    for league in LEAGUES:
        if league["id"] in SECOND:
            for day in days:
                for ev in get_json(ESPN.format(source=league["source"], ymd=day.replace("-", ""))).get("events", []):
                    g = normalize(ev, league)
                    if g["completed"]:
                        games[g["id"]] = g
    return list(games.values())


def main():
    today = datetime.now(ZoneInfo("America/New_York"))
    days = sys.argv[1:] or [f"{today - timedelta(days=d):%Y-%m-%d}" for d in (2, 1, 0)]
    games = verify(collect(days))
    os.makedirs(BUILD, exist_ok=True)
    with open(os.path.join(BUILD, "verified.json"), "w", encoding="utf8") as f:
        json.dump({"days": days, "results": games}, f, ensure_ascii=False, indent=1)
    for g in games:
        c = g["check"]
        print(f"{c['status']:8} {g['league']:6} {g['home']['name']} {g['home']['score']}-{g['away']['score']} {g['away']['name']} | {c['source']}"
              f" | ok: {', '.join(c['confirmed']) or '-'}" + (f" | DIFFERS: {', '.join(c['disputed'])}" if c["disputed"] else "") + (f" | {c['error']}" if c.get("error") else ""))
    count = {s: sum(g["check"]["status"] == s for g in games) for s in ("verified", "mismatch", "pending")}
    print(f"{len(games)} finished games on {', '.join(days)}:", ", ".join(f"{n} {s}" for s, n in count.items()))


if __name__ == "__main__":
    main()
