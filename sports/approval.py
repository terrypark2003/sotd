# 사용자가 승인한 파일과 실제 게시할 파일이 같은지 승인 코드로 확인하는 모듈
"""
python3 sports/approval.py <kit_dir>   # prints the kit's approval code

The code is a fingerprint of the caption, images and video. A person approves one kit by giving its
code; change one word or one pixel and the code no longer matches, so no approval carries over.
"""
import hashlib
import os
import sys
from pathlib import Path


def code(kit):
    h = hashlib.sha256(Path(kit).name.encode())
    for p in sorted(Path(kit).iterdir()):
        if p.suffix in (".jpg", ".mp4") or p.name == "caption.txt":
            h.update(f"\0{p.name}\0{p.stat().st_size}\0".encode() + p.read_bytes())
    return h.hexdigest()[:12]


def require(kit):
    if os.environ.get("SOTD_APPROVED", "").strip() != code(kit):
        sys.exit("Not approved: SOTD_APPROVED does not match this kit. Nothing was posted.")


if __name__ == "__main__":
    print(code(sys.argv[1]))
