# 오늘 경기에서 나올 수 있는 기록(역대 순위 진입·통산 라운드 넘버·득점왕 경쟁·연승 등)을 ESPN 데이터로 찾아 영어 문장으로 만드는 모듈
import json
import os
import re
import urllib.request
from datetime import timedelta

from zoneinfo import ZoneInfo

from config import KST, LEAGUES, ROOT
from facts import kst

LEAGUE = {l["id"]: l for l in LEAGUES}
DATA = os.path.join(ROOT, "sports", "data")
STATE = os.path.join(ROOT, "sports", "state", "pending.json")
H = {"User-Agent": "Mozilla/5.0"}
_cache = {}


def gj(url):
    if url not in _cache:
        with urllib.request.urlopen(urllib.request.Request(url, headers=H), timeout=30) as r:
            _cache[url] = json.load(r)
    return _cache[url]


def safe(url):
    try:
        return gj(url)
    except Exception:
        return None


def season_year(sport, now):
    t = now.astimezone(KST)
    if sport == "soccer":
        return t.year if t.month >= 7 else t.year - 1  # 2026 = 2026-27
    if sport == "basketball":
        return t.year + 1 if t.month >= 10 else t.year  # 2027 = 2026-27
    if sport == "football":
        return t.year if t.month >= 6 else t.year - 1  # 2026 = the season that ends in the 2027 Super Bowl
    return t.year


def short(name):
    return name if len(name) <= 16 else name.split(" ")[-1]


def fmt(n):
    return f"{int(n):,}"


# ---------------------------------------------------------------- ESPN readers
def roster(source, team_id):
    """[(id, name, injury_status)] — soccer/NBA rosters are flat, MLB is grouped by position."""
    d = safe(f"https://site.api.espn.com/apis/site/v2/sports/{source}/teams/{team_id}/roster")
    out = []
    if not d:
        return out
    groups = d.get("athletes", [])
    if source.startswith("football"):  # only active skill-position players with a career behind them; a full NFL roster is 90 names
        groups = [{"items": [a for g in groups if g.get("position") == "offense" for a in g.get("items", [])
                             if (a.get("position") or {}).get("abbreviation") in ("QB", "RB", "FB", "WR", "TE") and (a.get("experience") or {}).get("years", 0) >= 2]}]
    items = [a for g in groups for a in g.get("items", [])] if groups and "items" in groups[0] else groups
    for a in items:
        inj = a.get("injuries") or []
        out.append((str(a["id"]), a.get("displayName"), inj[0].get("status") if inj else None))
    return out


def career(league, pid, now):
    """Career totals in this league: soccer sums per-season stats, NBA/MLB read ESPN's career row."""
    lg = LEAGUE[league]
    sport, source = lg["sport"], lg["source"]
    if sport == "soccer":
        code = source.split("/")[1]
        tot, misses, hits = {"goals": 0, "assists": 0, "apps": 0}, 0, 0
        for yr in range(season_year(sport, now), 1999, -1):
            d = safe(f"https://sports.core.api.espn.com/v2/sports/soccer/leagues/{code}/seasons/{yr}/types/1/athletes/{pid}/statistics")
            if not d:
                misses += 1
                if misses >= 3:
                    break
                continue
            if hits and misses:
                return None  # a missing season inside a career can understate the total
            misses, hits = 0, hits + 1
            st = {s["name"]: s.get("value", 0) for c in d["splits"]["categories"] for s in c["stats"]}
            tot["goals"] += st.get("totalGoals", 0)
            tot["assists"] += st.get("goalAssists", 0)
            tot["apps"] += st.get("appearances", 0)
        return tot if hits else None
    d = safe(f"https://site.web.api.espn.com/apis/common/v3/sports/{source}/athletes/{pid}/stats")
    if not d:
        return None
    cats = {c["name"]: c for c in d.get("categories", [])}
    out = {}

    def row(cat, labels_key="labels", vals_key="totals"):
        c = cats.get(cat)
        if not c or not c.get(vals_key):
            return {}
        return dict(zip(c.get(labels_key) or d.get("labels") or [], c[vals_key]))

    def num(v):
        try:
            text = str(v).replace(",", "")
            return float(text if text.startswith("-") else text.split("-")[0])
        except (ValueError, AttributeError):
            return 0.0

    if sport == "basketball":
        t, a = row("totals"), row("averages")
        if not t:
            return None
        out = {"points": num(t.get("PTS")), "threes": num(t.get("3PT")), "assists": num(t.get("AST")),
               "rebounds": num(t.get("REB")), "games": num(a.get("GP"))}
        seasons = cats.get("averages", {}).get("statistics", [])
        if seasons:
            last = dict(zip(cats["averages"].get("labels", []), seasons[-1].get("stats", [])))
            out["avg"] = {"points": num(last.get("PTS")), "threes": num(last.get("3PT")), "assists": num(last.get("AST")), "rebounds": num(last.get("REB"))}
        return out
    if sport == "football":
        pa, ru, re_ = row("passing"), row("rushing"), row("receiving")
        gp = num((pa or ru or re_).get("GP")) or 1
        out = {"passYards": num(pa.get("YDS")), "passTDs": num(pa.get("TD")), "rushYards": num(ru.get("YDS")), "rushTDs": num(ru.get("TD")),
               "recYards": num(re_.get("YDS")), "receptions": num(re_.get("REC")), "recTDs": num(re_.get("TD"))}
        if not any(out.values()):
            return None
        out["avg"] = {k: v / gp for k, v in out.items()}
        return out
    if sport == "baseball":
        b, p = row("career-batting"), row("career-pitching") or row("pitching")
        if b:
            out.update({"homeRuns": num(b.get("HR")), "hits": num(b.get("H")), "games": num(b.get("GP"))})
        if p:
            out.update({"strikeouts": num(p.get("SO") or p.get("K")), "wins": num(p.get("W"))})
        return out or None
    return None


