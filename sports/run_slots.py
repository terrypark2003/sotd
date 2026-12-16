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
import time
from datetime import datetime, timedelta, timezone

from config import BUILD, ROOT
from live import watching
from publish import LIMITED, PAUSE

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


def publish(key, out, manual):
    """Commit the kit to sports/posts/<key>/, post it everywhere, then commit the proof. False = at least one step failed."""
    post = os.path.join(POSTS, key)
    shutil.rmtree(post, ignore_errors=True)
    os.makedirs(post)
    subprocess.run([sys.executable, os.path.join(HERE, "reel.py"), out])  # no reel.mp4 if this fails; the carousel still goes out
    for f in os.listdir(out):
        if f.endswith(".jpg") or f in ("caption.txt", "reel.mp4"):
            shutil.copy(os.path.join(out, f), post)
    commit(f"sports: post {key}", post)  # Instagram fetches the images from the public raw URL
    url = f"https://raw.githubusercontent.com/{os.environ['GITHUB_REPOSITORY']}/{os.environ.get('GITHUB_REF_NAME', 'main')}/sports/posts/{key}"
    cmd = [sys.executable, os.path.join(HERE, "publish.py"), post, url]
    carousel = subprocess.run(cmd).returncode
    result = carousel
    if not carousel and os.path.exists(os.path.join(post, "reel.mp4")):
        result = subprocess.run([*cmd, "--reel"]).returncode
    if result == LIMITED:
        with open(PAUSE, "w", encoding="utf8") as f:
            f.write("Instagram limited publishing. Verify account status and prior posts before removing this file in Git.\n")
        commit("sports: pause Instagram publishing", PAUSE)
    if carousel:
        return False
    ok = result == 0
    if os.environ.get("THREADS_USER_ID") and os.environ.get("THREADS_ACCESS_TOKEN") and subprocess.run([sys.executable, os.path.join(HERE, "threads.py"), post, url]).returncode:
        ok = False
    commit(f"sports: posted {key}", post, *([] if manual or not os.path.isdir(os.path.join(ROOT, "sports", "state")) else [os.path.join(ROOT, "sports", "state")]))
    return ok


def watch(minutes):
    """Until the next hourly run takes over: every few minutes, post any saved prediction that has just come true in a live game."""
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
            if not publish(key, out, False):
                if os.path.exists(os.path.join(POSTS, key, "published.json")):
                    return True  # only an extra failed; retain the carousel receipt
                # put the prediction back, drop the unposted folder, and stop: the next hourly run tries once more.
                # Retrying every pass sent a refused post to Instagram 16 times in an hour.
                subprocess.run(["git", "-C", ROOT, "checkout", "--", "sports/state"])
                shutil.rmtree(os.path.join(POSTS, key), ignore_errors=True)
                commit(f"sports: drop unposted {key}", os.path.join(POSTS, key))
                return True
        time.sleep(POLL)
    return failed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--now")
    ap.add_argument("--slot", choices=[s["name"] for s in SLOTS], help="build this slot regardless of the clock (manual run: never writes state)")
    ap.add_argument("--publish", action="store_true")
    ap.add_argument("--watch", type=int, default=0, help="after the slots, watch live games for this many minutes and post records as they fall (needs --publish)")
    args = ap.parse_args()
    if args.publish and os.path.exists(PAUSE):
        sys.exit("Instagram paused. Review instagram-paused.txt before resuming.")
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
        if os.path.exists(os.path.join(POSTS, key, "published.json")):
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
        if not publish(key, out, manual):
            if os.path.exists(PAUSE):
                sys.exit(1)
            failed = True
    if args.watch and args.publish and not manual:
        failed = watch(args.watch) or failed
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
