# 시각표(SLOTS)에 따라 지금 올려야 할 게시물을 만들고, 아직 안 올라간 것만 Instagram에 게시하는 실행기
"""
Runs every hour from GitHub Actions. A slot is "due" from its hour until CATCH_UP hours later, and is
done once sports/posts/<utc date>-<slot>/published.json exists. So a scheduled run that GitHub drops
or delays is simply picked up by the next hour's run, and nothing is ever posted twice.

  python3 sports/run_slots.py --publish            # the hourly job
  python3 sports/run_slots.py --slot nba           # build one slot now (dry run, no post, no state)
  python3 sports/run_slots.py --slot nba --publish # build and post one slot now (state still untouched)
"""
import argparse
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone

from config import BUILD, ROOT

# due = UTC hour. Football goes out in the European morning, US sports in the US morning.
SLOTS = [
    {"name": "epl", "due": 10},
    {"name": "called", "due": 13},  # predictions that came true since they were posted
    {"name": "laliga", "due": 11},
    {"name": "ligue1", "due": 12},
    {"name": "mlb", "due": 14},
    {"name": "nba", "due": 15},
    {"name": "weekend", "due": 16, "weekday": 4},  # Friday: Saturday/Sunday football
]
CATCH_UP = 5  # hours after `due` in which a missed slot is still posted
POSTS = os.path.join(ROOT, "sports", "posts")
HERE = os.path.dirname(os.path.abspath(__file__))


def git(*args):
    subprocess.run(["git", "-C", ROOT, *args], check=True)


def commit(msg, *paths):
    git("add", *paths)
    if subprocess.run(["git", "-C", ROOT, "diff", "--cached", "--quiet"]).returncode:
        git("commit", "-q", "-m", msg)
        git("push", "-q")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--now")
    ap.add_argument("--slot", choices=[s["name"] for s in SLOTS], help="build this slot regardless of the clock (manual run: never writes state)")
    ap.add_argument("--publish", action="store_true")
    args = ap.parse_args()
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
        post = os.path.join(POSTS, key)
        if os.path.exists(os.path.join(post, "published.json")):
            print(f"= {key}: already posted")
            continue
        out = os.path.join(BUILD, key)
        shutil.rmtree(out, ignore_errors=True)
        cmd = [sys.executable, os.path.join(HERE, "daily.py"), "--now", now.isoformat(), "--out", out]
        cmd += ["--" + s["name"]] if s["name"] in ("weekend", "called") else ["--slot", s["name"]]
        if manual:
            cmd.append("--dry-run")
        print(f"▶ {key}", flush=True)
        if subprocess.run(cmd).returncode:
            failed = True
            continue
        if os.path.exists(os.path.join(out, "EMPTY")):
            print(f"  {key}: nothing worth posting")
            continue
        if not args.publish:
            continue
        if not (os.environ.get("IG_USER_ID") and os.environ.get("IG_ACCESS_TOKEN")):
            sys.exit("IG_USER_ID / IG_ACCESS_TOKEN are not set")
        shutil.rmtree(post, ignore_errors=True)
        os.makedirs(post)
        subprocess.run([sys.executable, os.path.join(HERE, "reel.py"), out])  # no reel.mp4 if this fails; the carousel still goes out
        for f in os.listdir(out):
            if f.endswith(".jpg") or f in ("caption.txt", "reel.mp4"):
                shutil.copy(os.path.join(out, f), post)
        commit(f"sports: post {key}", post)  # Instagram fetches the images from the public raw URL
        url = f"https://raw.githubusercontent.com/{os.environ['GITHUB_REPOSITORY']}/{os.environ.get('GITHUB_REF_NAME', 'main')}/sports/posts/{key}"
        if subprocess.run([sys.executable, os.path.join(HERE, "publish.py"), post, url]).returncode:
            failed = True  # no published.json, so the next hourly run tries this slot again
            continue
        # extras: a failure here turns the run red but never repeats the carousel
        if os.path.exists(os.path.join(post, "reel.mp4")) and subprocess.run([sys.executable, os.path.join(HERE, "publish.py"), post, url, "--reel"]).returncode:
            failed = True
        if os.environ.get("THREADS_USER_ID") and os.environ.get("THREADS_ACCESS_TOKEN") and subprocess.run([sys.executable, os.path.join(HERE, "threads.py"), post, url]).returncode:
            failed = True
        commit(f"sports: posted {key}", post, *([] if manual or not os.path.isdir(os.path.join(ROOT, "sports", "state")) else [os.path.join(ROOT, "sports", "state")]))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
