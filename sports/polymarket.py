# Polymarket 경기 승률을 캡션용 한 줄로 만드는 모듈 (읽기 전용 공개 API, 링크 없음)
# 실패하거나 맞는 마켓이 없으면 None 을 돌려줘서 게시가 막히지 않게 한다.
import json
import os
import re
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

API = "https://gamma-api.polymarket.com/public-search"
_cache = {}


def _norm(s):
    s = re.sub(r"[^a-z0-9 ]", " ", (s or "").lower())
    s = re.sub(r"\b(fc|afc|cf|sc|ac|as|ogc|rc|the)\b", " ", s)
    return " ".join(s.split())


def _same(a, b):
    a, b = _norm(a), _norm(b)
    return bool(a and b) and (a == b or a in b or b in a)


def _get(q):
    if q in _cache:
        return _cache[q]
    url = API + "?" + urllib.parse.urlencode({"q": q, "limit_per_type": 8, "events_status": "active"})
    req = urllib.request.Request(url, headers={"User-Agent": "sotd-record-watch"})
    with urllib.request.urlopen(req, timeout=8) as r:
        _cache[q] = json.load(r).get("events") or []
    return _cache[q]


def _when(s):
    try:
        return datetime.fromisoformat((s or "").replace("Z", "+00:00"))
    except ValueError:
        return None


def _team(ev, name):
    for t in ev.get("teams") or []:
        if _same(name, t.get("name")) or _same(name, t.get("alias")):
            return t
    return None


def _pct(p):
    return f"{round(float(p) * 100)}%"


def game_odds(game, now):
    """'Arsenal vs Bournemouth' -> 'Arsenal 61% · Draw 24% · Bournemouth 16%' (or None)."""
    if os.environ.get("SOTD_NO_ODDS") or not game or " vs " not in game:
        return None
    a, b = [x.strip() for x in game.split(" vs ", 1)]
    try:
        events = _get(f"{a} {b}")
    except Exception as e:  # network / API problems never block the post
        print(f"! polymarket: {e}")
        return None
    now = now.astimezone(timezone.utc)
    for ev in events:
        start = _when(ev.get("startTime") or ev.get("endDate"))
        if not start or not (now - timedelta(hours=3) <= start <= now + timedelta(hours=40)):
            continue
        ta, tb = _team(ev, a), _team(ev, b)
        if not ta or not tb or ta is tb:
            continue
        price = {}
        for m in ev.get("markets") or []:
            if m.get("closed") or m.get("sportsMarketType") != "moneyline":
                continue
            try:
                outs, prices = json.loads(m["outcomes"]), json.loads(m["outcomePrices"])
            except Exception:
                continue
            if outs[:2] == ["Yes", "No"]:  # soccer: one Yes/No market per result
                title = m.get("groupItemTitle") or ""
                if title.lower().startswith("draw"):
                    price["draw"] = prices[0]
                elif _same(title, ta["name"]):
                    price["a"] = prices[0]
                elif _same(title, tb["name"]):
                    price["b"] = prices[0]
            else:  # NBA / MLB: one market, outcomes are the two teams
                for o, p in zip(outs, prices):
                    if _same(o, ta["name"]) or _same(o, ta.get("alias")):
                        price["a"] = p
                    elif _same(o, tb["name"]) or _same(o, tb.get("alias")):
                        price["b"] = p
        if "a" not in price or "b" not in price:
            continue
        parts = [f"{a} {_pct(price['a'])}"]
        if "draw" in price:
            parts.append(f"Draw {_pct(price['draw'])}")
        parts.append(f"{b} {_pct(price['b'])}")
        return " · ".join(parts)
    return None