def leaders(league, now):
    """Season goal/HR leaders: [(id, value)] top 10."""
    lg = LEAGUE[league]
    sport = lg["sport"]
    code = lg["source"].split("/")[1]
    ty = 1 if sport == "soccer" else 2
    d = safe(f"https://sports.core.api.espn.com/v2/sports/{sport}/leagues/{code}/seasons/{season_year(sport, now)}/types/{ty}/leaders")
    if not d:
        return []
    want = {"soccer": ("goals", "goalsLeaders"), "baseball": ("homeRuns",), "basketball": (), "football": ()}[sport]
    for c in d.get("categories", []):
        if c.get("name") in want:
            out = []
            for l in c.get("leaders", [])[:10]:
                m = re.search(r"/athletes/(\d+)", l.get("athlete", {}).get("$ref", ""))
                if m:
                    out.append((m.group(1), l.get("value", 0)))
            return out
    return []


def standings(league):
    """{team_id: {stat: displayValue}} with rank order preserved."""
    d = safe(f"https://site.api.espn.com/apis/v2/sports/{LEAGUE[league]['source']}/standings")
    out = {}
    if not d:
        return out
    groups = d.get("children") or [d]
    for g in groups:
        for i, e in enumerate(g.get("standings", {}).get("entries", []), 1):
            st = {s["name"]: s.get("displayValue") for s in e.get("stats", [])}
            st["_rank"] = int(st.get("rank") or i)
            st["_name"] = e["team"].get("shortDisplayName") or e["team"].get("displayName")
            out[str(e["team"]["id"])] = st
    return out


# ---------------------------------------------------------------- fact rules
ROUND = {  # sport → stat: (minimum total before we care, step, big step). Big steps get a higher priority.
    "soccer": {"goals": (50, 50, 100), "assists": (50, 50, 100), "apps": (100, 100, 500)},
    "basketball": {"points": (5000, 1000, 10000), "threes": (500, 100, 1000), "assists": (1000, 500, 5000), "rebounds": (2500, 500, 5000), "games": (500, 100, 1000)},
    "football": {"passYards": (10000, 5000, 10000), "passTDs": (50, 50, 100), "rushYards": (2000, 1000, 5000), "rushTDs": (20, 10, 50),
                 "recYards": (2000, 1000, 5000), "receptions": (200, 100, 500), "recTDs": (20, 10, 50)},
    "baseball": {"homeRuns": (100, 50, 100), "hits": (500, 100, 500), "strikeouts": (1000, 100, 1000), "wins": (100, 50, 100), "games": (500, 100, 1000)},
}
UNIT = {"goals": "goal", "assists": "assist", "apps": "appearance", "points": "point", "threes": "three", "rebounds": "rebound",
        "games": "game", "homeRuns": "home run", "hits": "hit", "strikeouts": "strikeout", "wins": "win",
        "passYards": "passing yard", "passTDs": "passing touchdown", "rushYards": "rushing yard", "rushTDs": "rushing touchdown",
        "recYards": "receiving yard", "receptions": "reception", "recTDs": "receiving touchdown"}




