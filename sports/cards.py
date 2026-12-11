# 기록 예고 카드와 표지를 Hallmark "Piste" 테마(눈빛 종이·굵은 컨덴스드 대문자·코발트 한 색)로 그리는 모듈
"""
Theme: Hallmark v2.0.0 · Piste (dealt 3/3, seed instagram-carousel-cards-sports-b357·36ac4afc·2026-12-11·r0).
Cards use the `snow` ground, the cover uses `blue-run` (the cobalt field under white ink).
Rules kept from the theme: one accent hue, square edges, ruled never boxed, no shadow, no gradient,
display type always Barlow Condensed 800 in capitals, labels in Barlow sentence case.
"""
import os
import re

from PIL import Image, ImageDraw, ImageFont

from config import HANDLE, ROOT

W, H, M = 1080, 1350, 72
# tokens (the theme's oklch values converted to sRGB)
PAPER = (248, 250, 254)      # --color-paper   oklch(98.5% 0.005 260)
INK = (10, 13, 18)           # --color-ink     oklch(16% 0.012 260)
INK_2 = (42, 46, 53)         # --color-ink-2   oklch(30% 0.014 260)
MUTED = (88, 94, 103)        # --color-muted   oklch(48% 0.016 260)
RULE = (212, 216, 222)       # --color-rule    oklch(88% 0.01 260)
COBALT = (31, 80, 245)       # --color-accent  oklch(52% 0.25 265)
COBALT_RULE = (98, 132, 248) # hairline on the cobalt field (paper at 30%)
BAR = 5                      # --rule-bar (2px on a 430px-wide phone screen)
FONTS = os.path.join(ROOT, "assets", "fonts")


def face(name, size):
    return ImageFont.truetype(os.path.join(FONTS, name), size)


def display(size):
    return face("BarlowCondensed-ExtraBold.ttf", size)


def label(size, weight="Medium"):
    return face(f"Barlow-{weight}.ttf", size)


def fit(draw, text, make, size, width, floor):
    """Largest font from `size` down to `floor` that sets `text` within `width` on one line."""
    while size > floor and draw.textlength(text, font=make(size)) > width:
        size -= 4
    return make(size)


def wrap(draw, text, f, width, max_lines):
    lines, line = [], ""
    for word in text.split(" "):
        test = f"{line} {word}".strip()
        if draw.textlength(test, font=f) <= width or not line:
            line = test
        else:
            lines.append(line)
            line = word
    lines.append(line)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        while draw.textlength(lines[-1] + "…", font=f) > width and " " in lines[-1]:
            lines[-1] = lines[-1].rsplit(" ", 1)[0]
        lines[-1] += "…"
    return lines


def split_headline(headline):
    """'Erling Haaland is 1 goal away' → (name, figure, phrase). figure is None when there is no number."""
    m = re.match(r"^(.+?)(?: is|:| going for) ([\d,]+%?) (.+)$", headline)
    if m:
        phrase = m.group(3)
        if " going for " in headline:
            phrase += " in sight"
        return m.group(1), m.group(2), phrase
    m = re.match(r"^(.+?)(?: is |: )(.+)$", headline) or re.match(r"^(.+?) ((?:go|can|did) .+)$", headline)
    return (m.group(1), None, m.group(2)) if m else (headline, None, "")


def top_bar(d, left, right, ink):
    d.text((M, 100), left, font=label(38, "SemiBold"), fill=ink, anchor="ls")
    d.text((W - M, 100), right, font=label(38), fill=ink, anchor="rs")
    d.rectangle((M, 124, W - M, 124 + BAR), fill=ink)


def bottom_bar(d, ink, muted):
    d.text((M, H - 60), HANDLE, font=label(32, "SemiBold"), fill=ink, anchor="ls")
    d.text((W - M, H - 60), "Data: ESPN", font=label(32), fill=muted, anchor="rs")


