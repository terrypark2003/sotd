# 진행 중인 경기의 박스스코어를 읽어, 예고한 기록이 깨진 순간을 찾아내는 모듈 ("JUST NOW" 게시물용)
"""
A saved prediction carries the player's total before the game (`have`), the ESPN event id and the start time.
While that game is on, total = have + what the box score shows, so nothing waits for ESPN's career pages.
"""
import json
import os
from datetime import timedelta

from facts import kst
from milestones import LEAGUE, STATE, achieved_fact, safe

WINDOW = timedelta(hours=5)  # how long after the start a game is still watched
SOCCER = {"goals": "totalGoals", "assists": "goalAssists", "apps": "appearances"}
NBA = {"points": "points", "threes": "threePointFieldGoalsMade-threePointFieldGoalsAttempted", "assists": "assists", "rebounds": "rebounds"}


NFL = {"passYards": ("passing", "passingYards"), "passTDs": ("passing", "passingTouchdowns"), "rushYards": ("rushing", "rushingYards"), "rushTDs": ("rushing", "rushingTouchdowns"),
       "recYards": ("receiving", "receivingYards"), "receptions": ("receiving", "receptions"), "recTDs": ("receiving", "receivingTouchdowns")}


MLB = {"homeRuns": ("batting", "homeRuns"), "hits": ("batting", "hits"), "strikeouts": ("pitching", "strikeouts")}


def num(v):
    try:
        return float(v) if str(v).startswith("-") else float(str(v).split("-")[0].split("/")[0])
    except ValueError:
        return 0.0


def box(league, event):
    """{player id: {stat: value in this game}} from ESPN's game summary; {} if it cannot be read."""
    lg = LEAGUE[league]
    d = safe(f"https://site.api.espn.com/apis/site/v2/sports/{lg['source']}/summary?event={event}")
    out = {}
    if not d:
        return out
    if lg["sport"] == "soccer":
        for side in d.get("rosters") or []:
            for p in side.get("roster") or []:
                st = {s["name"]: s.get("value", 0) for s in p.get("stats") or []}
                out[str(p["athlete"]["id"])] = {k: st.get(v, 0) for k, v in SOCCER.items()}
    elif lg["sport"] == "basketball":
        for side in (d.get("boxscore") or {}).get("players") or []:
            for block in side.get("statistics") or []:
                keys = block.get("keys") or []
                for a in block.get("athletes") or []:
                    st = dict(zip(keys, a.get("stats") or []))
                    row = {k: num(st.get(v, 0)) for k, v in NBA.items()}
                    row["games"] = 1.0 if num(st.get("minutes", 0)) > 0 else 0.0
                    out[str(a["athlete"]["id"])] = row
    elif lg["sport"] in ("football", "baseball"):
        fields = NFL if lg["sport"] == "football" else MLB
        for side in (d.get("boxscore") or {}).get("players") or []:
            for block in side.get("statistics") or []:
                keys = block.get("keys") or []
                for a in block.get("athletes") or []:
                    st = dict(zip(keys, a.get("stats") or []))
                    row = out.setdefault(str(a["athlete"]["id"]), {})
                    for stat, (name, key) in fields.items():
                        if name == (block.get("name") or block.get("type")):
                            row[stat] = num(st.get(key, 0))
    return out


def in_window(p, now, until=None):
    if not p.get("event") or p.get("have") is None:
        return False
    start = kst(p["start"])
    return start <= (until or now) and now <= start + WINDOW


def watching(now, until):
    """Is any saved prediction's game on, or starting, between now and `until`?"""
    pending = json.load(open(STATE)) if os.path.exists(STATE) else []
    return any(in_window(p, now, until) for p in pending)


def live_facts(now, save_state=True):
    """Facts for predictions that have just come true. Those leave the state file, so they are posted once."""
    pending = json.load(open(STATE)) if os.path.exists(STATE) else []
    boxes, facts, keep = {}, [], []
    for p in pending:
        if in_window(p, now):
            key = (p["league"], p["event"])
            if key not in boxes:
                boxes[key] = box(*key)
            total = p["have"] + boxes[key].get(p["pid"], {}).get(p["stat"], 0)
            if total >= p["target"]:
                f = achieved_fact(p, {p["stat"]: total})
                f.update(context="We called it today", when="JUST NOW")
                facts.append(f)
                continue
        keep.append(p)
    if save_state and facts:
        json.dump(keep, open(STATE, "w"), ensure_ascii=False, indent=1)
    return facts
