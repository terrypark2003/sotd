# 🏟️ Today's Games — daily Instagram "interesting facts" account

A second Instagram account, separate from the Korean Fables one. Every day it posts one
carousel: **today's matches** (results that finished overnight KST + tonight's fixtures)
with 2–3 interesting facts per game.

Leagues: ⚽ EPL · La Liga · Ligue 1 · 🏀 NBA · ⚾ MLB · KBO *(KBO: data source still TODO, see context-notes)*

## Plan

```
ESPN public JSON ──▶ sports/fetch.py ──▶ build/<date>/games.json   (normalized, KST windows)
games.json       ──▶ sports/kit.py   ──▶ build/<date>/01-cover.jpg … NN-game.jpg + caption.txt
                      └─ facts: templated Korean lines (+ optional OpenAI polish when OPENAI_API_KEY is set)
kit              ──▶ sports/publish.py ──▶ Instagram Graph API carousel (only when IG_* secrets exist)
```

* **Data**: ESPN's public scoreboard endpoints (no key). They carry scores, scorers with minutes,
  quarter scores, team records/form, stat leaders, odds, broadcasters and a recap headline.
* **"Today" = KST.** The post is built at 11:00 UTC (20:00 KST): NBA day games are over, last night's European
  matches are over, and tonight's European kick-offs are still ahead.
  * results = finished games that kicked off in the last 24 h
  * previews = games starting between now and 09:00 KST tomorrow (Europe's late kick-offs)
* **Layout**: 1080×1350 (4:5). Cover + up to 9 game cards (Instagram allows 10 slides). Extra games
  go into the caption as a text list.
* **Posting**: GitHub Actions uploads the kit as an artifact every day. If `IG_USER_ID` and
  `IG_ACCESS_TOKEN` secrets exist, it also commits the images to `sports/posts/<date>/` (needed for
  public URLs) and publishes the carousel automatically.

## Direction (2026-12-07): unusual facts, not a results recap

The account's hook is **what could happen tonight**, e.g. "Haaland, 1골이면 프리미어리그 역대 득점
공동 19위 · Nicolas Anelka(125골)와 동률". `sports/milestones.py` finds these from ESPN career stats
plus the all-time tables in `sports/data/alltime.json`.

Status: the engine prints facts; **cards and the daily job still build the older results carousel**.
All-time tables are generated from sources (PL, NBA, MLB); La Liga and Ligue 1 are unverified and
skipped. See `context-notes.md` for how the tables were built and what is not yet checked.

```bash
python3 sports/milestones.py 2026-12-12T06:00Z   # dry run: list tonight's possible milestones
```

## Run it

```bash
pip install pillow
python3 sports/daily.py --dry-run           # today's record-watch kit → sports/build/<date>/ (no state written)
python3 sports/daily.py --results           # the older results-recap carousel
python3 sports/daily.py --now 2026-12-07T06:00Z   # rebuild for a given moment (testing)
```

## Account setup (once, by hand)

1. Instagram → add account → new account (business email). Switch to **Professional → Creator**.
2. Set `HANDLE` in `sports/config.py` to the new handle (it is printed on every card).
3. For auto-publish: connect the account to a Facebook Page (Accounts Center), create a Meta
   developer app with `instagram_basic` + `instagram_content_publish`, get a long-lived token,
   then add repo secrets `IG_USER_ID` and `IG_ACCESS_TOKEN`.

## Posting schedule (hourly runner)

`.github/workflows/sports-daily.yml` runs `sports/run_slots.py --stage` every hour at :17.
It only makes **drafts**: nothing is posted until a person approves that exact draft (see Approval).
Each league gets its own post, so more facts make it out than one combined carousel allowed.

| Slot | Due (UTC) | Content |
| --- | --- | --- |
| `ucl` | 09:00 | Champions League (matchdays only) |
| `epl` | 10:00 | Premier League games in the next 16 hours |
| `laliga` | 11:00 | La Liga |
| `ligue1` | 12:00 | Ligue 1 |
| `called` | 13:00 | "Called it": saved predictions that have come true (`daily.py --called`) |
| `mlb` | 14:00 | MLB (nothing in the off-season) |
| `nba` | 15:00 | NBA |
| `nfl` | 16:00 | NFL: career passing, rushing and receiving milestones of active QB/RB/WR/TE with 2+ years, and team streaks |
| `weekend` | Friday 16:00 | Saturday and Sunday football |

A slot stays due for 5 hours and is done once its draft folder `sports/posts/<date>-<slot>/` exists, so
a run GitHub drops is caught up an hour later and nothing is drafted twice. A slot with no facts is skipped.
Manual runs (`--slot` or `--now`) never write `sports/state/`.

### Cross-check

`python3 sports/verify.py [YYYY-MM-DD ...]` collects finished NBA, Premier League, La Liga and Champions League games from ESPN and
compares them with a second source. `sports/build/verified.json` marks each game `verified`, `mismatch` or `pending` and lists which
fields were confirmed, differ, or exist only at ESPN. `postgame.py` builds cards for `verified` games only.
`.github/workflows/verify-games.yml` runs it by hand only and keeps the file as an artifact; it reads only and has no account secrets.
Champions League scorers, La Liga scorers and NBA player stats have no second source here: check them by eye before use.

`python3 sports/golf.py YYYY-MM-DD` (any day of a finished PGA Tour tournament, by hand only) does the same for golf: it compares about
the top 10 with thesportsdb.com, score to par and round by round, and writes `sports/build/golf.json`. Play-off holes are left out, as in
the official result. Hole scores, shot distances and lower places have no second source: check them by eye.

### Approval

The run log prints each draft's approval code, a fingerprint of its caption, images and video (`python3 sports/approval.py <folder>`
prints it again). To post, run the workflow by hand with `post` = the folder name and `approve` = the code. `publish.py` and
`threads.py` check the code themselves, so a changed file, another draft's code or no code posts nothing. A draft's new predictions
are saved only when it is posted. Drafts are committed, so they are visible in this public repo before approval.

### Reel and Threads

After an approved carousel is published, the runner also posts:

- a Reel: `sports/reel.py` joins the cover and the first four cards into a silent 13 second 9:16 `reel.mp4` (needs ffmpeg), and `publish.py --reel` posts it.
- a Threads carousel: `sports/threads.py`, only when the `THREADS_USER_ID` and `THREADS_ACCESS_TOKEN` secrets are set. The text is a 500-byte cut of the caption and the league goes in as the topic tag. `--dry-run` prints the text and image URLs. The workflow input `threads_only` posts one existing `sports/posts/<folder>` to Threads and nothing else.

If either fails the run goes red, but the carousel is already marked published and is never repeated.

### Just now (live)

Each saved prediction keeps the player's total before the game, the ESPN event id and the start time. After its slots, a scheduled
run stays up for 55 minutes (`run_slots.py --watch 55`) and looks at the box scores of predicted games every 150 seconds
(`sports/live.py`). When total-before + this game reaches the target, a "JUST NOW" draft is made and the prediction leaves the
state file, so the next day's "Called it" post only carries what the live watch missed. Covers soccer and NBA box scores.
