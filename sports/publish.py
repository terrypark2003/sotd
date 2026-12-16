# 만들어진 키트(이미지 공개 URL + caption.txt)를 Instagram Graph API 캐러셀로 게시하는 스크립트
"""
Usage:
  IG_USER_ID=... IG_ACCESS_TOKEN=... python3 sports/publish.py <kit_dir> <public_base_url>
  IG_USER_ID=... IG_ACCESS_TOKEN=... python3 sports/publish.py <kit_dir> <public_base_url> --reel   # posts <kit_dir>/reel.mp4 as a Reel

<public_base_url> must serve the kit's JPEGs, e.g.
  https://raw.githubusercontent.com/<owner>/<repo>/<branch>/sports/posts/2026-12-07
Graph API only ingests carousel items by public URL, so the workflow commits the day's
images first and passes that raw URL here.
"""
import json
from pathlib import Path
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://graph.facebook.com/v21.0"


LIMITED = 75
PAUSE = str(Path(__file__).with_name("instagram-paused.txt"))


def call(path, **params):
    if os.path.exists(PAUSE):
        sys.exit("Instagram paused. Review instagram-paused.txt before resuming.")
    params["access_token"] = os.environ["IG_ACCESS_TOKEN"]
    req = urllib.request.Request(f"{API}/{path}", data=urllib.parse.urlencode(params).encode())
    return request(req)


def request(req):
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read())
        except ValueError:
            body = {}
        error = body.get("error") if isinstance(body, dict) else None
        error = error if isinstance(error, dict) else {}
        code, sub = error.get("code"), error.get("error_subcode")
        print(f"Instagram HTTP {e.code}, code={code}, subcode={sub}", file=sys.stderr)
        sys.exit(LIMITED if e.code == 429 or code == 4 or sub == 2207051 else 1)


def wait(creation, tries):
    """Containers are processed asynchronously; wait until this one is ready."""
    for _ in range(tries):
        st = request(f"{API}/{creation}?fields=status_code&access_token={os.environ['IG_ACCESS_TOKEN']}")
        if st.get("status_code") == "FINISHED":
            return
        if st.get("status_code") == "ERROR":
            sys.exit(f"container error: {st}")
        time.sleep(10)
    sys.exit("Instagram container not ready")


def check_recent(user, caption, is_reel):
    req = urllib.request.Request(
        f"{API}/{user}/media?fields=media_type,caption&limit=50",
        headers={"Authorization": "Bearer " + os.environ["IG_ACCESS_TOKEN"]},
    )
    data = request(req).get("data")
    if not isinstance(data, list):
        sys.exit("Cannot verify Instagram history")
    kind = "VIDEO" if is_reel else "CAROUSEL_ALBUM"
    # A changed caption tail is not enough to safely retry the same story.
    lead = " ".join(caption.split())[:150]
    if not lead:
        sys.exit("Missing caption")
    for item in data:
        if item["media_type"] == kind and " ".join((item.get("caption") or "").split())[:150] == lead:
            sys.exit("Possible duplicate on Instagram. Review before retrying.")


def reel(kit, base, user, caption):
    creation = call(f"{user}/media", media_type="REELS", video_url=f"{base}/reel.mp4", caption=caption, share_to_feed="false")["id"]
    wait(creation, 30)  # video takes longer than images
    r = call(f"{user}/media_publish", creation_id=creation)
    print("✔ published reel id", r["id"])
    json.dump({"media_id": r["id"]}, open(os.path.join(kit, "reel.json"), "w"))


def main():
    kit, base = sys.argv[1], sys.argv[2].rstrip("/")
    user = os.environ["IG_USER_ID"]
    is_reel = "--reel" in sys.argv
    receipt = Path(kit) / ("reel.json" if is_reel else "published.json")
    if os.path.exists(PAUSE) or receipt.exists():
        sys.exit("Publishing paused or already recorded")
    caption = (Path(kit) / "caption.txt").read_text(encoding="utf8")
    check_recent(user, caption, is_reel)
    if is_reel:
        return reel(kit, base, user, caption)
    slides = sorted(f for f in os.listdir(kit) if f.endswith(".jpg"))
    if not slides:
        sys.exit("no slides in kit")
    children = []
    for f in slides:
        r = call(f"{user}/media", image_url=f"{base}/{f}", is_carousel_item="true")
        children.append(r["id"])
        print("  item", f, r["id"])
    r = call(f"{user}/media", media_type="CAROUSEL", children=",".join(children), caption=caption)
    creation = r["id"]
    wait(creation, 12)
    r = call(f"{user}/media_publish", creation_id=creation)
    print("✔ published media id", r["id"])
    json.dump({"media_id": r["id"], "slides": len(slides)}, open(os.path.join(kit, "published.json"), "w"))  # run_slots.py skips a slot once this exists


if __name__ == "__main__":
    main()
