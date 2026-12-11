# 만들어진 키트(이미지 공개 URL + caption.txt)를 Instagram Graph API 캐러셀로 게시하는 스크립트
"""
Usage:
  IG_USER_ID=... IG_ACCESS_TOKEN=... python3 sports/publish.py <kit_dir> <public_base_url>

<public_base_url> must serve the kit's JPEGs, e.g.
  https://raw.githubusercontent.com/<owner>/<repo>/<branch>/sports/posts/2026-12-07
Graph API only ingests carousel items by public URL, so the workflow commits the day's
images first and passes that raw URL here.
"""
import json
import os
import sys
import time
import urllib.parse
import urllib.request

API = "https://graph.facebook.com/v21.0"


def call(path, **params):
    params["access_token"] = os.environ["IG_ACCESS_TOKEN"]
    req = urllib.request.Request(f"{API}/{path}", data=urllib.parse.urlencode(params).encode())
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def main():
    kit, base = sys.argv[1], sys.argv[2].rstrip("/")
    user = os.environ["IG_USER_ID"]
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
    for _ in range(12):  # items are processed asynchronously; wait until the container is ready
        st = json.load(urllib.request.urlopen(f"{API}/{creation}?fields=status_code&access_token={os.environ['IG_ACCESS_TOKEN']}"))
        if st.get("status_code") == "FINISHED":
            break
        if st.get("status_code") == "ERROR":
            sys.exit(f"container error: {st}")
        time.sleep(10)
    r = call(f"{user}/media_publish", creation_id=creation)
    print("✔ published media id", r["id"])
    json.dump({"media_id": r["id"], "slides": len(slides)}, open(os.path.join(kit, "published.json"), "w"))  # run_slots.py skips a slot once this exists


if __name__ == "__main__":
    main()
