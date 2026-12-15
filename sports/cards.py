# 기록 예고 카드와 표지를 Hallmark "Manifesto" 테마(어두운 바탕·Anton 대문자·빨강 한 색)로 그리는 모듈
"""
Theme: Hallmark v2.0.0 · Manifesto (picked by the user from eight rendered samples, 2026-12-11).
Three sheets of the same theme take turns so the feed does not repeat: dark, bone (the dark sheet inverted) and red.
The cover leads with the day's best fact and its picture. Cards swap their "right now" row for a picture of the fact:
form tiles for a streak, a bar for a round number, two rungs of the ladder for an all-time list.
Rules kept from the theme: one accent hue, square edges, hairlines and one heavy bar, no shadow, no gradient,
display type always Anton in capitals, labels in Public Sans sentence case, pictures in full colour.
"""
import os
import re

from PIL import Image, ImageDraw, ImageFont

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
# the three sheets: same type and rules, different ground. `figure` is the colour of the giant number.
THEMES = {
    "dark": dict(bg=PAPER, ink=INK, ink2=INK_2, muted=MUTED, rule=RULE, figure=ACCENT),
    "bone": dict(bg=INK, ink=PAPER, ink2=(62, 55, 49), muted=(122, 113, 104), rule=(208, 201, 189), figure=FIELD),
    "red": dict(bg=FIELD, ink=FIELD_INK, ink2=FIELD_INK, muted=FIELD_INK, rule=FIELD_RULE, figure=PAPER),
}


def display(size):
    return ImageFont.truetype(os.path.join(FONTS, "Anton-Regular.ttf"), size)


def label(size, weight="Medium"):
    f = ImageFont.truetype(os.path.join(FONTS, "PublicSans.ttf"), size)
    f.set_variation_by_axes([WEIGHT[weight]])
    return f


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


def hero(im, d, t, f, picture, name_y, base, box, fig_max):
    """Name, then the giant figure and the picture standing on one heavy rule at `base`. Returns the phrase."""
    name, figure, phrase = split_headline(f["headline"])
    fn = fit(d, name.upper(), display, 150, W - 2 * M, 84)
    d.text((M, name_y), name.upper(), font=fn, fill=t["ink"], anchor="ls")
    left_w = W - 2 * M
    if picture:
        pic, is_head = picture
        pic = pic.copy()
        pic.thumbnail(box)
        im.paste(pic, (W - M - pic.width, base - pic.height - (0 if is_head else 36)), pic)
        left_w = W - 2 * M - pic.width - 40
    if figure:
        ff = fit(d, figure, display, fig_max, left_w, 200)
        d.text((M - 8, base - 14), figure, font=ff, fill=t["figure"], anchor="ls")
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
            d.text((M, y), ln, font=fs, fill=t["figure"], anchor="ls")
            y += size * 1.0
        phrase = ""
    d.rectangle((M, base, W - M, base + BAR), fill=t["ink"])
    return phrase


def num(text):
    m = re.search(r"\d[\d,]*", text or "")
    return int(m.group().replace(",", "")) if m else None


def fact_picture(f):
    """What to draw in place of the 'right now' row: ('form', 'WWDLW'), ('bar', now, target), ('ladder', rows) or None."""
    detail, ctx = f["detail"], f.get("context") or ""
    m = re.search(r"Last five: ([WDL]{5})", detail)
    if m:
        return "form", m.group(1)
    if f["kind"] == "alltime":
        a = re.search(r"from \w+ (.+?) \(([\d,]+)\) for (\d+\w\w) on", detail)
        b = re.search(r"([\d,]+) \w+ now, (\d+\w\w)", ctx.replace(" · ", ", "))
        if a and b:
            return "ladder", [(a.group(3), a.group(1), a.group(2), False), (b.group(2), split_headline(f["headline"])[0], b.group(1), True)]
    if f["kind"] == "round":
        now, target = num(ctx), num(detail)
        if now and target and now < target:
            return "bar", now, target
    return None


