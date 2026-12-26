# 종료 경기 한 건으로 SOTD 결과 표지와 선수 또는 경기 흐름 카드를 만든다.
"""python sports/postgame.py sports/build/verified.json EVENT_ID OUTPUT_FOLDER   (only games verify.py marked verified)"""
import json
import sys
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path

from PIL import Image, ImageDraw

from cards import H, M, W, THEMES, bottom_bar, display, fit, label, masthead
from config import LEAGUES

RIGHT = W - M


def panel(series, league, theme):
    t = THEMES[theme]
    im = Image.new("RGB", (W, H), t["bg"])
    d = ImageDraw.Draw(im)
    masthead(d, series, league, t)
    d.rectangle((M, 1220, RIGHT, 1222), fill=t["ink"])
    bottom_bar(d, t["ink"], t["ink2"], "Data: ESPN")
    return im, d, t


def score(g, league, date, cue):
    im, d, t = panel("Score", league, "dark")
    d.text((M, 237), "FINAL", font=display(74), fill=t["figure"], anchor="ls")
    d.text((RIGHT, 231), date, font=label(36), fill=t["ink"], anchor="rs")
    teams = [g["away"], g["home"]]
    for i, team in enumerate(teams):
        y = 290 + i * 348
        accent = t["figure"] if int(team["score"]) > int(teams[1-i]["score"]) else t["ink"]
        d.rectangle((M, y, RIGHT, y + 6), fill=t["ink"])
        d.text((M, y + 72), "HOME" if i else "AWAY", font=label(32), fill=t["muted"], anchor="ls")
        value = str(team["score"])
        number = display(272)
        d.text((RIGHT, y + 286), value, font=number, fill=accent, anchor="rs")
        name = team["short"].upper()
        width = RIGHT - M - d.textlength(value, font=number) - 36
        d.text((M, y + 286), name, font=fit(d, name, display, 145, width, 32), fill=t["ink"], anchor="ls")
    d.rectangle((M, 986, RIGHT, 992), fill=t["ink"])
    d.text((M, 1116), cue, font=label(42, "SemiBold"), fill=t["ink"], anchor="ls")
    d.line((890, 1100, 1000, 1100), fill=t["figure"], width=10)
    d.line([(966, 1066), (1000, 1100), (966, 1134)], fill=t["figure"], width=10)
    return im


def star(league, team, leader):
    points, total = int(leader["value"]), int(team["score"])
    share = points / total
    im, d, t = panel("Star", league, "red")
    name = leader["name"].upper()
    d.text((M, 329), name, font=fit(d, name, display, 152, RIGHT - M, 36), fill=t["ink"], anchor="ls")
    d.text((M, 824), str(points), font=display(510), fill=t["figure"], anchor="ls")
    d.text((RIGHT, 818), "PTS", font=display(112), fill=t["ink"], anchor="rs")
    d.rectangle((M, 893, RIGHT, 945), fill=t["rule"])
    d.rectangle((M, 893, M + round((RIGHT - M) * share), 945), fill=t["figure"])
    d.text((M, 1082), f"{share:.1%}", font=display(120), fill=t["ink"], anchor="ls")
    note = f"of {team['short']} scoring"
    d.text((RIGHT, 1078), note, font=fit(d, note, label, 45, 510, 24), fill=t["ink"], anchor="rs")
    d.text((M, 1172), f"{points} of {total} team points", font=label(36), fill=t["ink"], anchor="ls")
    return im, f"{leader['name']} scored {points} points for the {team['short']}, {share:.1%} of the team total."


