# ESPN 공개 스코어보드를 읽어 오늘(KST) 결과·프리뷰 경기를 games.json 으로 정리하는 모듈
import json
import urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from config import ESPN, KST, LEAGUES, PREVIEW_UNTIL_NEXT_DAY_H, RESULT_WINDOW_H


def get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def parse_dt(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc)


def competitor(c, sport):
    """Flatten one ESPN competitor into the fields the cards and facts use."""
    stats = {s["name"]: s.get("displayValue") for s in c.get("statistics", [])}
    leaders = []
    for group in c.get("leaders", []):
        if group.get("leaders"):
            top = group["leaders"][0]
            leaders.append({"stat": group["name"], "name": top["athlete"]["displayName"], "value": top["displayValue"]})
    records = [r.get("summary") for r in c.get("records", []) if r.get("summary")]
    return {
        "name": c["team"].get("displayName"),
        "short": c["team"].get("shortDisplayName") or c["team"].get("abbreviation"),
        "abbr": c["team"].get("abbreviation"),
        "logo": c["team"].get("logo"),
        "home": c.get("homeAway") == "home",
        "winner": c.get("winner", False),
        "score": c.get("score"),
        "record": records[0] if records else None,  # overall W-L(-D)
        "records": records,  # NBA: [overall, home, away]
        "form": c.get("form"),  # soccer: e.g. "WWDLL"
        "periods": [p.get("value") for p in c.get("linescores", [])],
        "stats": stats,
        "leaders": leaders,
        "probable": next((p.get("athlete", {}).get("displayName") for p in c.get("probables", [])), None),  # MLB starter
    }


def scoring_plays(comp):
    """Soccer goals (scorer + minute) from the `details` list."""
    out = []
    for d in comp.get("details", []):
        if not d.get("scoringPlay"):
            continue
        who = [a.get("displayName") for a in d.get("athletesInvolved", [])]
        short = [a.get("shortName") or a.get("displayName") for a in d.get("athletesInvolved", [])]
        out.append({
            "minute": d.get("clock", {}).get("displayValue"),
            "player": who[0] if who else None,
            "short": short[0] if short else None,
            "team_id": d.get("team", {}).get("id"),
            "type": d.get("type", {}).get("text"),
            "own_goal": d.get("ownGoal", False),
            "penalty": d.get("penaltyKick", False),
        })
    return out


def normalize(event, league):
    comp = event["competitions"][0]
    status = comp["status"]["type"]
    teams = [competitor(c, league["sport"]) for c in comp["competitors"]]
    for t, c in zip(teams, comp["competitors"]):
        t["id"] = c["team"].get("id")
    home = next(t for t in teams if t["home"])
    away = next(t for t in teams if not t["home"])
    odds = comp.get("odds") or []
    odds = odds[0] if odds and odds[0] else {}
    headline = (comp.get("headlines") or [{}])[0]
    return {
        "id": event["id"],
        "league": league["id"],
        "sport": league["sport"],
        "start_utc": event["date"],
        "state": status.get("state"),  # pre | in | post
        "status": status.get("detail"),
        "completed": status.get("completed", False),
        "home": home,
        "away": away,
        "goals": scoring_plays(comp) if league["sport"] == "soccer" else [],
        "venue": (comp.get("venue") or {}).get("fullName"),
        "attendance": comp.get("attendance"),
        "odds": {"line": odds.get("details"), "over_under": odds.get("overUnder")} if odds else None,
        "broadcast": sorted({n for b in comp.get("broadcasts", []) for n in b.get("names", [])}),
        "headline": headline.get("description") or headline.get("shortLinkText"),
        "note": (comp.get("notes") or [{}])[0].get("headline") if comp.get("notes") else None,
    }


