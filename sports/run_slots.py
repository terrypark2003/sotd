# 시각표(SLOTS)에 따라 지금 올려야 할 게시물을 만들고, 아직 안 올라간 것만 Instagram에 게시하는 실행기
"""
Runs every hour from GitHub Actions and only makes drafts. A slot is "due" from its hour until CATCH_UP hours
later, and is done once its folder sports/posts/<utc date>-<slot>/ exists. Posting is a separate command that
needs the approval code of that exact draft (approval.py).

  python3 sports/run_slots.py --stage              # the hourly job: commit what is due as drafts
  python3 sports/run_slots.py --slot nba           # build one slot now (no draft, no state)
  SOTD_APPROVED=<code> python3 sports/run_slots.py --post 2026-12-23-nba   # post one approved draft
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

import approval
from config import BUILD, ROOT
from live import STATE, watching
from publish import PAUSE

# due = UTC hour. Football goes out in the European morning, US sports in the US morning.
SLOTS = [
    {"name": "ucl", "due": 9},
    {"name": "epl", "due": 10},
    {"name": "called", "due": 13},  # predictions that came true since they were posted
    {"name": "laliga", "due": 11},
    {"name": "ligue1", "due": 12},
    {"name": "mlb", "due": 14},
    {"name": "nba", "due": 15},
    {"name": "nfl", "due": 16},
    {"name": "weekend", "due": 16, "weekday": 4},  # Friday: Saturday/Sunday football
]
POLL = 150  # seconds between looks at the live box scores
CATCH_UP = 5  # hours after `due` in which a missed slot is still drafted
POSTS = os.path.join(ROOT, "sports", "posts")
HERE = os.path.dirname(os.path.abspath(__file__))


def git(*args):
    subprocess.run(["git", "-C", ROOT, *args], check=True)


def commit(msg, *paths):
    git("add", *paths)
    if subprocess.run(["git", "-C", ROOT, "diff", "--cached", "--quiet"]).returncode:
        git("commit", "-q", "-m", msg)
        git("push", "-q")


def rows():
    return json.load(open(STATE)) if os.path.exists(STATE) else []


def stage(key, out, before=None):
    """Commit the kit to sports/posts/<key>/ as a draft and print its approval code. Posts nothing.

    `before` = the saved predictions as they were before this kit was built. New ones wait inside the draft and are
    saved only when it is posted, so "we called it" never refers to a post nobody saw."""
    post = os.path.join(POSTS, key)
    os.makedirs(post)
    subprocess.run([sys.executable, os.path.join(HERE, "reel.py"), out])  # no reel.mp4 if this fails; the carousel is still a draft
    for f in os.listdir(out):
        if f.endswith(".jpg") or f in ("caption.txt", "reel.mp4"):
            shutil.copy(os.path.join(out, f), post)
    paths = [post]
    if before is not None:
        new = [p for p in rows() if p not in before]
        if new:
            json.dump(new, open(os.path.join(post, "predictions.json"), "w"), ensure_ascii=False, indent=1)
        json.dump(before, open(STATE, "w"), ensure_ascii=False, indent=1)
    elif os.path.exists(STATE):
        paths.append(STATE)
    commit(f"sports: draft {key}", *paths)
    print(f"DRAFT {key} is waiting for approval. Approval code: {approval.code(post)}", flush=True)


def publish(key):
    """Post one approved draft everywhere, then commit the proof. False = at least one step failed."""
    post = os.path.join(POSTS, key)
    approval.require(post)
    url = f"https://raw.githubusercontent.com/{os.environ['GITHUB_REPOSITORY']}/{os.environ.get('GITHUB_REF_NAME', 'main')}/sports/posts/{key}"
    cmd = [sys.executable, os.path.join(HERE, "publish.py"), post, url]
    carousel = subprocess.run(cmd).returncode
    result = carousel
    if not carousel and os.path.exists(os.path.join(post, "reel.mp4")):
        result = subprocess.run([*cmd, "--reel"]).returncode
    if result:
        with open(PAUSE, "w", encoding="utf8") as f:
            f.write(f"Review Instagram history and account status for {key} before removing this file in Git.\n")
        commit("sports: pause Instagram publishing", PAUSE)
    if carousel:
        return False
    ok = result == 0
    if os.environ.get("THREADS_USER_ID") and os.environ.get("THREADS_ACCESS_TOKEN") and subprocess.run([sys.executable, os.path.join(HERE, "threads.py"), post, url]).returncode:
        ok = False
    paths, waiting = [post], os.path.join(post, "predictions.json")
    if os.path.exists(waiting):
        saved = rows()
        json.dump(saved + [p for p in json.load(open(waiting)) if p not in saved], open(STATE, "w"), ensure_ascii=False, indent=1)
        paths.append(STATE)
    commit(f"sports: posted {key}", *paths)
    return ok


def watch(minutes):
    """Until the next hourly run takes over: every few minutes, draft a post for any saved prediction that has just come true in a live game."""
    end = time.time() + minutes * 60
    failed = False
    while time.time() < end:
        now = datetime.now(timezone.utc)
        if not watching(now, now + timedelta(seconds=end - time.time())):
            print("= live: no predicted game on before the next run")
            break
        key = f"{now:%Y-%m-%d}-live-{now:%H%M}"
        out = os.path.join(BUILD, key)
        if subprocess.run([sys.executable, os.path.join(HERE, "daily.py"), "--live", "--now", now.isoformat(), "--out", out]).returncode:
            failed = True
        elif not os.path.exists(os.path.join(out, "EMPTY")):
            print(f"▶ {key}", flush=True)
            stage(key, out)
        time.sleep(POLL)
    return failed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--now")
    ap.add_argument("--slot", choices=[s["name"] for s in SLOTS], help="build this slot regardless of the clock (manual run: never writes state)")
    ap.add_argument("--stage", action="store_true", help="commit what was built as drafts that wait for approval")
    ap.add_argument("--post", metavar="KEY", help="post one draft (a folder under sports/posts); SOTD_APPROVED must hold its approval code")
    ap.add_argument("--watch", type=int, default=0, help="after the slots, watch live games for this many minutes and draft records as they fall (needs --stage)")
    args = ap.parse_args()
    if args.post and os.path.exists(PAUSE):
        sys.exit("Instagram paused. Review instagram-paused.txt before resuming.")
    if args.post:
        if os.path.basename(args.post) != args.post or not os.path.isdir(os.path.join(POSTS, args.post)):
            sys.exit("No such draft")
        if os.path.exists(os.path.join(POSTS, args.post, "published.json")):
            sys.exit("Already posted")
        if not (os.environ.get("IG_USER_ID") and os.environ.get("IG_ACCESS_TOKEN")):
            sys.exit("IG_USER_ID / IG_ACCESS_TOKEN are not set")
        sys.exit(0 if publish(args.post) else 1)
    now = datetime.fromisoformat(args.now.replace("Z", "+00:00")) if args.now else datetime.now(timezone.utc)
    manual = bool(args.slot or args.now)
    failed = False
    for s in SLOTS:
        if args.slot:
            if s["name"] != args.slot:
                continue
        elif not (s["due"] <= now.hour < s["due"] + CATCH_UP and s.get("weekday", now.weekday()) == now.weekday()):
            continue
        key = f"{now:%Y-%m-%d}-{s['name']}"
        if os.path.isdir(os.path.join(POSTS, key)):
            print(f"= {key}: already posted or waiting for approval")
            continue
        out = os.path.join(BUILD, key)
        shutil.rmtree(out, ignore_errors=True)
        cmd = [sys.executable, os.path.join(HERE, "daily.py"), "--now", now.isoformat(), "--out", out]
        cmd += ["--" + s["name"]] if s["name"] in ("weekend", "called") else ["--slot", s["name"]]
        if manual:
            cmd.append("--dry-run")
        before = rows()
        print(f"▶ {key}", flush=True)
        if subprocess.run(cmd).returncode:
            failed = True
            continue
        if os.path.exists(os.path.join(out, "EMPTY")):
            print(f"  {key}: nothing worth posting")
            continue
        if args.stage:
            stage(key, out, None if s["name"] == "called" else before)
    if args.watch and args.stage and not manual:
        failed = watch(args.watch) or failed
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
