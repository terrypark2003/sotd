# 같은 키트(이미지 공개 URL + caption.txt)를 Threads API 캐러셀로 게시하는 스크립트
"""
Usage:
  THREADS_USER_ID=... THREADS_ACCESS_TOKEN=... python3 sports/threads.py <kit_dir> <public_base_url>

Threads text is capped at 500 characters, so the caption is cut at the last whole line that fits.
"""
import json
import os
import sys
import time
import urllib.parse
import urllib.request

API = "https://graph.threads.net/v1.0"


def call(path, **params):
    params["access_token"] = os.environ["THREADS_ACCESS_TOKEN"]
    req = urllib.request.Request(f"{API}/{path}", data=urllib.parse.urlencode(params).encode())
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def short(caption, limit=500):
    out = ""
    for line in caption.split("\n"):
        if len(out) + len(line) + 1 > limit:
            break
        out += line + "\n"
    return out.strip()


def main():
    kit, base = sys.argv[1], sys.argv[2].rstrip("/")
    user = os.environ["THREADS_USER_ID"]
    slides = sorted(f for f in os.listdir(kit) if f.endswith(".jpg"))
    text = short(open(os.path.join(kit, "caption.txt")).read())
    children = [call(f"{user}/threads", media_type="IMAGE", image_url=f"{base}/{f}", is_carousel_item="true")["id"] for f in slides]
    creation = call(f"{user}/threads", media_type="CAROUSEL", children=",".join(children), text=text)["id"]
    time.sleep(30)  # Threads asks for a pause before publishing a container
    r = call(f"{user}/threads_publish", creation_id=creation)
    print("✔ published thread id", r["id"])
    json.dump({"thread_id": r["id"]}, open(os.path.join(kit, "threads.json"), "w"))


if __name__ == "__main__":
    main()