def fetch_games(now, leagues=None, hours=None):
    """Return {"results": [...], "previews": [...]} for the KST day around `now` (aware UTC datetime).

    `leagues` limits it to those league ids; `hours` makes previews = games starting in the next N hours.
    """
    result_from = now - timedelta(hours=RESULT_WINDOW_H)
    tomorrow_kst = (now.astimezone(KST) + timedelta(days=1)).replace(hour=PREVIEW_UNTIL_NEXT_DAY_H, minute=0, second=0, microsecond=0)
    preview_until = now + timedelta(hours=hours) if hours else tomorrow_kst.astimezone(timezone.utc)
    # ESPN `dates` is a calendar day in US time; three days cover both windows safely.
    days = [(now + timedelta(days=d)).strftime("%Y%m%d") for d in (-1, 0, 1)]

    results, previews, seen = [], [], set()
    for league in LEAGUES:
        if not league["source"] or (leagues and league["id"] not in leagues):
            continue
        for ymd in days:
            try:
                data = get_json(ESPN.format(source=league["source"], ymd=ymd))
            except Exception as e:  # one bad day/league must not kill the post
                print(f"  ! {league['id']} {ymd}: {e}")
                continue
            for ev in data.get("events", []):
                if ev["id"] in seen:
                    continue
                seen.add(ev["id"])
                g = normalize(ev, league)
                start = parse_dt(g["start_utc"])
                if g["completed"] and result_from <= start <= now:
                    results.append(g)
                elif g["state"] == "pre" and now <= start <= preview_until:
                    previews.append(g)
    order = {l["id"]: i for i, l in enumerate(LEAGUES)}
    results.sort(key=lambda g: (order[g["league"]], g["start_utc"]))
    previews.sort(key=lambda g: (order[g["league"]], g["start_utc"]))
    return {"generated_at": now.isoformat(), "results": results, "previews": previews}



def fetch_weekend(now):
    """Football games on the coming Saturday and Sunday (UK days), for the Friday "this weekend" post.

    A team that plays again before its weekend game (a Friday-night fixture) is dropped, because
    its numbers would change in between. `early` lists leagues with any game before Saturday:
    their scoring race and table facts can move before the weekend, so the caller drops those.
    """
    uk = ZoneInfo("Europe/London")
    t = now.astimezone(uk)
    sat = (t + timedelta(days=(5 - t.weekday()) % 7)).replace(hour=0, minute=0, second=0, microsecond=0)
    start, end = sat.astimezone(timezone.utc), (sat + timedelta(days=2)).astimezone(timezone.utc)
    days = [(now + timedelta(days=d)).strftime("%Y%m%d") for d in range(0, 4)]
    games, seen = [], set()
    for league in LEAGUES:
        if league["sport"] != "soccer" or not league["source"]:
            continue
        for ymd in days:
            try:
                data = get_json(ESPN.format(source=league["source"], ymd=ymd))
            except Exception as e:
                print(f"  ! {league['id']} {ymd}: {e}")
                continue
            for ev in data.get("events", []):
                if ev["id"] not in seen:
                    seen.add(ev["id"])
                    g = normalize(ev, league)
                    if now <= parse_dt(g["start_utc"]) < end:
                        games.append(g)
    early = [g for g in games if parse_dt(g["start_utc"]) < start]
    busy = {t["id"] for g in early for t in (g["home"], g["away"])}
    keep = [g for g in games if parse_dt(g["start_utc"]) >= start and g["state"] == "pre"
            and g["home"]["id"] not in busy and g["away"]["id"] not in busy]
    order = {l["id"]: i for i, l in enumerate(LEAGUES)}
    keep.sort(key=lambda g: (order[g["league"]], g["start_utc"]))
    return {"generated_at": now.isoformat(), "results": [], "previews": keep,
            "early": sorted({g["league"] for g in early}), "weekend": [sat.strftime("%Y-%m-%d"), (sat + timedelta(days=1)).strftime("%Y-%m-%d")]}

if __name__ == "__main__":
    import sys
    now = datetime.fromisoformat(sys.argv[1].replace("Z", "+00:00")) if len(sys.argv) > 1 else datetime.now(timezone.utc)
    out = fetch_games(now)
    print(json.dumps({k: (len(v) if isinstance(v, list) else v) for k, v in out.items()}, indent=1))
    for g in out["results"]:
        print(" R", g["league"], g["home"]["name"], g["home"]["score"], "-", g["away"]["score"], g["away"]["name"], "|", g["status"])
    for g in out["previews"]:
        print(" P", g["league"], g["home"]["name"], "vs", g["away"]["name"], "|", g["status"])