def story(g, league, teams):
    soccer = g["sport"] == "soccer"
    rows = []
    running = [0, 0]
    if soccer:
        for goal in g["goals"]:
            side = next((i for i, team in enumerate(teams) if team["id"] == goal["team_id"]), None)
            if side is None or not goal["minute"] or not goal["short"]:
                raise ValueError("Incomplete goal log")
            running[side] += 1
            suffix = " (OG)" if goal["own_goal"] else " (P)" if goal["penalty"] else ""
            minute = goal["minute"].replace("'+", "+")
            rows.append((minute, goal["short"] + suffix, *running))
        title = "GOAL BY GOAL"
    else:
        title = "BY INNING" if g["sport"] == "baseball" else "BY QUARTER"
        periods = [team["periods"] for team in teams]
        for i in range(max(map(len, periods))):
            for j, values in enumerate(periods):
                if i < len(values):
                    running[j] += int(values[i])
            rows.append((str(i + 1), "", *running))
    if running != [int(t["score"]) for t in teams] or not 1 <= len(rows) <= 12:
        raise ValueError("Incomplete or unsupported scoring sequence")
    im, d, t = panel("Story", league, "bone")
    d.text((M, 307), title, font=display(128), fill=t["ink"], anchor="ls")
    d.text((M, 392), "Scorer" if soccer else "Running score", font=label(32), fill=t["ink2"], anchor="ls")
    for x, team in zip((790, RIGHT), teams):
        d.text((x, 392), team["abbr"], font=label(34, "SemiBold"), fill=t["ink"], anchor="rs")
    step = min(165, 780 // len(rows))
    for i, (mark, who, away, home) in enumerate(rows):
        y = 420 + step * i
        d.rectangle((M, y, RIGHT, y + 2), fill=t["rule"])
        d.text((M, y + step//2), mark, font=label(34), fill=t["ink2"], anchor="lm")
        d.text((235, y + step//2), who, font=fit(d, who, label, 42, 415, 22), fill=t["ink"], anchor="lm")
        for x, value, other in [(790, away, home), (RIGHT, home, away)]:
            d.text((x, y + step//2), str(value), font=display(min(78, step-16)), fill=t["figure"] if value > other else t["ink"], anchor="rm")
    if soccer:
        minute, who, _, _ = rows[-1]
        if len(rows) > 1 and running[0] == running[1]:
            return im, f"{minute} | {who} brought the scores level."
        return im, f"{who} scored the final goal ({minute}). Swipe for the full sequence."
    winner = 0 if running[0] > running[1] else 1
    deficit = max(row[3-winner] - row[2+winner] for row in rows)
    if deficit > 0 and running[0] != running[1]:
        return im, f"{teams[winner]['short']} trailed by {deficit} before coming back to win."
    return im, "Swipe to see how the score changed from start to finish."


def build(g, out):
    if not g["completed"] or g["state"] != "post":
        raise ValueError("Final games only")
    teams = [g["away"], g["home"]]
    league = next(l["name"] for l in LEAGUES if l["id"] == g["league"])
    zone = "Europe/London" if g["sport"] == "soccer" else "America/New_York"
    start = datetime.fromisoformat(g["start_utc"].replace("Z", "+00:00"))
    date = start.astimezone(ZoneInfo(zone)).strftime("%d %b %Y %Z")
    players = [(t, a) for t in teams for a in t["leaders"] if a["stat"] == "points" and str(a["value"]).isdigit()]
    if g["league"] == "nba" and len(players) == 2 and players[0][1]["value"] != players[1][1]["value"]:
        team, leader = max(players, key=lambda pair: int(pair[1]["value"]))
        if not 0 < int(leader["value"]) <= int(team["score"]):
            raise ValueError("Invalid point total")
        inner, line = star(league, team, leader)
        series, cue = "Star", "Who led the scoring?"
    else:
        inner, line = story(g, league, teams)
        series, cue = "Story", "See the scoring timeline"
    final = "  /  ".join(f"{t['short']} {t['score']}" for t in teams)
    caption = f"{final}\n{league} · {date}\n\n{line}\n\n@sotd.sports #ScoreOfTheDay #{series}OfTheDay #{g['league'].upper()}"
    cover = score(g, league, date, cue)
    out.mkdir(parents=True, exist_ok=False)
    cover.save(out / "01-score.jpg", quality=95)
    inner.save(out / f"02-{series.lower()}.jpg", quality=95)
    (out / "caption.txt").write_text(caption, encoding="utf8")


if __name__ == "__main__":
    source, event, folder = sys.argv[1:]
    games = json.loads(Path(source).read_text(encoding="utf8"))["results"]
    game, = [g for g in games if str(g["id"]) == event]
    check = game.get("check") or {}
    if check.get("status") != "verified":
        sys.exit(f"Not verified ({check.get('status', 'never checked')}). Run sports/verify.py and use its verified.json.")
    print("Only ESPN has, check by eye:", ", ".join(check["unchecked"]) or "nothing")
    build(game, Path(folder))
