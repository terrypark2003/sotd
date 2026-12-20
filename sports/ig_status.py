# 게시하지 않고 Instagram 게시 한도 사용량과 최근 게시물을 읽기 전용으로 조회하는 스크립트
"""
Usage:
  IG_USER_ID=... IG_ACCESS_TOKEN=... python3 sports/ig_status.py

Only GET requests: nothing is uploaded or published. A block that Instagram applies at publish
time (code 4 / subcode 2207051) may not show here; this tells you the quota and what is live.
"""
import os
import urllib.request

from publish import API, recent, request


def main():
    user = os.environ["IG_USER_ID"]
    req = urllib.request.Request(f"{API}/{user}/content_publishing_limit?fields=quota_usage,config",
                                 headers={"Authorization": "Bearer " + os.environ["IG_ACCESS_TOKEN"]})
    for row in request(req).get("data", []):
        cfg = row.get("config") or {}
        print(f"Publishing quota: {row.get('quota_usage')} of {cfg.get('quota_total')} used in the last {cfg.get('quota_duration', 0) // 3600} hours")
    posts = recent(user)
    # same kind of post with the same caption = the same post sent twice
    groups = {}
    for item in posts:
        groups.setdefault((item.get("media_type"), " ".join((item.get("caption") or "").split())), []).append(item)
    print(f"Posts ({len(posts)} read, newest first). DUP marks a caption that is posted more than once:")
    for item in posts:
        lines = [x.strip() for x in (item.get("caption") or "").splitlines() if x.strip()]
        same = groups[(item.get("media_type"), " ".join((item.get("caption") or "").split()))]
        mark = f"DUP x{len(same)}" if len(same) > 1 else "      "
        print(f"  {mark}  {item.get('timestamp')}  {item.get('media_type')}  {item.get('permalink')}  {' / '.join(lines[:1] + lines[2:3])[:110]}")
    extra = sum(len(g) - 1 for g in groups.values())
    print(f"Duplicates: {extra} extra post(s) in {sum(len(g) > 1 for g in groups.values())} group(s)")


if __name__ == "__main__":
    main()
