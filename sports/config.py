# 오늘의 경기 인스타그램 — 리그 목록, 계정 핸들, 시간 창, 카드 색상 설정
import os
from datetime import timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(ROOT, "sports", "build")
FONT_BOLD = os.path.join(ROOT, "assets/fonts/Pretendard-ExtraBold.otf")
FONT_SEMI = os.path.join(ROOT, "assets/fonts/Pretendard-SemiBold.otf")

HANDLE = "@sotd.sports"

KST = timezone(timedelta(hours=9))

# Finished games that kicked off within this many hours before "now" are results.
RESULT_WINDOW_H = 24
# Scheduled games starting between now and this KST hour of the next day are previews
# (Europe's late kick-offs land at 03:00–05:00 KST).
PREVIEW_UNTIL_NEXT_DAY_H = 13

MAX_SLIDES = 10  # Instagram carousel limit (cover + 9 games)

# Order here = display priority. `source` is the ESPN path; None = no adapter yet.
LEAGUES = [
    {"id": "epl", "name": "Premier League", "short": "EPL", "sport": "soccer", "source": "soccer/eng.1", "emoji": "⚽", "tags": ["#PremierLeague", "#EPL"]},
    {"id": "laliga", "name": "La Liga", "short": "La Liga", "sport": "soccer", "source": "soccer/esp.1", "emoji": "⚽", "tags": ["#LaLiga"]},
    {"id": "ligue1", "name": "Ligue 1", "short": "Ligue 1", "sport": "soccer", "source": "soccer/fra.1", "emoji": "⚽", "tags": ["#Ligue1"]},
    {"id": "ucl", "name": "Champions League", "short": "UCL", "sport": "soccer", "source": "soccer/uefa.champions", "emoji": "⚽", "tags": ["#UCL", "#ChampionsLeague"]},
    {"id": "nfl", "name": "NFL", "short": "NFL", "sport": "football", "source": "football/nfl", "emoji": "🏈", "tags": ["#NFL"]},
    {"id": "nba", "name": "NBA", "short": "NBA", "sport": "basketball", "source": "basketball/nba", "emoji": "🏀", "tags": ["#NBA"]},
    {"id": "mlb", "name": "MLB", "short": "MLB", "sport": "baseball", "source": "baseball/mlb", "emoji": "⚾", "tags": ["#MLB"]},
    {"id": "kbo", "name": "KBO", "short": "KBO", "sport": "baseball", "source": None, "emoji": "⚾", "tags": ["#KBO", "#프로야구"]},
]

ESPN = "https://site.api.espn.com/apis/site/v2/sports/{source}/scoreboard?dates={ymd}"

# Card palette (dark sports-board look)
BG = (16, 18, 24)
PANEL = (28, 31, 40)
INK = (245, 245, 247)
MUTED = (160, 165, 178)
ACCENT = (255, 196, 0)
LIVE_RED = (232, 65, 66)
