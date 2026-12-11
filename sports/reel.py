# 키트의 표지와 카드 몇 장을 세로 영상(1080x1920, 소리 없는 mp4)으로 이어 붙여 릴스용 reel.mp4를 만드는 스크립트
"""
Usage: python3 sports/reel.py <kit_dir>   → <kit_dir>/reel.mp4

Each card sits on a 9:16 sheet in its own ground colour and the next one wipes up over it, the
one motion the Manifesto theme allows. Needs ffmpeg on PATH.
"""
import os
import subprocess
import sys
import tempfile

from PIL import Image

SLIDES, HOLD, WIPE = 5, 2.6, 0.4  # cover + 4 cards, seconds each card is shown, seconds per wipe


def main():
    kit = sys.argv[1]
    slides = sorted(f for f in os.listdir(kit) if f.endswith(".jpg"))[:SLIDES]
    if len(slides) < 2:
        sys.exit("need a cover and at least one card")
    with tempfile.TemporaryDirectory() as tmp:
        cmd = ["ffmpeg", "-y", "-loglevel", "error"]
        for i, f in enumerate(slides):
            card = Image.open(os.path.join(kit, f)).convert("RGB")
            sheet = Image.new("RGB", (1080, 1920), card.getpixel((4, 4)))
            sheet.paste(card, (0, (1920 - card.height) // 2))
            p = os.path.join(tmp, f"{i}.png")
            sheet.save(p)
            cmd += ["-loop", "1", "-t", str(HOLD + WIPE), "-i", p]
        total = len(slides) * HOLD + WIPE
        cmd += ["-f", "lavfi", "-t", str(total), "-i", "anullsrc=r=44100:cl=stereo"]  # a silent track: some players reject video-only files
        chain, last = [], "0:v"
        for i in range(1, len(slides)):
            chain.append(f"[{last}][{i}:v]xfade=transition=wipeup:duration={WIPE}:offset={i * HOLD}[v{i}]")
            last = f"v{i}"
        cmd += ["-filter_complex", ";".join(chain), "-map", f"[{last}]", "-map", f"{len(slides)}:a", "-r", "30", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                "-crf", "26", "-c:a", "aac", "-b:a", "64k", "-movflags", "+faststart", "-shortest", os.path.join(kit, "reel.mp4")]
        subprocess.run(cmd, check=True)
    print("✔ reel", os.path.join(kit, "reel.mp4"))


if __name__ == "__main__":
    main()