def plausible(stat, c):
    """Largest increment a player can realistically make in one game."""
    avg = c.get("avg") or {}
    fixed = {"goals": 2, "assists": 2, "apps": 1, "games": 1, "homeRuns": 2, "hits": 4, "strikeouts": 12, "wins": 1}
    if stat in fixed and not (stat == "assists" and avg):
        return fixed[stat]
    if stat in ROUND["football"]:  # a big day for this player: about one and a half times his average game
        return int(avg.get(stat, 0) * (1.5 if "Yards" in stat else 2)) + (10 if "Yards" in stat else 1)
    return {"points": int(avg.get("points", 25) + 12), "threes": int(avg.get("threes", 3) + 3),
            "rebounds": int(avg.get("rebounds", 7) + 5), "assists": int(avg.get("assists", 5) + 4)}.get(stat, 1)


def units(stat, n):
    return f"{fmt(n)} {UNIT[stat]}{'' if n == 1 else 's'}"


def away(stat, n):
    """'is 1 goal away' — every 'if it happens tonight' headline ends this way; the detail starts with 'from'."""
    return f"is {units(stat, n)} away"


def ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def when_label(start_utc, sport):
    """Kickoff in the league's home clock: UK time for football, US Eastern for NBA/MLB."""
    t = kst(start_utc)
    if sport == "soccer":
        return f"{t.astimezone(ZoneInfo('Europe/London')):%a %H:%M} UK".upper()
    t = t.astimezone(ZoneInfo("America/New_York"))
    return f"{t:%a} {t.hour % 12 or 12}:{t:%M} {t:%p} ET".upper()


def alltime_facts(table, pid, name, c, live_totals):
    stat = table["stat"]
    cur = c.get(stat)
    if cur is None:
        return []
    others = []
    for e in table["entries"]:
        if e.get("id") == pid:
            if table["league"] == "epl" and cur < e["total"]:
                return []
            continue
        total = (live_totals.get(e.get("id")) or {}).get(stat)
        if table["league"] == "nba" and e.get("active") and total is None:
            return []  # stale totals can change both the target and rank
        if table["league"] == "epl" and total is not None and total < e["total"]:
            total = None
        others.append((e["name"], e["total"] if total is None else total))
    rank = lambda total: 1 + sum(1 for _, t in others if t > total)
    cur_rank, size = rank(cur), len(table["entries"])
    for need in range(1, plausible(stat, c) + 1):
        new_rank = rank(cur + need)
        if new_rank < cur_rank and new_rank <= size:
            passed = sorted([(n, t) for n, t in others if cur <= t < cur + need], key=lambda x: -x[1])
            level = [(n, t) for n, t in others if t == cur + need]
            where = f"{ordinal(new_rank)} on the {table['title']} list"
            if level:
                detail = f"from tying {level[0][0]} ({fmt(level[0][1])}) for {where}"
            elif passed:
                detail = f"from passing {passed[0][0]} ({fmt(passed[0][1])}) for {where}"
            else:
                detail = f"from moving up to {where}"
            if cur_rank > size:
                detail += f" and cracking the top {size}"
            pr = 10 if new_rank <= 10 else 9 if new_rank <= 20 else 8
            return [{"kind": "alltime", "priority": pr, "headline": f"{short(name)} {away(stat, need)}", "detail": detail,
                     "context": f"{units(stat, cur)} now · {ordinal(cur_rank)}" if cur_rank <= size else f"{units(stat, cur)} now",
                     "stat": stat, "target": cur + need, "done": f"{ordinal(new_rank)} on the {table['title']} list"}]
    return []