def fact_card(f, path, picture, league_name, theme="dark"):
    """`picture` is (RGBA image, is_headshot) or None."""
    t = THEMES[theme]
    im = Image.new("RGB", (W, H), t["bg"])
    d = ImageDraw.Draw(im)
    top_bar(d, league_name, (f.get("when") or "").title().replace(" Uk", " UK").replace(" Et", " ET").replace(" Pm", " PM").replace(" Am", " AM"), t["ink"])
    extra = fact_picture(f)
    ladder = extra and extra[0] == "ladder"
    base = 700 if extra else 760  # the fact's picture needs more room below than the row it replaces
    phrase = hero(im, d, t, f, picture, 270 if extra else 290, base, (440, 380 if extra else 420), 400 if extra else 480)

    y = base + 40
    if phrase:
        fp = fit(d, phrase.upper(), display, 124, W - 2 * M, 72)
        d.text((M, y + fp.size * 0.74), phrase.upper(), font=fp, fill=t["ink"], anchor="ls")
        y += fp.size * 0.74 + 34
    fb = label(42)
    detail = re.sub(r"\s*Last five: [WDL]{5}", "", f["detail"]).replace(" · ", ", ") if extra and extra[0] == "form" else f["detail"].replace(" · ", ", ")
    for ln in wrap(d, detail[:1].upper() + detail[1:], fb, W - 2 * M, 3) if detail else []:
        d.text((M, y + 40), ln, font=fb, fill=t["ink2"], anchor="ls")
        y += 56

    ctx = (f.get("context") or "").replace(" · ", ", ")
    rows = [(k, v) for k, v in (("Right now" if any(c.isdigit() for c in ctx) else "Watch", ctx), ("Game", f.get("game"))) if v]
    if extra:
        rows = rows[-1:] if f.get("game") else []
    tall = {"form": 196, "bar": 150, "ladder": 152, None: 0}[extra and extra[0]]
    y = H - 130 - 76 * len(rows) - tall
    d.rectangle((M, y, W - M, y + BAR), fill=t["ink"])
    if extra and extra[0] == "form":
        d.text((M, y + 52), "Last five", font=label(32), fill=t["muted"], anchor="ls")
        gap, tw = 12, (W - 2 * M - 4 * 12) // 5
        for i, c in enumerate(extra[1]):
            x = M + i * (tw + gap)
            box = (x, y + 76, x + tw, y + 176)
            if c == "W":
                d.rectangle(box, fill=t["figure"])
            elif c == "D":
                d.rectangle(box, outline=t["ink"], width=3)
            else:
                d.rectangle(box, fill=t["rule"])
            d.text((x + tw / 2, y + 126), c, font=display(64), fill=t["bg"] if c == "W" else t["ink"], anchor="mm")
    elif extra and extra[0] == "bar":
        _, now, target = extra
        d.text((M, y + 56), f"{now:,} now", font=label(36, "SemiBold"), fill=t["ink"], anchor="ls")
        d.text((W - M, y + 56), f"{target:,}", font=label(36, "SemiBold"), fill=t["figure"], anchor="rs")
        d.rectangle((M, y + 84, W - M, y + 124), fill=t["rule"])
        d.rectangle((M, y + 84, M + int((W - 2 * M) * now / target), y + 124), fill=t["figure"])
    elif ladder:
        for i, (rank, who, total, me) in enumerate(extra[1]):
            yy = y + 76 * i
            if i:
                d.rectangle((M, yy, W - M, yy + 1), fill=t["rule"])
            ink = t["figure"] if me else t["ink"]
            d.text((M, yy + 56), rank, font=label(36, "SemiBold"), fill=ink, anchor="ls")
            fw = fit(d, who.upper(), display, 48, W - 2 * M - 320, 30)
            d.text((M + 130, yy + 58), who.upper(), font=fw, fill=ink, anchor="ls")
            d.text((W - M, yy + 58), total, font=display(48), fill=ink, anchor="rs")
    y += tall
    for i, (k, v) in enumerate(rows):
        d.rectangle((M, y, W - M, y + (1 if i or extra else BAR)), fill=t["rule"] if i or extra else t["ink"])
        d.text((M, y + 52), k, font=label(32), fill=t["muted"], anchor="ls")
        fv = fit(d, v, lambda s: label(s, "SemiBold"), 36, W - 2 * M - 260, 24)
        d.text((W - M, y + 52), v, font=fv, fill=t["ink"], anchor="rs")
        y += 76
    d.rectangle((M, y, W - M, y + 1), fill=t["rule"])
    bottom_bar(d, t["ink"], t["muted"])
    im.save(path, quality=93)


def fact_cover(big, sub, lead, picture, more, corner, path, theme="red"):
    """The day's best fact as a poster. `big` is the date or 'THIS WEEKEND', `sub` the line under it, `more` how many other facts follow."""
    t = THEMES[theme]
    im = Image.new("RGB", (W, H), t["bg"])
    d = ImageDraw.Draw(im)
    top_bar(d, corner, "Record watch", t["ink"])
    d.text((M, 236), big, font=display(84), fill=t["figure"], anchor="ls")
    fs = fit(d, sub, label, 36, W - 2 * M - d.textlength(big, font=display(84)) - 40, 24)
    d.text((W - M, 236), sub, font=fs, fill=t["ink"], anchor="rs")
    base = 990
    phrase = hero(im, d, t, lead, picture, 420, base, (560, 520), 560)
    y = base + 40
    if phrase:
        fp = fit(d, phrase.upper(), display, 124, W - 2 * M, 72)
        d.text((M, y + fp.size * 0.74), phrase.upper(), font=fp, fill=t["ink"], anchor="ls")
    y = H - 130 - 76
    d.rectangle((M, y, W - M, y + 1), fill=t["rule"])
    d.text((M, y + 52), lead.get("game") or "", font=label(34, "SemiBold"), fill=t["ink"], anchor="ls")
    if more:
        d.text((W - M, y + 52), f"+ {more} more inside", font=label(34), fill=t["ink"], anchor="rs")
    d.rectangle((M, y + 76, W - M, y + 77), fill=t["rule"])
    bottom_bar(d, t["ink"], t["muted"])
    im.save(path, quality=93)
