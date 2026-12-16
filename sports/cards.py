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
    "bone": dict(bg=INK, ink=PAPER, ink2=(62, 55, 49), muted=(104, 96, 88), rule=(208, 201, 189), figure=FIELD),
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


def series(f):
    return "Streak" if f["kind"] == "streak" else "Stat"


def masthead(d, section, right, t):
    d.text((M, 104), "SOTD", font=display(80), fill=t["ink"], anchor="ls")
    d.polygon([(245, 105), (259, 105), (285, 36), (271, 36)], fill=t["figure"])
    d.text((307, 94), section + " of the Day", font=label(37, "SemiBold"), fill=t["ink"], anchor="ls")
    d.text((W - M, 94), right, font=fit(d, right, label, 34, 390, 22), fill=t["ink"], anchor="rs")
    d.rectangle((M, 124, W - M, 124 + BAR), fill=t["ink"])


def bottom_bar(d, ink, muted, right="Data: ESPN"):
    d.text((M, H - 60), HANDLE, font=label(34, "SemiBold"), fill=ink, anchor="ls")
    d.text((W - M, H - 60), right, font=label(34), fill=muted, anchor="rs")


def hairline(d, y, t):
    d.rectangle((M, y, W - M, y + 1), fill=t["rule"])


def ink_top(d, text, f):
    """How far the ink of `text` rises above its baseline."""
    return -d.textbbox((0, 0), text, font=f, anchor="ls")[1]


def num(text):
    m = re.search(r"\d[\d,]*", text or "")
    return int(m.group().replace(",", "")) if m else None


def parts(f):
    """(name, figure, phrase, detail) for a fact. A record that fell leads with the record, not with 'did it'."""
    name, figure, phrase = split_headline(f["headline"])
    detail = f["detail"]
    if f["kind"] == "achieved":
        m = re.match(r"^([\d,]+(?:st|nd|rd|th)?) (.+?)(?: · (.*))?$", detail)
        if m:
            figure, phrase, detail = m.group(1).upper(), m.group(2), m.group(3) or ""
    detail = re.sub(r"(?: · )?Last five: [WDL]{5}", "", detail).strip(" ·")
    return name, figure, phrase, detail.replace(" · ", ", ")


def fact_picture(f):
    """What to draw under the text: ('form', 'WWDLW'), ('cells', n, left), ('bar', now, target), ('ladder', rows) or None."""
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
            left = target - now
            if left <= 40:  # a bar to scale would look finished; count the last stretch one by one instead
                return "cells", 10 if left <= 5 else 20 if left <= 10 else 40, left, now, target
            if left / target >= 0.05:  # nearer than that a bar to scale looks finished, so the "right now" row stays
                return "bar", now, target
    return None