def round_facts(league, pid, name, c):
    out = []
    for stat, (floor, step, big) in ROUND[LEAGUE[league]["sport"]].items():
        cur = c.get(stat)
        if not cur or cur + plausible(stat, c) < floor:
            continue
        target = (int(cur) // step + 1) * step
        need = target - int(cur)
        if need <= plausible(stat, c):
            pr = 8 if target % big == 0 else 6
            out.append({"kind": "round", "priority": pr, "headline": f"{short(name)} {away(stat, need)}",
                        "detail": f"from {fmt(target)} career {LEAGUE[league]['name']} {UNIT[stat]}s",
                        "context": f"{units(stat, cur)} now", "stat": stat, "target": target,
                        "done": f"{fmt(target)} career {LEAGUE[league]['name']} {UNIT[stat]}s"})
    return out


def race_facts(league, lead, pid, name):
    if not lead or pid not in dict(lead):
        return []
    (lid, lval) = lead[0]
    mine = dict(lead)[pid]
    stat = "goals" if LEAGUE[league]["sport"] == "soccer" else "homeRuns"
    race = "Golden Boot race" if stat == "goals" else "Home run race"
    if lid == pid:
        if len(lead) > 1 and lval - lead[1][1] <= 1:
            return [{"kind": "race", "priority": 6, "headline": f"{short(name)} is defending the lead", "detail": (f"{units(stat, lval - lead[1][1])} clear of 2nd" if lval > lead[1][1] else "Level with 2nd") + f" · {units(stat, lval)} this season", "context": race}]
        return []
    gap = lval - mine
    if gap + 1 <= 2:
        return [{"kind": "race", "priority": 7, "headline": f"{short(name)} {away(stat, int(gap) + 1)}", "detail": f"from leading the {LEAGUE[league]['name']} {race} outright (leader has {fmt(lval)})", "context": f"{units(stat, mine)} this season"}]
    if gap <= 2:
        return [{"kind": "race", "priority": 6, "headline": f"{short(name)} {away(stat, int(gap))}", "detail": f"from a share of the lead in the {LEAGUE[league]['name']} {race} (leader has {fmt(lval)})", "context": f"{units(stat, mine)} this season"}]
    return []


def competition_form(g, team_id):
    source = LEAGUE[g["league"]]["source"]
    season = season_year("soccer", kst(g["start_utc"]))
    data = safe(f"https://site.api.espn.com/apis/site/v2/sports/{source}/teams/{team_id}/schedule?season={season}")
    prior = [e for e in (data or {}).get("events", []) if e["date"] < g["start_utc"]
             and e["competitions"][0]["status"]["type"]["completed"]]
    form = ""
    for event in sorted(prior, key=lambda e: e["date"]):
        sides = event["competitions"][0]["competitors"]
        own = next((c for c in sides if str(c["team"]["id"]) == str(team_id)), None)
        if not own or len(sides) != 2:
            return ""
        if any(c.get("winner") for c in sides):
            form += "W" if own.get("winner") else "L"
        else:
            scores = [(c.get("score") or {}).get("value") for c in sides]
            if None in scores or scores[0] != scores[1]:
                return ""
            form += "D"
    return form


def streak_facts(g, team, table):
    out, name = [], team["short"]
    soccer = LEAGUE[g["league"]]["sport"] == "soccer"
    form = competition_form(g, team["id"]) if soccer else team.get("form") or ""
    m = re.match(r"(.)\1*", form[::-1])  # run at the most recent end
    n = len(m.group(0)) if m else 0
    form = form[-5:]
    if n >= 3 and len(form) == 5:
        ch = form[-1]
        if ch == "W":
            out.append({"kind": "streak", "priority": {3: 4, 4: 5}.get(n, 7), "headline": f"{name} going for {n + 1} straight wins", "detail": f"Last five: {form}", "context": "Win streak"})
        elif ch == "D":
            out.append({"kind": "streak", "priority": 6, "headline": f"{name}: {n} straight draws", "detail": f"A {ordinal(n + 1)} in a row tonight? Last five: {form}", "context": "Draw streak"})
        elif ch == "L" and n >= 4:
            out.append({"kind": "streak", "priority": 5, "headline": f"{name}: {n} straight losses", "detail": f"Does it end tonight? Last five: {form}", "context": "Losing streak"})
    st = table.get(str(team.get("id")))
    if not soccer and st and st.get("streak"):
        m2 = re.match(r"([WL])(\d+)", st["streak"])
        if m2 and int(m2.group(2)) >= 4:
            k, n2 = m2.group(1), int(m2.group(2))
            out.append({"kind": "streak", "priority": 8 if n2 >= 7 else 6,
                        "headline": f"{name} going for {n2 + 1} straight wins" if k == "W" else f"{name}: {n2} straight losses",
                        "detail": f"{st.get('wins')}-{st.get('losses')} this season" + (f" · {st.get('Last Ten Games')} in the last 10" if st.get("Last Ten Games") else ""), "context": "Win streak" if k == "W" else "Losing streak"})
    return out


def table_facts(g, team, table):
    """Soccer: can a win take them top?"""
    st = table.get(str(team.get("id")))
    if not st or not table:
        return []
    leader = min(table.values(), key=lambda s: s["_rank"])
    try:
        pts, lpts = int(st.get("points")), int(leader.get("points"))
    except (TypeError, ValueError):
        return []
    r = st["_rank"]
    if 2 <= r <= 4 and leader is not st:
        if pts + 3 > lpts:
            return [{"kind": "table", "priority": 7, "headline": f"{team['short']} go top with a win", "detail": f"{pts + 3} pts vs {leader['_name']} on {lpts}", "context": f"Currently {ordinal(r)}"}]
        if pts + 3 == lpts:
            return [{"kind": "table", "priority": 6, "headline": f"{team['short']} can draw level at the top", "detail": f"A win makes it {pts + 3} pts, same as leaders {leader['_name']}", "context": f"Currently {ordinal(r)}"}]
    return []


def nba_game_facts(g, watched):
    s = safe(f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event={g['id']}")
    out = []
    if not s:
        return out
    for ss in s.get("seasonseries", []):
        if ss.get("summary") and "0-0" not in ss["summary"]:
            out.append({"kind": "series", "priority": 3, "headline": f"{g['home']['short']} vs {g['away']['short']}", "detail": f"Season series: {ss['summary']}", "context": "Head to head"})
    for inj in s.get("injuries", []):
        for i in inj.get("injuries", []):
            a = i.get("athlete", {})
            if i.get("status") == "Out" and str(a.get("id")) in watched:
                out.append({"kind": "injury", "priority": 5, "headline": f"{short(a.get('displayName', ''))} is out", "detail": f"{inj['team']['displayName']} · {i.get('details', {}).get('type') or i.get('type', {}).get('description') or 'Out'}", "context": "Injury", "team_logo": inj["team"].get("logo"),  # his own club, not whichever side the game row carries
                            "player": {"id": str(a.get("id")), "name": a.get("displayName"), "headshot": headshot("basketball", a.get("id"))}})
    p = s.get("predictor") or {}
    try:
        hp = float(p.get("homeTeam", {}).get("gameProjection"))
        if hp >= 72 or hp <= 28:
            fav = g["home"] if hp >= 50 else g["away"]
            out.append({"kind": "predictor", "priority": 4, "headline": f"{fav['short']}: {max(hp, 100 - hp):.0f}% to win, per ESPN", "detail": f"vs {(g['away'] if fav is g['home'] else g['home'])['short']}", "context": "ESPN BPI"})
    except (TypeError, ValueError):
        pass
    return out


# ---------------------------------------------------------------- driver
def headshot(sport, pid):
    folder = {"soccer": "soccer/players", "basketball": "nba/players", "baseball": "mlb/players", "football": "nfl/players"}[sport]
    return f"https://a.espncdn.com/i/headshots/{folder}/full/{pid}.png"


def achieved_fact(p, c):
    return {"kind": "achieved", "priority": 9, "league": p["league"], "headline": f"{short(p['name'])} did it",
            "detail": f"{p['done']} · now on {units(p['stat'], c[p['stat']])}", "context": "We called it", "when": "DONE",
            "player": {"id": p["pid"], "name": p["name"], "headshot": headshot(LEAGUE[p["league"]]["sport"], p["pid"])}, "team_logo": p.get("team_logo"), "game": p.get("game")}


def settle_pending(now, save_state=True):
    """The "called it" post: facts for every saved prediction that has come true. Those leave the state file, and so do ones older than two days."""
    pending = json.load(open(STATE)) if os.path.exists(STATE) else []
    cutoff = (now.astimezone(KST) - timedelta(days=2)).strftime("%Y-%m-%d")
    facts, keep = [], []
    for p in pending:
        c = career(p["league"], p["pid"], now)
        if c and c.get(p["stat"], 0) >= p["target"]:
            facts.append(achieved_fact(p, c))
        elif p.get("date", "") >= cutoff:
            keep.append(p)
    if save_state and len(keep) != len(pending):
        json.dump(keep, open(STATE, "w"), ensure_ascii=False, indent=1)
    return facts


def build_milestones(previews, now, save_state=True, check_pending=True, leagues=None):
    """→ list of fact dicts for today's games, plus updates sports/state/pending.json."""
    watch = json.load(open(os.path.join(DATA, "watchlist.json")))
    all_tables = json.load(open(os.path.join(DATA, "alltime.json")))["tables"]
    tables = [t for t in all_tables if t.get("verified")]  # memory-typed tables are skipped
    skipped = [t["key"] for t in all_tables if not t.get("verified")]
    if skipped:
        print(f"  ! skipping unverified all-time tables: {skipped}")
    pending_all = json.load(open(STATE)) if os.path.exists(STATE) else []
    mine = lambda p: not leagues or p["league"] in leagues  # a per-league post only settles and replaces its own league's predictions
    pending_prev = [p for p in pending_all if mine(p)] if check_pending else []  # the weekend post never reports "achieved"
    pending_other = [p for p in pending_all if p not in pending_prev]  # kept as they are (the "called it" post settles them)
    facts, pending_new, careers = [], [], {}

    def get_career(league, pid):
        if (league, pid) not in careers:
            careers[(league, pid)] = career(league, pid, now)
        return careers[(league, pid)]

    # achieved yesterday?
    for p in pending_prev:
        c = get_career(p["league"], p["pid"])
        if c and c.get(p["stat"], 0) >= p["target"]:
            facts.append(achieved_fact(p, c))

    by_league = {}
    for g in previews:
        by_league.setdefault(g["league"], []).append(g)
    for league, games in by_league.items():
        lg = LEAGUE[league]
        sport = lg["sport"]
        lead = leaders(league, now)
        table = standings(league)
        watched = {w["id"] for w in watch.get(sport, [])} | {pid for pid, _ in lead}
        live_totals = {}
        for t in tables:
            if t["league"] == league:
                for e in t["entries"]:
                    if e.get("id") and e["id"] not in live_totals:
                        live_totals[e["id"]] = get_career(league, e["id"])
        for g in games:
            when = when_label(g["start_utc"], LEAGUE[league]["sport"])
            for team, opp in ((g["home"], g["away"]), (g["away"], g["home"])):
                base = {"league": league, "when": when, "team_logo": team.get("logo"), "opp_logo": opp.get("logo"), "game": f"{g['home']['short']} vs {g['away']['short']}"}
                for f in streak_facts(g, team, table) + (table_facts(g, team, table) if sport == "soccer" else []):
                    facts.append({**base, **f})
                for pid, name, inj in roster(lg["source"], team["id"]):
                    if sport not in ("basketball", "football") and pid not in watched:
                        continue
                    if inj == "Out":
                        continue
                    c = get_career(league, pid)
                    if not c:
                        continue
                    pf = round_facts(league, pid, name, c) + race_facts(league, lead, pid, name)
                    for t in tables:
                        if t["league"] == league:
                            pf += alltime_facts(t, pid, name, c, live_totals)
                    for f in pf:
                        f.update(base)
                        f["player"] = {"id": pid, "name": name, "headshot": headshot(sport, pid)}
                        facts.append(f)
                        if f.get("target"):
                            pending_new.append({"pid": pid, "name": name, "league": league, "stat": f["stat"], "target": f["target"], "done": f["done"], "team_logo": team.get("logo"), "date": now.astimezone(KST).strftime("%Y-%m-%d"),
                                                "have": c.get(f["stat"]), "event": g["id"], "start": g["start_utc"], "game": base["game"]})  # these three let live.py settle it during the game
            if sport == "basketball":
                for f in nba_game_facts(g, watched):
                    facts.append({**base, **f})
    # keep yesterday's unresolved predictions one more day (games that were postponed), drop older
    cutoff = (now.astimezone(KST) - timedelta(days=1)).strftime("%Y-%m-%d")
    keep = [p for p in pending_prev if p.get("date", "") >= cutoff and not any(f.get("kind") == "achieved" and f["player"]["id"] == p["pid"] and f["detail"] for f in facts)]
    seen = {(p["pid"], p["stat"], p["target"]) for p in pending_new}
    if save_state:
        os.makedirs(os.path.dirname(STATE), exist_ok=True)
        json.dump(pending_new + [p for p in keep if (p["pid"], p["stat"], p["target"]) not in seen] + pending_other, open(STATE, "w"), ensure_ascii=False, indent=1)
    return facts


if __name__ == "__main__":
    import sys
    from datetime import datetime, timezone
    from fetch import fetch_games
    now = datetime.fromisoformat(sys.argv[1].replace("Z", "+00:00")) if len(sys.argv) > 1 else datetime.now(timezone.utc)
    data = fetch_games(now)
    fs = build_milestones(data["previews"], now, save_state="--save" in sys.argv)  # CLI is a dry run unless --save
    for f in sorted(fs, key=lambda f: -f["priority"]):
        print(f"[{f['priority']:2d} {f['kind']:9s} {f['league']:6s}] {f['headline']}  —  {f['detail']}  ({f.get('context')})  {f.get('game','')} {f.get('when','')}")
