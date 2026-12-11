# Threads 장기 토큰을 60일 연장하고, 새 토큰을 저장소 시크릿 THREADS_ACCESS_TOKEN에 다시 쓰는 스크립트
"""
Usage (from the weekly workflow):
  THREADS_ACCESS_TOKEN=... GH_TOKEN=<PAT with Secrets write on this repo> GITHUB_REPOSITORY=owner/repo python3 sports/refresh_threads_token.py

A long-lived token can be refreshed once it is 24 hours old and before it expires; the old one keeps working.
Nothing here prints a token: errors show the HTTP code and the API's answer only.
"""
import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone


def main():
    if not os.environ.get("GH_TOKEN"):
        sys.exit("SECRETS_PAT is not set, so the refreshed token could not be saved. Nothing was changed.")
    q = urllib.parse.urlencode({"grant_type": "th_refresh_token", "access_token": os.environ["THREADS_ACCESS_TOKEN"]})
    try:
        with urllib.request.urlopen(f"https://graph.threads.net/refresh_access_token?{q}", timeout=60) as r:
            d = json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"Threads token refresh failed: HTTP {e.code} {e.read().decode(errors='replace')[:500]}")
    except urllib.error.URLError as e:
        sys.exit(f"Threads token refresh failed: {e.reason}")
    token = d.get("access_token")
    if not token:
        sys.exit(f"Threads token refresh returned no token (keys: {sorted(d)})")
    print(f"::add-mask::{token}")
    r = subprocess.run(["gh", "secret", "set", "THREADS_ACCESS_TOKEN", "--repo", os.environ["GITHUB_REPOSITORY"]], input=token, text=True, capture_output=True)
    if r.returncode:
        sys.exit(f"could not save the secret (the old token still works): {r.stderr.strip()[:300]}")
    until = datetime.now(timezone.utc) + timedelta(seconds=int(d.get("expires_in", 0)))
    print(f"✔ THREADS_ACCESS_TOKEN refreshed, valid until {until:%Y-%m-%d %H:%M} UTC")


if __name__ == "__main__":
    main()