def hero(im, d, t, f, picture, top, base, box, fig_max, cover=False):
    """Name, then the giant figure and the picture standing on one heavy rule at `base`. Returns (phrase, detail)."""
    name, figure, phrase, detail = parts(f)
    name = name.upper()
    fn = fit(d, name, display, 150, W - 2 * M, 84)
    names = wrap(d, name, fn, W - 2 * M, 2)  # a name too long even at the floor takes two lines
    left_w = W - 2 * M
    pic_top = base
    if picture:
        pic, is_head = picture
        pic = pic.crop(pic.getbbox())  # ESPN pads its headshots; the padding must not steal the figure's room
        n = len(figure or "")
        pic.thumbnail((box[0] + 60, box[1]) if n == 1 else (box[0] - 100, box[1]) if n >= 3 else box)
        x = W - M - pic.width
        if not is_head and t["bg"] == FIELD:  # a badge sinks into the red field; stand it on a bone plate
            pad = 28
            pic.thumbnail((box[0] - 2 * pad - 60, box[1] - 2 * pad - 60))
            x = W - M - pic.width - pad
            d.rectangle((x - pad, base - pic.height - 2 * pad, W - M, base), fill=INK)
            im.paste(pic, (x, base - pic.height - pad), pic)
            x, pic_top = x - pad, base - pic.height - 2 * pad
        else:
            im.paste(pic, (x, base - pic.height), pic)
            pic_top = base - pic.height
        left_w = x - M - 40
    cap = ink_top(d, "H", fn)
    name_base = top + cap + (len(names) - 1) * int(fn.size * 1.02)  # baseline of the last name line
    room = base - 14 - name_base - 36  # height left for the figure
    fig_top = base
    if figure:
        size = fig_max
        while size > 160 and (d.textlength(figure, font=display(size)) > left_w or ink_top(d, figure, display(size)) > room):
            size -= 4
        ff = display(size)
        d.text((M - 8, base - 14), figure, font=ff, fill=t["figure"], anchor="ls")
        fig_top = base - 14 - ink_top(d, figure, ff)
        if not picture and f["kind"] == "streak" and "going for" in f["headline"] and figure.isdigit():
            count = int(figure)
            if 3 <= count <= 8 and fig_top < base - 165:
                x = W - M - 448
                d.text((x, base - 112), "WIN STREAK", font=label(30, "SemiBold"), fill=t["ink2"], anchor="ls")
                step = 456 // count
                for i in range(count):
                    box = (x + step*i, base - 86, x + step*(i+1) - 8, base - 32)
                    d.rectangle(box, fill=t["figure"] if i < count - 1 else None, outline=t["figure"], width=4)
        if not picture and f["kind"] == "alltime" and f["detail"].startswith("from tying"):
            ladder = fact_picture(f)
            if ladder and fig_top < base - 250 and d.textlength(figure, font=ff) < 490:
                target, current = ladder[1]
                x = W - M - 350
                if cover:
                    for i, (title, value) in enumerate((("NOW", current[2]), ("TO TIE", target[2]))):
                        y = base - 244 + 118 * i
                        d.rectangle((x, y, W - M, y + 2), fill=t["rule"])
                        d.text((x, y + 72), title, font=label(28, "SemiBold"), fill=t["ink2"], anchor="ls")
                        d.text((W - M, y + 80), value, font=display(68), fill=t["ink"], anchor="rs")
                else:
                    d.text((W - M, base - 166), "TO TIE FOR", font=label(32, "SemiBold"), fill=t["ink2"], anchor="rs")
                    d.text((W - M, base - 24), target[0].upper(), font=display(138), fill=t["ink"], anchor="rs")
    else:  # no number in this fact: the statement itself is the figure
        text = phrase.upper()
        size = min(400, int(room / 0.85))
        while size > 170 and d.textlength(text, font=display(size)) > left_w:
            size -= 10
        fs = display(size)
        lines = [text]
        if d.textlength(text, font=fs) > left_w:
            while size > 80:
                fs = display(size)
                lines = wrap(d, text, fs, left_w, 9)
                if len(lines) * size <= min(400, room) and all(d.textlength(x, font=fs) <= left_w for x in lines):
                    break
                size -= 10
        y = base - 22 - (len(lines) - 1) * size
        fig_top = y - ink_top(d, lines[0], fs)
        for ln in lines:
            d.text((M, y), ln, font=fs, fill=t["figure"], anchor="ls")
            y += size
        phrase = ""
    # the name sits on what is below it, so a short figure does not leave a hole under the name
    widest = max(d.textlength(x, font=fn) for x in names)
    floor = fig_top - 44 if widest <= left_w else min(fig_top, pic_top) - 44
    y = max(name_base, floor) - (len(names) - 1) * int(fn.size * 1.02)
    for ln in names:
        d.text((M, y), ln, font=fn, fill=t["ink"], anchor="ls")
        y += int(fn.size * 1.02)
    d.rectangle((M, base, W - M, base + BAR), fill=t["ink"])
    return phrase, detail


