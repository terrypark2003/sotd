# games.json → 4:5 카드 이미지(표지·스코어보드·경기 카드)와 caption.txt 를 만드는 모듈
import io
import json
import os
from datetime import datetime
import urllib.request

from PIL import Image, ImageDraw, ImageFont

from config import ACCENT, BG, FONT_BOLD, FONT_SEMI, HANDLE, INK, KST, LEAGUES, LIVE_RED, MAX_SLIDES, MUTED, PANEL, ROOT
from facts import build_facts, kst, polish, when_label
from polymarket import game_odds
import cards

W, H = 1080, 1350
LEAGUE = {l["id"]: l for l in LEAGUES}
HANDLES = json.load(open(os.path.join(ROOT, "sports", "data", "handles.json")))
WEEKDAY = "월화수목금토일"


def font(path, size):
    return ImageFont.truetype(path, size)


def wrap(draw, text, f, width, max_lines=2):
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


def chip(draw, xy, text, f, fill, color):
    x, y = xy
    w = draw.textlength(text, font=f) + 44
    draw.rounded_rectangle((x, y, x + w, y + f.size + 24), radius=14, fill=fill)
    draw.text((x + 22, y + 10), text, font=f, fill=color)
    return w


def logo(url, cache_dir, size):
    """Team logo as RGBA, cached; None if it cannot be fetched."""
    if not url:
        return None
    os.makedirs(cache_dir, exist_ok=True)
    path = os.path.join(cache_dir, url.rsplit("/", 1)[-1])
    try:
        if not os.path.exists(path):
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                open(path, "wb").write(r.read())
        im = Image.open(path).convert("RGBA")
        im.thumbnail((size, size), Image.LANCZOS)
        return im
    except Exception as e:
        print(f"  ! logo {url}: {e}")
        return None


def footer(draw, f):
    draw.text((60, H - 80), HANDLE, font=f, fill=MUTED)
    draw.text((W - 60 - draw.textlength("DATA: ESPN", font=f), H - 80), "DATA: ESPN", font=f, fill=MUTED)


