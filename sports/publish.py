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
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://graph.facebook.com/v21.0"


def call(path, **params):
    params["access_token"] = os.environ["IG_ACCESS_TOKEN"]
    req = urllib.request.Request(f"{API}/{path}", data=urllib.parse.urlencode(params).encode())
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:  # say why Instagram refused; the body never holds the token
        sys.exit(f"Instagram API {path.split('/')[-1]} failed: HTTP {e.code} {e.read().decode(errors='replace')[:500]}")


def wait(creation, tries):
    """Containers are processed asynchronously; wait until this one is ready."""
    for _ in range(tries):
        st = json.load(urllib.request.urlopen(f"{API}/{creation}?fields=status_code&access_token={os.environ['IG_ACCESS_TOKEN']}"))
        if st.get("status_code") == "FINISHED":
            return
        if st.get("status_code") == "ERROR":
            sys.exit(f"container error: {st}")
        time.sleep(10)


def reel(kit, base, user):
    caption = open(os.path.join(kit, "caption.txt")).read()
    creation = call(f"{user}/media", media_type="REELS", video_url=f"{base}/reel.mp4", caption=caption, share_to_feed="false")["id"]
    wait(creation, 30)  # video takes longer than images
    r = call(f"{user}/media_publish", creation_id=creation)
    print("✔ published reel id", r["id"])
    json.dump({"media_id": r["id"]}, open(os.path.join(kit, "reel.json"), "w"))


def main():
    kit, base = sys.argv[1], sys.argv[2].rstrip("/")
    user = os.environ["IG_USER_ID"]
    if "--reel" in sys.argv:
        return reel(kit, base, user)
    slides = sorted(f for f in os.listdir(kit) if f.endswith(".jpg"))
    caption = open(os.path.join(kit, "caption.txt")).read()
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