def phrase_block(d, t, phrase, y, size):
    """The Anton line under the heavy rule; two lines when one cannot hold it. Returns the y below it."""
    if not phrase:
        return y
    text = phrase.upper()
    fp = fit(d, text, display, size, W - 2 * M, 72)
    for ln in wrap(d, text, fp, W - 2 * M, 2):
        d.text((M, y + ink_top(d, "H", fp)), ln, font=fp, fill=t["ink"], anchor="ls")
        y += int(fp.size * 1.0)
    return y + 10


def fact_card(f, path, picture, league_name, theme="dark", pos="", last=False):
    """`picture` is (RGBA image, is_headshot) or None. `pos` is the slide's place in the post, e.g. '2/5'."""
    t = THEMES[theme]
    im = Image.new("RGB", (W, H), t["bg"])
    d = ImageDraw.Draw(im)
    masthead(d, series(f), f"{league_name}  /  {pos}" if pos else league_name, t)
    extra = fact_picture(f)
    kind = extra and extra[0]
    base = 700 if extra else 760  # the fact's picture needs more room below than the row it replaces
    phrase, detail = hero(im, d, t, f, picture, 166, base, (440, 380 if extra else 420), 400 if extra else 480)
    if kind == "ladder":  # the rungs say who and how many; the line above only names the list
        m = re.search(r"on the (.+ list)", detail)
        detail = m.group(1).removesuffix(" list") if m else detail

    ctx = (f.get("context") or "").replace(" · ", ", ")
    when = (f.get("when") or "").title().replace(" Uk", " UK").replace(" Et", " ET").replace(" Pm", " PM").replace(" Am", " AM")
    rows = []
    if not extra and any(c.isdigit() for c in ctx):
        rows.append(("Right now", ctx))
    if f.get("game"):
        rows.append((f["game"], "" if when == "Done" else when))
    tall = {"form": 196, "cells": 150, "bar": 150, "ladder": 172, None: 0}[kind]
    block = H - 130 - 76 * len(rows) - tall

    y = phrase_block(d, t, phrase, base + 40, 124)
    fb = label(42)
    lines = int((block - 20 - y) // 56)  # never let the sentence run into the rule below it
    for ln in wrap(d, detail[:1].upper() + detail[1:], fb, W - 2 * M, min(3, lines)) if detail and lines > 0 else []:
        d.text((M, y + 40), ln, font=fb, fill=t["ink2"], anchor="ls")
        y += 56

    y = block
    if extra or rows:
        d.rectangle((M, y, W - M, y + BAR), fill=t["ink"])
    if kind == "form":
        d.text((M, y + 52), "Last five, then this one", font=label(34), fill=t["muted"], anchor="ls")
        gap, tw = 12, (W - 2 * M - 5 * 12) // 6
        for i, c in enumerate(extra[1] + "?"):
            x = M + i * (tw + gap)
            box = (x, y + 76, x + tw, y + 176)
            if c == "W":
                d.rectangle(box, fill=t["figure"])
            elif c == "L":
                d.rectangle(box, fill=t["rule"])
            else:
                d.rectangle(box, outline=t["figure"] if c == "?" else t["ink"], width=6 if c == "?" else 3)
            d.text((x + tw / 2, y + 126), c, font=display(64), fill=t["bg"] if c == "W" else t["figure"] if c == "?" else t["ink"], anchor="mm")
    elif kind in ("cells", "bar"):
        now, target = extra[-2], extra[-1]
        d.text((M, y + 56), f"{now:,} now", font=label(36, "SemiBold"), fill=t["ink"], anchor="ls")
        d.text((W - M, y + 56), f"{target:,}", font=label(36, "SemiBold"), fill=t["figure"], anchor="rs")
        if kind == "cells":
            n, left = extra[1], extra[2]
            gap = 6
            cw = (W - 2 * M - (n - 1) * gap) / n
            for i in range(n):
                x = M + i * (cw + gap)
                if i < n - left:
                    d.rectangle((x, y + 84, x + cw, y + 124), fill=t["figure"])
                else:
                    d.rectangle((x, y + 84, x + cw, y + 124), outline=t["ink"], width=3)
        else:
            d.rectangle((M, y + 84, W - M, y + 124), outline=t["ink"], width=3)
            d.rectangle((M, y + 84, M + int((W - 2 * M) * now / target), y + 124), fill=t["figure"])
    elif kind == "ladder":
        # Compare the current total on the left with the next player on the right.
        width = (W - 2 * M - 64) // 2
        d.rectangle((W // 2 - 1, y + 24, W // 2 + 1, y + tall - 22), fill=t["rule"])
        for rank, who, total, me in extra[1]:
            x = M if me else W // 2 + 32
            ink = t["figure"] if me else t["ink"]
            title = f"{rank.upper()}  /  {who.upper()}"
            d.text((x, y + 55), title, font=fit(d, title, label, 30, width, 18), fill=t["ink2"], anchor="ls")
            d.text((x, y + 148), total, font=display(88), fill=ink, anchor="ls")
    y += tall
    for i, (k, v) in enumerate(rows):
        if i or extra:
            hairline(d, y, t)
        game = i == len(rows) - 1 and f.get("game")  # the game and its time read as one line
        fv = fit(d, v, lambda s: label(s, "SemiBold" if not game else "Medium"), 36, W - 2 * M - 260, 24)
        d.text((W - M, y + 52), v, font=fv, fill=t["ink"], anchor="rs")
        fk = fit(d, k, lambda s: label(s, "SemiBold"), 36, W - 2 * M - d.textlength(v, font=fv) - 40, 24) if game else label(34)
        d.text((M, y + 52), k, font=fk, fill=t["ink"] if game else t["muted"], anchor="ls")
        y += 76
    hairline(d, y, t)
    if last:
        bottom_bar(d, t["ink"], t["ink"], "Follow for the next one" if f["kind"] == "achieved" else "Follow to see which fell")
    else:
        bottom_bar(d, t["ink"], t["muted"])
    im.save(path, quality=93)


def fact_cover(big, lead, picture, more, corner, path, theme="red"):
    """The day's best fact as a poster. `big` is the date, 'THIS WEEKEND' or 'CALLED IT'; `more` how many other facts follow."""
    t = THEMES[theme]
    im = Image.new("RGB", (W, H), t["bg"])
    d = ImageDraw.Draw(im)
    masthead(d, series(lead), corner, t)
    d.text((M, 236), big, font=display(84), fill=t["figure"], anchor="ls")
    base = 900
    phrase, detail = hero(im, d, t, lead, picture, 290, base, (560, 500), 500, cover=True)
    y = phrase_block(d, t, phrase, base + 40, 104)
    detail = re.sub(r" on the .+ list$", " all-time", detail)  # one line on the cover; the card names the list
    row = H - 130 - 76
    fb = label(34)
    lines = int((row - 12 - y) // 44)
    for ln in wrap(d, detail[:1].upper() + detail[1:], fb, W - 2 * M, min(2, lines)) if detail and lines > 0 else []:  # what the number is away from
        d.text((M, y + 34), ln, font=fb, fill=t["ink2"], anchor="ls")
        y += 44
    hairline(d, row, t)
    right = W - M
    if more or lead.get("game"):
        cue = f"{more} more inside" if more else "Swipe for details"
        d.rectangle((right - 44, row + 38, right - 8, row + 42), fill=t["ink"])
        d.polygon([(right - 14, row + 28), (right, row + 40), (right - 14, row + 52)], fill=t["ink"])
        d.text((right - 60, row + 52), cue, font=label(36, "SemiBold"), fill=t["ink"], anchor="rs")
        right -= 60 + d.textlength(cue, font=label(36, "SemiBold")) + 40
    game = lead.get("game") or (lead.get("context") if lead["kind"] == "achieved" else "") or ""
    d.text((M, row + 52), game, font=fit(d, game, label, 36, right - M, 24), fill=t["ink"], anchor="ls")
    hairline(d, row + 76, t)
    bottom_bar(d, t["ink"], t["muted"])
    im.save(path, quality=93)
