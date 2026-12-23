# 같은 키트(이미지 공개 URL + caption.txt)를 Threads API 캐러셀로 게시하는 스크립트
"""
Usage:
  THREADS_USER_ID=... THREADS_ACCESS_TOKEN=... python3 sports/threads.py <kit_dir> <public_base_url>
  python3 sports/threads.py <kit_dir> <public_base_url> --dry-run   # print the text and image URLs, call nothing

Checked against developers.facebook.com/docs/threads on 2026-12-11: a carousel takes 2 to 20 items, text is
capped at 500 characters with emoji counted as UTF-8 bytes, and a post carries one topic tag.
The token is only ever sent in the request; errors print the API's answer, never the URL.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from approval import require

API = "https://graph.threads.net/v1.0"
LIMIT = 500


def call(path, method="POST", **params):
    params["access_token"] = os.environ["THREADS_ACCESS_TOKEN"]
    data = urllib.parse.urlencode(params)
    req = urllib.request.Request(f"{API}/{path}", data=data.encode()) if method == "POST" else urllib.request.Request(f"{API}/{path}?{data}")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"Threads API {method} {path.split('?')[0]} failed: HTTP {e.code} {e.read().decode(errors='replace')[:500]}")
    except urllib.error.URLError as e:
        sys.exit(f"Threads API {method} {path.split('?')[0]} failed: {e.reason}")


def short_caption(caption):
    """→ (text, topic_tag). Header, as many whole record lines as fit, then the follow line; the tag goes in topic_tag."""
    lines = caption.split("\n")
    facts = [l for l in lines[2:] if l and not l.startswith((" ", "#")) and not l.startswith("Follow") and not l.startswith("We'll")]
    tags = [w[1:] for w in lines[-1].split() if w.startswith("#")]
    tail = "\n\nFollow @sotd.sports"
    text = lines[0] + "\n" + lines[1] + "\n"
    for f in facts:
        if len((text + "\n" + f + tail).encode()) > LIMIT:
            break
        text += "\n" + f
    return text + tail, (tags[3] if len(tags) > 3 else tags[0] if tags else None)


def wait(container, pause=30):
    for _ in range(300 // pause):
        st = call(container, "GET", fields="status,error_message")
        if st.get("status") in ("FINISHED", "PUBLISHED"):
            return
        if st.get("status") in ("ERROR", "EXPIRED"):
            sys.exit(f"Threads container {st.get('status')}: {st.get('error_message')}")
        time.sleep(pause)
    sys.exit("Threads container was not ready after 5 minutes")


def main():
    kit, base = sys.argv[1], sys.argv[2].rstrip("/")
    urls = [f"{base}/{f}" for f in sorted(os.listdir(kit)) if f.endswith(".jpg")][:20]
    text, tag = short_caption(open(os.path.join(kit, "caption.txt")).read())
    if "--dry-run" in sys.argv:
        print(f"--- text ({len(text.encode())} bytes, topic tag: {tag})\n{text}\n--- images")
        print("\n".join(urls))
        return
    if not urls:
        sys.exit("no slides in kit")
    require(kit)
    user = os.environ["THREADS_USER_ID"]
    extra = {"topic_tag": tag} if tag else {}
    if len(urls) == 1:  # a carousel needs at least two items
        creation = call(f"{user}/threads", media_type="IMAGE", image_url=urls[0], text=text, **extra)["id"]
    else:
        children = [call(f"{user}/threads", media_type="IMAGE", image_url=u, is_carousel_item="true")["id"] for u in urls]
        for c in children:  # a carousel made before its items are processed is refused ("Invalid Carousel Children")
            wait(c, 5)
        creation = call(f"{user}/threads", media_type="CAROUSEL", children=",".join(children), text=text, **extra)["id"]
    wait(creation)
    post = call(f"{user}/threads_publish", creation_id=creation)["id"]
    link = call(post, "GET", fields="permalink").get("permalink")
    print("✔ published thread id", post, link or "")
    json.dump({"thread_id": post, "permalink": link}, open(os.path.join(kit, "threads.json"), "w"))


if __name__ == "__main__":
    main()