def team_block(im, draw, team, cx, cache_dir, is_pre):
    lg = logo(team.get("logo"), cache_dir, 220)
    if lg:
        im.paste(lg, (cx - lg.width // 2, 300 - lg.height // 2), lg)
    f = font(FONT_BOLD, 40)
    name = team["short"] or team["name"]
    while draw.textlength(name, font=f) > 400 and f.size > 28:
        f = font(FONT_BOLD, f.size - 2)
    draw.text((cx - draw.textlength(name, font=f) / 2, 440), name, font=f, fill=INK)
    rec = team.get("record")
    if rec:
        fs = font(FONT_SEMI, 28)
        draw.text((cx - draw.textlength(rec, font=fs) / 2, 496), rec, font=fs, fill=MUTED)


def game_card(g, facts, now, path, cache_dir):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    lg = LEAGUE[g["league"]]
    is_pre = g["state"] == "pre"
    chip(d, (60, 60), lg["name"], font(FONT_BOLD, 30), ACCENT, BG)
    status = f"{when_label(g['start_utc'], now)} KST" if is_pre else ("연장" if "OT" in (g["status"] or "") else "종료")
    fs = font(FONT_BOLD, 30)
    chip(d, (W - 60 - d.textlength(status, font=fs) - 44, 60), status, fs, PANEL, LIVE_RED if is_pre else MUTED)

    team_block(im, d, g["home"], 250, cache_dir, is_pre)
    team_block(im, d, g["away"], W - 250, cache_dir, is_pre)
    if is_pre:
        f = font(FONT_BOLD, 96)
        d.text((W / 2 - d.textlength("VS", font=f) / 2, 250), "VS", font=f, fill=MUTED)
    else:
        f = font(FONT_BOLD, 150)
        score = f"{g['home']['score']} : {g['away']['score']}"
        while d.textlength(score, font=f) > 300:
            f = font(FONT_BOLD, f.size - 8)
        d.text((W / 2 - d.textlength(score, font=f) / 2, 300 - f.size / 2 - 10), score, font=f, fill=INK)
    fh = font(FONT_SEMI, 26)
    d.text((W / 2 - d.textlength("HOME", font=fh) / 2 - 290, 560), "HOME", font=fh, fill=MUTED)
    d.text((W / 2 - d.textlength("AWAY", font=fh) / 2 + 290, 560), "AWAY", font=fh, fill=MUTED)

    d.rounded_rectangle((60, 640, W - 60, H - 130), radius=36, fill=PANEL)
    label = "경기 포인트" if is_pre else "흥미로운 사실"
    d.text((110, 680), label, font=font(FONT_BOLD, 30), fill=ACCENT)
    ff, y = font(FONT_SEMI, 36), 745
    for i, fact in enumerate(facts[:4]):
        lines = wrap(d, fact, ff, W - 60 - 110 - 70, max_lines=3 if i == 0 else 2)
        d.ellipse((108, y + 16, 124, y + 32), fill=ACCENT)
        for ln in lines:
            d.text((150, y), ln, font=ff, fill=INK)
            y += 48
        y += 22
        if y > H - 130 - 90:
            break
    footer(d, font(FONT_SEMI, 26))
    im.save(path, quality=92)


def cover(now, results, previews, featured, featured_fact, path):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    t = now.astimezone(KST)
    d.text((60, 90), "TODAY'S GAMES", font=font(FONT_BOLD, 34), fill=ACCENT)
    d.text((60, 140), f"{t.month}.{t.day}", font=font(FONT_BOLD, 190), fill=INK)
    d.text((60, 360), f"{t.month}월 {t.day}일 {WEEKDAY[t.weekday()]}요일  ·  오늘의 경기", font=font(FONT_BOLD, 50), fill=INK)

    counts = {}
    for g in results:
        counts[g["league"]] = counts.get(g["league"], 0) + 1
    x, y, fc = 60, 460, font(FONT_BOLD, 32)
    for lid, c in counts.items():
        text = f"{LEAGUE[lid]['name']} {c}경기"
        w = d.textlength(text, font=fc) + 44
        if x + w > W - 60:
            x, y = 60, y + 80
        chip(d, (x, y), text, fc, PANEL, INK)
        x += w + 16
    if previews:
        text = f"프리뷰 {len(previews)}경기"
        w = d.textlength(text, font=fc) + 44
        if x + w > W - 60:
            x, y = 60, y + 80
        chip(d, (x, y), text, fc, PANEL, LIVE_RED)

    if featured:
        d.rounded_rectangle((60, 700, W - 60, H - 130), radius=36, fill=PANEL)
        d.text((110, 745), "HIGHLIGHT", font=font(FONT_BOLD, 30), fill=ACCENT)
        f = font(FONT_BOLD, 60)
        head = f"{featured['home']['short']} {featured['home']['score']} : {featured['away']['score']} {featured['away']['short']}"
        while d.textlength(head, font=f) > W - 220 and f.size > 36:
            f = font(FONT_BOLD, f.size - 4)
        d.text((110, 800), head, font=f, fill=INK)
        yy, ff = 800 + f.size + 40, font(FONT_SEMI, 38)
        for ln in wrap(d, featured_fact or "", ff, W - 220, max_lines=3):
            d.text((110, yy), ln, font=ff, fill=INK)
            yy += 52
        d.text((110, H - 230), "다음 장에서 전체 결과와 경기별 포인트 →", font=font(FONT_SEMI, 30), fill=MUTED)
    footer(d, font(FONT_SEMI, 26))
    im.save(path, quality=92)


def scoreboard(results, path):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    d.text((60, 70), "결과 한눈에", font=font(FONT_BOLD, 64), fill=INK)
    y, fl, fr, fsc = 190, font(FONT_BOLD, 30), font(FONT_SEMI, 34), font(FONT_BOLD, 36)
    for lg in LEAGUES:
        rows = [g for g in results if g["league"] == lg["id"]]
        if not rows:
            continue
        if y > H - 200:
            d.text((60, y), f"… 외 {len(rows)}경기는 캡션에", font=fr, fill=MUTED)
            break
        d.text((60, y), lg["name"], font=fl, fill=ACCENT)
        y += 48
        half = max(d.textlength(f"{g['home']['score']} : {g['away']['score']}", font=fsc) for g in rows) / 2 + 30
        for g in rows:
            if y > H - 160:
                break
            home, away = g["home"]["short"], g["away"]["short"]
            d.text((W / 2 - half - d.textlength(home, font=fr), y), home, font=fr, fill=INK if g["home"]["winner"] else MUTED)
            sc = f"{g['home']['score']} : {g['away']['score']}"
            d.text((W / 2 - d.textlength(sc, font=fsc) / 2, y - 2), sc, font=fsc, fill=INK)
            d.text((W / 2 + half, y), away, font=fr, fill=INK if g["away"]["winner"] else MUTED)
            y += 50
        y += 26
    footer(d, font(FONT_SEMI, 26))
    im.save(path, quality=92)


def pick_results(results, scored, slots):
    """Round-robin across leagues, best interest first, so every league gets a card before any gets two."""
    by_league = {}
    for g in sorted(results, key=lambda g: -scored[g["id"]]["interest"]):
        by_league.setdefault(g["league"], []).append(g)
    order = [l["id"] for l in LEAGUES if l["id"] in by_league]
    picked = []
    while len(picked) < slots and any(by_league.values()):
        for lid in order:
            if by_league[lid] and len(picked) < slots:
                picked.append(by_league[lid].pop(0))
    return picked


def caption(now, results, previews, scored, extra_results):
    t = now.astimezone(KST)
    out = [f"🏟️ 오늘의 경기 | {t.month}월 {t.day}일 ({WEEKDAY[t.weekday()]})", ""]
    top = sorted(results, key=lambda g: -scored[g["id"]]["interest"])[:3]
    if top:
        out.append("🔥 오늘의 하이라이트")
        for g in top:
            out.append(f"{g['home']['short']} {g['home']['score']}-{g['away']['score']} {g['away']['short']} — {scored[g['id']]['highlight']}")
        out.append("")
    for lg in LEAGUES:
        rows = [g for g in results if g["league"] == lg["id"]]
        if rows:
            out.append(f"{lg['emoji']} {lg['name']}")
            out += [f"{g['home']['short']} {g['home']['score']}-{g['away']['score']} {g['away']['short']}" for g in rows]
            out.append("")
    if previews:
        out.append("🔜 다가오는 경기 (KST)")
        for g in previews:
            out.append(f"{LEAGUE[g['league']]['short']} · {g['home']['short']} vs {g['away']['short']} · {when_label(g['start_utc'], now)}")
        out.append("")
    tags = ["#오늘의경기", "#스포츠", "#해외축구", "#경기결과"]
    for lg in LEAGUES:
        if any(g["league"] == lg["id"] for g in results + previews):
            tags += lg["tags"]
    out.append(" ".join(dict.fromkeys(tags)))
    text = "\n".join(out)
    return text[:2190] + "…" if len(text) > 2200 else text


def build_kit(data, now, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    cache_dir = os.path.join(os.path.dirname(out_dir.rstrip("/")), "logos")
    results, previews = data["results"], data["previews"]
    scored = {}
    for g in results + previews:
        f = build_facts(g, now)
        f["facts"] = polish(g, f["facts"])
        scored[g["id"]] = f

    n_prev = min(2, len(previews))
    slots = MAX_SLIDES - 1 - n_prev
    use_scoreboard = len(results) > slots
    if use_scoreboard:
        slots -= 1
    chosen = pick_results(results, scored, slots)
    featured = max(chosen, key=lambda g: scored[g["id"]]["interest"]) if chosen else None
    featured_fact = scored[featured["id"]]["highlight"] if featured else None

    slides = []
    p = os.path.join(out_dir, "01-cover.jpg")
    cover(now, results, previews, featured, featured_fact, p)
    slides.append(p)
    if use_scoreboard:
        p = os.path.join(out_dir, "02-scoreboard.jpg")
        scoreboard(results, p)
        slides.append(p)
    for g in chosen + previews[:n_prev]:
        p = os.path.join(out_dir, f"{len(slides) + 1:02d}-{g['league']}-{g['home']['abbr']}-{g['away']['abbr']}.jpg".lower())
        game_card(g, scored[g["id"]]["facts"], now, p, cache_dir)
        slides.append(p)
    extra = [g for g in results if g not in chosen]
    text = caption(now, results, previews, scored, extra)
    open(os.path.join(out_dir, "caption.txt"), "w").write(text)
    return slides, text


# ---------------------------------------------------------------- milestone ("오늘 나올 수 있는 기록") kit
def pick_facts(facts, limit=MAX_SLIDES - 1):
    """Best fact per player/team, highest priority first; low-value filler (priority < 5) is dropped."""
    out, seen = [], set()
    for f in sorted(facts, key=lambda f: -f["priority"]):
        key = (f.get("player") or {}).get("id") or f["headline"].split(",")[0]
        if f["priority"] < 5 or key in seen:
            continue
        seen.add(key)
        out.append(f)
    return out[:limit]


def fact_card(f, path, cache_dir, index=None):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    chip(d, (60, 60), LEAGUE[f["league"]]["name"], font(FONT_BOLD, 30), ACCENT, BG)
    fs = font(FONT_BOLD, 30)
    when = f.get("when", "")
    if when:
        chip(d, (W - 60 - d.textlength(when, font=fs) - 44, 60), when, fs, PANEL, LIVE_RED)
    # picture: player headshot if it exists, else the team logo
    head = logo((f.get("player") or {}).get("headshot"), cache_dir, 420)
    pic = head or logo(f.get("team_logo"), cache_dir, 320)
    if pic:
        im.paste(pic, ((W - pic.width) // 2, 400 - pic.height // 2), pic)
    if head and f.get("team_logo"):
        badge = logo(f["team_logo"], cache_dir, 110)
        if badge:
            im.paste(badge, (W // 2 + 150, 500), badge)
    d.rounded_rectangle((60, 660, W - 60, H - 130), radius=36, fill=PANEL)
    y = 710
    fh = font(FONT_BOLD, 62)
    for ln in wrap(d, f["headline"], fh, W - 220):
        d.text((110, y), ln, font=fh, fill=INK)
        y += 78
    y += 14
    fd = font(FONT_BOLD, 46)
    for ln in wrap(d, f["detail"], fd, W - 220, max_lines=3):
        d.text((110, y), ln, font=fd, fill=ACCENT)
        y += 62
    fc = font(FONT_SEMI, 34)
    line = "  ·  ".join(x for x in (f.get("context"), f.get("game")) if x)
    yy = H - 130 - 40 - 44 * len(wrap(d, line, fc, W - 220))
    for ln in wrap(d, line, fc, W - 220):
        d.text((110, yy), ln, font=fc, fill=MUTED)
        yy += 44
    footer(d, font(FONT_SEMI, 26))
    im.save(path, quality=92)


def fact_cover(now, picked, path, weekend=None, tz=KST, word="tonight"):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    t = now.astimezone(tz)
    d.text((60, 90), "RECORD WATCH", font=font(FONT_BOLD, 34), fill=ACCENT)
    if weekend:
        d.text((60, 165), "THIS WEEKEND", font=font(FONT_BOLD, 118), fill=INK)
        d.text((60, 360), "Records that could fall Sat & Sun", font=font(FONT_BOLD, 58), fill=INK)
    else:
        d.text((60, 140), f"{t:%b} {t.day}".upper(), font=font(FONT_BOLD, 190), fill=INK)
        d.text((60, 360), f"Records that could fall {word}", font=font(FONT_BOLD, 58), fill=INK)
    d.rounded_rectangle((60, 480, W - 60, H - 130), radius=36, fill=PANEL)
    y, fh, fd = 530, font(FONT_BOLD, 40), font(FONT_SEMI, 32)
    for f in picked[:5]:
        d.ellipse((108, y + 18, 124, y + 34), fill=ACCENT)
        d.text((150, y), wrap(d, f["headline"], fh, W - 260, max_lines=1)[0], font=fh, fill=INK)
        d.text((150, y + 54), wrap(d, f["detail"], fd, W - 260, max_lines=1)[0], font=fd, fill=MUTED)
        y += 128
    footer(d, font(FONT_SEMI, 26))
    im.save(path, quality=92)


def fact_handles(f):
    """Instagram handles for a fact: its player (by ESPN id) first, then the two teams in its game."""
    sport = LEAGUE[f["league"]]["sport"]
    player = HANDLES["players"].get(sport, {}).get((f.get("player") or {}).get("id"))
    table = HANDLES.get(sport, {})
    return ([player] if player else []) + [table[n] for n in (f.get("game") or "").split(" vs ") if n in table]


def build_fact_kit(facts, now, out_dir, weekend=None, tz=KST, word="tonight", called=False):
    os.makedirs(out_dir, exist_ok=True)
    cache_dir = os.path.join(os.path.dirname(out_dir.rstrip("/")), "logos")
    picked = pick_facts(facts)
    if not picked:
        return [], ""
    slides = [os.path.join(out_dir, "01-cover.jpg")]
    t = now.astimezone(tz)
    names = list(dict.fromkeys(LEAGUE[f["league"]]["name"] for f in picked))
    corner = names[0] if len(names) == 1 else "Football" if all(LEAGUE[f["league"]]["sport"] == "soccer" for f in picked) else "Tonight's games"
    if called and len(names) > 1:
        corner = "Results"
    # the sheet (dark, bone, red) turns with the day and the league, so posts next to each other differ
    theme = ("dark", "bone", "red")[(t.toordinal() + list(LEAGUE).index(picked[0]["league"]) + (1 if weekend else 2 if called else 0)) % 3]
    inner = "dark" if theme == "red" else theme  # red is a cover colour; its cards are dark
    pics = []
    for f in picked:
        head = logo((f.get("player") or {}).get("headshot"), cache_dir, 600)  # headshot if ESPN has one, else the team logo
        pic = (head, True) if head else (logo(f.get("team_logo"), cache_dir, 340), False)
        pics.append(pic if pic[0] else None)
    cards.fact_cover("JUST NOW" if called == "live" else "CALLED IT" if called else "THIS WEEKEND" if weekend else f"{t:%b} {t.day}".upper(), "We said it today. It just happened." if called == "live" else "We said it. It happened." if called else "Records that could fall Sat & Sun" if weekend else f"Records that could fall {word}",
                     picked[0], pics[0], len(picked) - 1, corner, slides[0], theme)
    for f, pic in zip(picked, pics):
        p = os.path.join(out_dir, f"{len(slides) + 1:02d}-{f['league']}-{f['kind']}.jpg")
        cards.fact_card(f, p, pic, LEAGUE[f["league"]]["name"], inner)
        slides.append(p)
    if called:
        out = ["🚨 JUST NOW", "We said it could fall today. It just did.", ""] if called == "live" else ["✅ CALLED IT", "We said these records could fall. They fell.", ""]
    elif weekend:
        sat, sun = (datetime.strptime(x, "%Y-%m-%d") for x in weekend)
        span = f"{sat:%b} {sat.day}-{sun.day}" if sat.month == sun.month else f"{sat:%b} {sat.day} - {sun:%b} {sun.day}"
        out = [f"🔮 RECORD WATCH | This weekend, {span}", "Football records that could fall on Saturday and Sunday.", ""]
    else:
        out = [f"🔮 RECORD WATCH | {t:%a}, {t:%b} {t.day}", f"Records that could fall {word}.", ""]
    odds_done, tagged = set(), []
    for f in picked:
        # "is 1 goal away" + "from tying …" reads as one sentence; anything else is two short ones
        out.append(f"{LEAGUE[f['league']]['emoji']} {f['headline']}{' ' if f['detail'].startswith('from ') else '. '}{f['detail']}.")
        tail = " · ".join(x for x in (f.get("game"), f.get("when")) if x)
        if tail and f["kind"] != "achieved":
            out.append(f"   {tail}")
        # tag the player's and the clubs' official accounts, once each and at most 20 a caption (Instagram's limit)
        new = [h for h in fact_handles(f) if h not in tagged][:20 - len(tagged)]
        if new:
            tagged += new
            out.append("   " + " ".join("@" + h for h in new))
        # win probabilities as data only (no link), once per game
        g = f.get("game")
        if g and g not in odds_done:
            odds_done.add(g)
            odds = game_odds(g, now)
            if odds:
                out.append(f"   📊 Polymarket: {odds}")
    out += ["", "Follow to see the next one before it happens." if called else "We'll update the numbers on matchday. Follow along." if weekend else "Follow along. Tomorrow we tell you which ones fell.", ""]
    tags = ["#RecordWatch", "#SportsStats", "#CalledIt" if called else "#WeekendFootball" if weekend else "#OnThisNight"]
    for lg in LEAGUES:
        if any(f["league"] == lg["id"] for f in picked):
            tags += lg["tags"]
    out.append(" ".join(dict.fromkeys(tags)))
    text = "\n".join(out)
    text = text[:2190] + "…" if len(text) > 2200 else text
    open(os.path.join(out_dir, "caption.txt"), "w").write(text)
    return slides, text