def fact_card(f, path, picture, league_name):
    """`picture` is (RGBA image, is_headshot) or None."""
    im = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(im)
    top_bar(d, league_name, (f.get("when") or "").title().replace(" Uk", " UK").replace(" Et", " ET").replace(" Pm", " PM").replace(" Am", " AM"), INK)
    name, figure, phrase = split_headline(f["headline"])
    fn = fit(d, name.upper(), display, 150, W - 2 * M, 84)
    d.text((M, 290), name.upper(), font=fn, fill=INK, anchor="ls")

    base = 760  # the figure and the picture both stand on this rule, like a lift board
    left_w = W - 2 * M
    if picture:
        pic, is_head = picture
        pic = pic.copy()
        pic.thumbnail((440, 420))
        im.paste(pic, (W - M - pic.width, base - pic.height - (0 if is_head else 36)), pic)
        left_w = W - 2 * M - pic.width - 40
    if figure:
        ff = fit(d, figure, display, 560, left_w, 200)
        d.text((M - 8, base - 14), figure, font=ff, fill=COBALT, anchor="ls")
    else:  # no number in this fact: the statement itself is the figure
        size = 190
        while size > 80:
            fs = display(size)
            lines = wrap(d, phrase.upper(), fs, left_w, 9)
            if len(lines) * size * 0.92 <= 400 and all(d.textlength(x, font=fs) <= left_w for x in lines):
                break
            size -= 10
        y = base - 22 - (len(lines) - 1) * size * 0.92
        for ln in lines:
            d.text((M, y), ln, font=fs, fill=COBALT, anchor="ls")
            y += size * 0.92
    d.rectangle((M, base, W - M, base + BAR), fill=INK)

    y = base + 40
    if figure:
        fp = fit(d, phrase.upper(), display, 124, W - 2 * M, 72)
        d.text((M, y + fp.size * 0.74), phrase.upper(), font=fp, fill=INK, anchor="ls")
        y += fp.size * 0.74 + 34
    fb = label(42)
    detail = f["detail"].replace(" · ", ", ")
    for ln in wrap(d, detail[0].upper() + detail[1:], fb, W - 2 * M, 3):
        d.text((M, y + 40), ln, font=fb, fill=INK_2, anchor="ls")
        y += 56

    ctx = (f.get("context") or "").replace(" · ", ", ")
    rows = [(k, v) for k, v in (("Right now" if any(c.isdigit() for c in ctx) else "Watch", ctx), ("Game", f.get("game"))) if v]
    y = H - 130 - 76 * len(rows)
    for i, (k, v) in enumerate(rows):
        d.rectangle((M, y, W - M, y + (1 if i else BAR)), fill=RULE if i else INK)
        d.text((M, y + 52), k, font=label(32), fill=MUTED, anchor="ls")
        fv = fit(d, v, lambda s: label(s, "SemiBold"), 36, W - 2 * M - 260, 24)
        d.text((W - M, y + 52), v, font=fv, fill=INK, anchor="rs")
        y += 76
    d.rectangle((M, y, W - M, y + 1), fill=RULE)
    bottom_bar(d, INK, MUTED)
    im.save(path, quality=93)


def fact_cover(big, sub, rows, corner, path):
    """Cobalt field. `big` is the date or 'THIS WEEKEND', `sub` the line under it, `rows` up to 5 headlines."""
    im = Image.new("RGB", (W, H), COBALT)
    d = ImageDraw.Draw(im)
    top_bar(d, corner, "Record watch", PAPER)
    fbig = fit(d, big, display, 420, W - 2 * M, 160)
    d.text((M - 6, 160 + fbig.size * 0.80), big, font=fbig, fill=PAPER, anchor="ls")
    rows = rows[:5]
    fs = display(96)
    sub_lines = wrap(d, sub.upper(), fs, W - 2 * M, 2)
    y = H - 130 - 84 * len(rows) - 92 * len(sub_lines) - 30  # the line sits on the list, the date owns the top
    for ln in sub_lines:
        d.text((M, y + 70), ln, font=fs, fill=PAPER, anchor="ls")
        y += 92
    y = H - 130 - 84 * len(rows)
    for i, r in enumerate(rows):
        d.rectangle((M, y, W - M, y + (1 if i else BAR)), fill=COBALT_RULE if i else PAPER)
        fr = label(40, "SemiBold")
        d.text((M, y + 58), wrap(d, r, fr, W - 2 * M, 1)[0], font=fr, fill=PAPER, anchor="ls")
        y += 84
    d.rectangle((M, y, W - M, y + 1), fill=COBALT_RULE)
    bottom_bar(d, PAPER, PAPER)
    im.save(path, quality=93)
