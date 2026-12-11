# 기록 예고 카드와 표지를 Hallmark "Manifesto" 테마(어두운 바탕·Anton 대문자·빨강 한 색)로 그리는 모듈
"""
Theme: Hallmark v2.0.0 · Manifesto (picked by the user from eight rendered samples, 2026-12-11).
Cards use the dark sheet, the cover is the one red-inverted surface (red field, near-white type).
Rules kept from the theme: one accent hue, square edges, hairlines and one heavy bar, no shadow, no gradient,
display type always Anton in capitals, labels in Public Sans sentence case, pictures printed in the off-white ink.
"""
import os
import re

from PIL import Image, ImageDraw, ImageFont, ImageOps

from config import HANDLE, ROOT

W, H, M = 1080, 1350, 72
# tokens (the theme's oklch values converted to sRGB)
PAPER = (10, 7, 4)           # --color-paper        oklch(13% 0.01 60)
INK = (243, 238, 228)        # --color-ink          oklch(95% 0.014 85)
INK_2 = (207, 202, 194)      # --color-ink-2        oklch(84% 0.012 80)
MUTED = (147, 138, 130)      # --color-muted        oklch(64% 0.016 65)
RULE = (54, 47, 41)          # --color-rule         oklch(31% 0.014 60)
ACCENT = (245, 62, 54)       # --color-accent-text  oklch(64% 0.22 28), the red that reads on the dark sheet
FIELD = (219, 3, 16)         # --color-accent       oklch(56% 0.228 28), the cover's red field
FIELD_INK = (251, 250, 247)  # --color-accent-ink   oklch(98.5% 0.004 90)
FIELD_RULE = (232, 120, 112) # hairline on the red field
BAR = 10                     # --rule-bar (4px on a 430px-wide phone screen)
FONTS = os.path.join(ROOT, "assets", "fonts")
WEIGHT = {"Medium": 500, "SemiBold": 600}


def display(size):
    return ImageFont.truetype(os.path.join(FONTS, "Anton-Regular.ttf"), size)


def label(size, weight="Medium"):
    f = ImageFont.truetype(os.path.join(FONTS, "PublicSans.ttf"), size)
    f.set_variation_by_axes([WEIGHT[weight]])
    return f


def duotone(pic):
    """Print a picture in the off-white ink, as the theme asks: no colour photographs."""
    g = ImageOps.autocontrast(ImageOps.grayscale(pic.convert("RGB")), cutoff=1)
    out = ImageOps.colorize(g, PAPER, INK).convert("RGBA")
    out.putalpha(pic.getchannel("A"))
    return out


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
        pic = duotone(pic)
        pic.thumbnail((440, 420))
        im.paste(pic, (W - M - pic.width, base - pic.height - (0 if is_head else 36)), pic)
        left_w = W - 2 * M - pic.width - 40
    if figure:
        ff = fit(d, figure, display, 480, left_w, 200)
        d.text((M - 8, base - 14), figure, font=ff, fill=ACCENT, anchor="ls")
    else:  # no number in this fact: the statement itself is the figure
        size = 170
        while size > 80:
            fs = display(size)
            lines = wrap(d, phrase.upper(), fs, left_w, 9)
            if len(lines) * size * 1.0 <= 400 and all(d.textlength(x, font=fs) <= left_w for x in lines):
                break
            size -= 10
        y = base - 22 - (len(lines) - 1) * size * 1.0
        for ln in lines:
            d.text((M, y), ln, font=fs, fill=ACCENT, anchor="ls")
            y += size * 1.0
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
    """Red field. `big` is the date or 'THIS WEEKEND', `sub` the line under it, `rows` up to 5 headlines."""
    im = Image.new("RGB", (W, H), FIELD)
    d = ImageDraw.Draw(im)
    top_bar(d, corner, "Record watch", FIELD_INK)
    fbig = fit(d, big, display, 400, W - 2 * M, 160)
    d.text((M - 6, 176 + fbig.size * 0.868), big, font=fbig, fill=FIELD_INK, anchor="ls")
    rows = rows[:5]
    fs = display(96)
    sub_lines = wrap(d, sub.upper(), fs, W - 2 * M, 2)
    y = H - 130 - 84 * len(rows) - 102 * len(sub_lines) - 30  # the line sits on the list, the date owns the top
    for ln in sub_lines:
        d.text((M, y + 70), ln, font=fs, fill=FIELD_INK, anchor="ls")
        y += 102
    y = H - 130 - 84 * len(rows)
    for i, r in enumerate(rows):
        d.rectangle((M, y, W - M, y + (1 if i else BAR)), fill=FIELD_RULE if i else FIELD_INK)
        fr = label(40, "SemiBold")
        d.text((M, y + 58), wrap(d, r, fr, W - 2 * M, 1)[0], font=fr, fill=FIELD_INK, anchor="ls")
        y += 84
    d.rectangle((M, y, W - M, y + 1), fill=FIELD_RULE)
    bottom_bar(d, FIELD_INK, FIELD_INK)
    im.save(path, quality=93)
