# 오늘의 경기 인스타그램 키트를 한 번에 만드는 실행 스크립트 (fetch → facts → cards → caption)
import argparse
import json
import os
from datetime import datetime, timezone

from zoneinfo import ZoneInfo

from config import BUILD, KST, LEAGUES
from fetch import fetch_games, fetch_weekend
from kit import build_fact_kit, build_kit
from live import live_facts
from milestones import build_milestones, settle_pending


def main():
    ap = argparse.ArgumentParser(description="Build today's Instagram kit")
    ap.add_argument("--now", help="ISO time to build for, e.g. 2026-12-07T06:00Z (default: now)")
    ap.add_argument("--out", help="output folder (default: sports/build/<KST date>)")
    ap.add_argument("--results", action="store_true", help="build the older results-recap carousel instead of record-watch facts")
    ap.add_argument("--dry-run", action="store_true", help="do not write sports/state/pending.json (use when testing a date)")
    ap.add_argument("--weekend", action="store_true", help="Friday post: football records that could fall on Saturday/Sunday (never writes state)")
    ap.add_argument("--called", action="store_true", help="the 'called it' post: saved predictions that have come true since they were posted")
    ap.add_argument("--live", action="store_true", help="the 'just now' post: saved predictions that came true in a game that is on right now")
    ap.add_argument("--slot", choices=[l["id"] for l in LEAGUES if l["source"]], help="one league's own post: only that league, games in the next 16 hours, dated in the league's home clock")
    args = ap.parse_args()
    now = datetime.fromisoformat(args.now.replace("Z", "+00:00")) if args.now else datetime.now(timezone.utc)
    day = now.astimezone(KST).strftime("%Y-%m-%d")
    out = args.out or os.path.join(BUILD, day + ("-weekend" if args.weekend else ""))

    if args.called or args.live:
        facts = (live_facts if args.live else settle_pending)(now, save_state=not args.dry_run)
        os.makedirs(out, exist_ok=True)
        json.dump(facts, open(os.path.join(out, "facts.json"), "w"), ensure_ascii=False, indent=1)
        slides, text = build_fact_kit(facts, now, out, called="live" if args.live else "called")
        if not slides:
            print("  no prediction came true")
            open(os.path.join(out, "EMPTY"), "w").close()
            return
        print(f"✔ {len(slides)} slides → {out}\n\n{text}")
        return

    print(f"▶ fetching {'weekend football' if args.weekend else 'games'} for {day} KST (as of {now:%Y-%m-%d %H:%M} UTC)")
    leagues = [args.slot] if args.slot else None
    sport = args.slot and next(l for l in LEAGUES if l["id"] == args.slot)["sport"]
    tz, word = (ZoneInfo("Europe/London"), "today") if sport == "soccer" else (ZoneInfo("America/New_York"), "today" if sport == "football" else "tonight") if args.slot else (KST, "tonight")
    data = fetch_weekend(now) if args.weekend else fetch_games(now, leagues, 16 if args.slot else None)
    os.makedirs(out, exist_ok=True)
    json.dump(data, open(os.path.join(out, "games.json"), "w"), ensure_ascii=False, indent=1)
    print(f"  {len(data['results'])} results, {len(data['previews'])} previews")
    if not data["results"] and not data["previews"]:
        print("  nothing to post today")
        open(os.path.join(out, "EMPTY"), "w").close()
        return
    if args.results:
        slides, text = build_kit(data, now, out)
    else:
        facts = build_milestones(data["previews"], now, save_state=not (args.dry_run or args.weekend), check_pending=not (args.weekend or args.slot), leagues=leagues)
        if args.weekend:  # league leaders and tables can move in Friday games; keep only facts about the teams themselves
            facts = [f for f in facts if not (f["league"] in data["early"] and f["kind"] in ("race", "table"))]
            for f in facts:  # fact lines are written for a same-night post
                for key in ("headline", "detail"):
                    f[key] = f[key].replace(" tonight", " this weekend")
        json.dump(facts, open(os.path.join(out, "facts.json"), "w"), ensure_ascii=False, indent=1)
        slides, text = build_fact_kit(facts, now, out, weekend=data.get("weekend"), tz=tz, word=word)
        if not slides:
            print("  no record-watch facts today")
            open(os.path.join(out, "EMPTY"), "w").close()
            return
    print(f"✔ {len(slides)} slides → {out}")
    for s in slides:
        print("   ", os.path.basename(s))
    print("\n" + text)


if __name__ == "__main__":
    main()
