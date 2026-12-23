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
from datetime import datetime
from http.client import HTTPException
import json
from pathlib import Path
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from approval import require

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


def recent(user):
    req = urllib.request.Request(
        f"{API}/{user}/media?fields=id,media_type,caption,timestamp,permalink&limit=50",
        headers={"Authorization": "Bearer " + os.environ["IG_ACCESS_TOKEN"]},
    )
    data = request(req).get("data")
    if not isinstance(data, list):
        sys.exit("Cannot verify Instagram history")
    return data


def check_recent(user, caption, is_reel):
    data = recent(user)
    kind = "VIDEO" if is_reel else "CAROUSEL_ALBUM"
    # A changed caption tail is not enough to safely retry the same story.
    lead = " ".join(caption.split())[:150]
    if not lead:
        sys.exit("Missing caption")
    for item in data:
        if item["media_type"] == kind and " ".join((item.get("caption") or "").split())[:150] == lead:
            sys.exit("Possible duplicate on Instagram. Review before retrying.")


def confirmed(user, caption, is_reel, started):
    kind = "VIDEO" if is_reel else "CAROUSEL_ALBUM"
    matches = [item for item in recent(user)
               if item.get("media_type") == kind and item.get("id")
               and (item.get("caption") or "").split() == caption.split()
               and started - 3 <= datetime.fromisoformat(item["timestamp"].replace("Z", "+00:00")).timestamp() <= time.time() + 3]
    if len(matches) > 1:
        sys.exit("Multiple Instagram matches. Review before retrying.")
    if matches:
        item = matches[0]
        return {"media_id": item["id"], "permalink": item.get("permalink"),
                "published_at": item["timestamp"], "verified_by": "instagram_history"}


def finish(user, creation, caption, is_reel):
    started = time.time()
    try:
        result = call(f"{user}/media_publish", creation_id=creation)
        if isinstance(result, dict) and result.get("id"):
            return {"media_id": result["id"]}
    except (SystemExit, OSError, HTTPException, ValueError):
        pass
    # A failed response can arrive after publication. Only GET requests from here.
    for delay in (5, 15, 30):
        time.sleep(delay)
        proof = confirmed(user, caption, is_reel, started)
        if proof:
            print("Confirmed via Instagram history", proof["media_id"])
            return proof
    sys.exit("No confirmed Instagram post. Do not resend automatically.")


def reel(kit, base, user, caption):
    creation = call(f"{user}/media", media_type="REELS", video_url=f"{base}/reel.mp4", caption=caption, share_to_feed="false")["id"]
    wait(creation, 30)  # video takes longer than images
    proof = finish(user, creation, caption, True)
    (Path(kit) / "reel.json").write_text(json.dumps(proof))
    print("Published reel", proof["media_id"])


def main():
    kit, base = sys.argv[1], sys.argv[2].rstrip("/")
    require(kit)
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
    proof = finish(user, creation, caption, False)
    receipt.write_text(json.dumps(dict(proof, slides=len(slides))))
    print("Published carousel", proof["media_id"])


if __name__ == "__main__":
    main()
