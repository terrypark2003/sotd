# 정규화된 경기 데이터에서 한국어 '흥미로운 사실' 문장과 흥미도 점수를 만드는 모듈 (선택: OpenAI로 다듬기)
import json
import os
import re
import urllib.request
from datetime import datetime, timezone

from config import KST, LEAGUES

LEAGUE = {l["id"]: l for l in LEAGUES}


def kst(start_utc):
    return datetime.strptime(start_utc, "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc).astimezone(KST)


def when_label(start_utc, now):
    """'오늘 23:15' / '내일 새벽 04:00' in KST, relative to the post time."""
    t, today = kst(start_utc), now.astimezone(KST).date()
    day = "오늘" if t.date() == today else "내일"
    part = " 새벽" if t.hour < 6 else (" 아침" if t.hour < 11 else "")
    return f"{day}{part} {t:%H:%M}"


def wdl(record, sport):
    """ESPN record summary → Korean. Soccer is W-D-L, US sports are W-L."""
    if not record:
        return None
    p = record.split("-")
    if sport == "soccer" and len(p) == 3:
        return f"{p[0]}승 {p[1]}무 {p[2]}패"
    if len(p) >= 2:
        return f"{p[0]}승 {p[1]}패"
    return record


def n(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------- soccer
def soccer_result(g):
    h, a, facts, score = g["home"], g["away"], [], 0
    hs, as_ = n(h["score"]) or 0, n(a["score"]) or 0
    goals = [x for x in g["goals"] if x.get("player")]
    by_team = {h["id"]: [], a["id"]: []}
    for x in goals:
        by_team.setdefault(x["team_id"], []).append(x)

    def goal_list(team):
        items = []
        for x in by_team.get(team["id"], []):
            tag = " (PK)" if x["penalty"] else (" (자책골)" if x["own_goal"] else "")
            items.append(f"{x['short'] or x['player']} {x['minute']}{tag}")
        return ", ".join(items)

    if goals:
        parts = [f"{t['short']} — {goal_list(t)}" for t in (h, a) if by_team.get(t["id"])]
        facts.append("득점  " + "  |  ".join(parts))

    # running score → comeback / blown leads / late drama
    run, lead_changes, blown, trail = {h["id"]: 0, a["id"]: 0}, 0, 0, {h["id"]: False, a["id"]: False}
    leader = None
    for x in goals:
        run[x["team_id"]] += 1
        new_leader = h["id"] if run[h["id"]] > run[a["id"]] else a["id"] if run[a["id"]] > run[h["id"]] else None
        for tid in run:
            if run[tid] < run[h["id"] if tid == a["id"] else a["id"]]:
                trail[tid] = True
        if leader and new_leader is None:
            blown += 1
        if leader and new_leader and new_leader != leader:
            lead_changes += 1
        leader = new_leader
    winner = h if hs > as_ else a if as_ > hs else None
    if winner and trail[winner["id"]]:
        facts.append(f"{winner['short']} 끌려가다 뒤집은 역전승")
        score += 3
    if not winner and blown >= 2:
        facts.append(f"리드를 {blown}번 내주고 무승부 — 끝까지 알 수 없던 경기")
        score += 2
    last = goals[-1] if goals else None
    if last and int((re.match(r"\d+", last["minute"] or "") or re.match(r"\d+", "0")).group()) >= 85:
        kind = "극장 동점골" if not winner else ("극장 결승골" if abs(hs - as_) == 1 else "막판 골")
        facts.append(f"{last['player']} {last['minute']} {kind}")
        score += 2
    counts = {}
    for x in goals:
        if not x["own_goal"]:
            counts[x["player"]] = counts.get(x["player"], 0) + 1
    for p, c in counts.items():
        if c >= 3:
            facts.append(f"{p} 해트트릭 ({c}골)")
            score += 3
        elif c == 2:
            facts.append(f"{p} 멀티골")
            score += 1
    total = hs + as_
    if total >= 5:
        facts.append(f"한 경기 {total}골 난타전")
        score += total - 3
    elif total == 0:
        facts.append("양 팀 모두 득점 없이 0-0")
    if winner is a and as_ - hs >= 3:
        facts.append(f"{a['short']} 원정에서 {as_ - hs}골 차 완승")
        score += 1
    if h.get("form") and a.get("form"):
        facts.append(f"최근 5경기  {h['short']} {h['form']}  ·  {a['short']} {a['form']}")
    rh, ra = wdl(h.get("record"), "soccer"), wdl(a.get("record"), "soccer")
    if rh and ra:
        facts.append(f"시즌 성적  {h['short']} {rh}  ·  {a['short']} {ra}")
    st_h, st_a = h["stats"], a["stats"]
    if st_h.get("possessionPct") and st_a.get("possessionPct"):
        shots = ""
        if st_h.get("totalShots") and st_a.get("totalShots"):
            shots = f"  ·  슈팅 {st_h['totalShots']}({st_h.get('shotsOnTarget', '-')}) : {st_a['totalShots']}({st_a.get('shotsOnTarget', '-')})"
        facts.append(f"점유율 {float(st_h['possessionPct']):.0f}% : {float(st_a['possessionPct']):.0f}%{shots}")
    if g.get("attendance") and g.get("venue"):
        facts.append(f"관중 {g['attendance']:,}명 · {g['venue']}")
    return facts, score


# ---------------------------------------------------------------- basketball
def star_line(team):
    """'Sengun 35득점 12리바운드 8어시스트' — merge the leaders when it is the same player."""
    unit = {"points": "득점", "rebounds": "리바운드", "assists": "어시스트",
            "pointsPerGame": "득점", "reboundsPerGame": "리바운드", "assistsPerGame": "어시스트"}
    by_player = {}
    for l in team["leaders"]:
        if l["stat"] in unit:
            by_player.setdefault(l["name"], []).append(f"{l['value']}{unit[l['stat']]}")
    if not by_player:
        return None
    name, vals = max(by_player.items(), key=lambda kv: len(kv[1]))
    return f"{name} {' '.join(vals)}"


def nba_result(g):
    h, a, facts, score = g["home"], g["away"], [], 0
    hs, as_ = n(h["score"]) or 0, n(a["score"]) or 0
    winner, loser = (h, a) if hs > as_ else (a, h)
    margin = abs(hs - as_)
    for t in (winner, loser):
        s = star_line(t)
        if s:
            facts.append(f"{t['short']}  {s}")
    pts = {l["name"]: n(l["value"]) for t in (h, a) for l in t["leaders"] if l["stat"] == "points"}
    for p, v in pts.items():
        if v and v >= 40:
            facts.append(f"{p} {v}득점 폭발")
            score += 2
    ph, pa = h["periods"], a["periods"]
    if len(ph) >= 4 and len(pa) >= 4:
        if len(ph) > 4:
            facts.append(f"연장 {len(ph) - 4}차까지 간 승부")
            score += 3
        wh = winner is h
        w3 = sum((ph if wh else pa)[:3]); l3 = sum((pa if wh else ph)[:3])
        if w3 < l3:
            facts.append(f"{winner['short']} 3쿼터까지 {int(l3 - w3)}점 뒤지다 4쿼터 역전")
            score += 3
        big = max(range(4), key=lambda i: max(ph[i], pa[i]))
        if max(ph[big], pa[big]) >= 40:
            team = h if ph[big] >= pa[big] else a
            facts.append(f"{team['short']} {big + 1}쿼터에만 {int(max(ph[big], pa[big]))}점")
            score += 1
    if margin <= 3:
        facts.append(f"{margin}점 차 접전 끝 {winner['short']} 승")
        score += 2
    elif margin >= 25:
        facts.append(f"{margin}점 차 대승")
        score += 1
    recs = winner.get("records") or []
    if len(recs) >= 3:
        where = "홈" if winner is h else "원정"
        facts.append(f"{winner['short']} 시즌 {wdl(recs[0], 'basketball')} ({where} {wdl(recs[1] if winner is h else recs[2], 'basketball')})")
    elif recs:
        facts.append(f"{winner['short']} 시즌 {wdl(recs[0], 'basketball')}")
    sh, sa = h["stats"], a["stats"]
    if sh.get("fieldGoalPct") and sa.get("fieldGoalPct"):
        three = ""
        if sh.get("threePointFieldGoalsMade") and sa.get("threePointFieldGoalsMade"):
            three = f"  ·  3점 {sh['threePointFieldGoalsMade']}/{sh.get('threePointFieldGoalsAttempted', '-')} : {sa['threePointFieldGoalsMade']}/{sa.get('threePointFieldGoalsAttempted', '-')}"
        facts.append(f"야투 {sh['fieldGoalPct']}% : {sa['fieldGoalPct']}%{three}")
    return facts, score


# ---------------------------------------------------------------- baseball
def mlb_result(g):
    h, a, facts, score = g["home"], g["away"], [], 0
    hs, as_ = n(h["score"]) or 0, n(a["score"]) or 0
    winner = h if hs > as_ else a
    innings = max(len(h["periods"]), len(a["periods"]))
    if innings > 9:
        facts.append(f"연장 {innings}회까지 간 승부")
        score += 3
    for t in (h, a):
        for i, r in enumerate(t["periods"]):
            if (r or 0) >= 4:
                facts.append(f"{t['short']} {i + 1}회에만 {int(r)}득점 빅이닝")
                score += 1
    if abs(hs - as_) == 1:
        facts.append(f"1점 차 승부, {winner['short']} 승")
        score += 2
    if hs == 0 or as_ == 0:
        facts.append(f"{winner['short']} 완봉승")
        score += 2
    sh, sa = h["stats"], a["stats"]
    if sh.get("hits") and sa.get("hits"):
        facts.append(f"안타 {sh['hits']} : {sa['hits']}  ·  실책 {sh.get('errors', '-')} : {sa.get('errors', '-')}")
    recs = winner.get("records") or []
    if recs:
        facts.append(f"{winner['short']} 시즌 {wdl(recs[0], 'baseball')}")
    return facts, score


# ---------------------------------------------------------------- previews
def preview(g, now):
    h, a, facts = g["home"], g["away"], []
    facts.append(f"{when_label(g['start_utc'], now)} KST 킥오프" if g["sport"] == "soccer" else f"{when_label(g['start_utc'], now)} KST 시작")
    if g["sport"] == "soccer":
        if h.get("form") and a.get("form"):
            facts.append(f"최근 5경기  {h['short']} {h['form']}  ·  {a['short']} {a['form']}")
    for t in (h, a):
        s = star_line(t)
        if s:
            facts.append(f"{t['short']}  {s} (시즌 평균)")
        if t.get("probable"):
            facts.append(f"{t['short']} 선발 {t['probable']}")
    rh, ra = wdl(h.get("record"), g["sport"]), wdl(a.get("record"), g["sport"])
    if rh and ra:
        facts.append(f"시즌 성적  {h['short']} {rh}  ·  {a['short']} {ra}")
    if g.get("odds") and g["odds"].get("line"):
        ou = f"  ·  오버/언더 {g['odds']['over_under']}" if g["odds"].get("over_under") else ""
        facts.append(f"배당 라인 {g['odds']['line']}{ou}")
    if g.get("venue"):
        facts.append(f"장소 {g['venue']}")
    return facts, 0


DRAMA = ("역전", "극장", "해트트릭", "난타전", "완승", "폭발", "연장", "접전", "대승", "빅이닝", "완봉", "리드를", "쿼터에만", "0-0")


def build_facts(g, now):
    """→ {"facts": [...], "interest": int, "highlight": str}. highlight = the first dramatic line, else the first line."""
    if g["state"] == "pre":
        facts, interest = preview(g, now)
    else:
        facts, interest = {"soccer": soccer_result, "basketball": nba_result, "baseball": mlb_result}[g["sport"]](g)
    highlight = next((f for f in facts if any(k in f for k in DRAMA)), facts[0] if facts else "")
    return {"facts": facts, "interest": interest, "highlight": highlight}


# ---------------------------------------------------------------- optional LLM polish
def polish(g, facts):
    """Rewrite the templated facts into 3 punchy Korean lines with OpenAI. Any failure → templates."""
    key = os.environ.get("OPENAI_API_KEY")
    if not key or not facts:
        return facts
    prompt = {
        "league": LEAGUE[g["league"]]["name"], "home": g["home"]["name"], "away": g["away"]["name"],
        "score": f"{g['home']['score']}-{g['away']['score']}" if g["state"] != "pre" else "경기 전",
        "espn_headline": g.get("headline"), "facts": facts,
    }
    body = {
        "model": os.environ.get("OPENAI_TEXT_MODEL", "gpt-4o-mini"),
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": "스포츠 인스타그램 카드에 들어갈 한국어 문장을 쓴다. 주어진 사실만 사용하고 새 사실을 지어내지 않는다. "
             "팀/선수 이름은 영어 원문 그대로 둔다. 각 문장은 40자 이내, 구어체, 느낌표 남용 금지. "
             "가장 흥미로운 것부터 3개를 골라 JSON {\"facts\": [\"...\", \"...\", \"...\"]} 로만 답한다."},
            {"role": "user", "content": json.dumps(prompt, ensure_ascii=False)},
        ],
    }
    req = urllib.request.Request("https://api.openai.com/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            out = json.loads(json.load(r)["choices"][0]["message"]["content"])
        lines = [str(x).strip() for x in out.get("facts", []) if str(x).strip()]
        return lines[:3] + facts[len(lines):] if len(lines) >= 2 else facts
    except Exception as e:
        print(f"  ! polish failed for {g['id']}: {e}")
        return facts
