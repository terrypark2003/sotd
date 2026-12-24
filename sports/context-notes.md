# SOTD context notes

- 2026-12-23: Every post needs fresh approval. The code is a hash of the kit, so an approval cannot be reused and
  later edits cancel it. The check sits in publish.py and threads.py, not only in the runner, so no caller can skip it.
- 2026-12-23: The hourly job only commits drafts. New predictions wait in the draft's predictions.json; saving them
  earlier would let "we called it" refer to a post nobody saw.
- 2026-12-23: ESPN scoreboard refuses date ranges (HTTP 400). Ask one day at a time.
- 2026-12-24: Second sources: premierleague.com, uefa.com (scores, scorers, minutes), football-data.co.uk (La Liga score, shots,
  corners, fouls), thesportsdb.com (NBA final score). nba.com, laliga.com and FotMob refuse automated reads, so they are not used.
- 2026-12-24: No second source for NBA player stats or La Liga scorers. Those stay in `unchecked`; for NBA the players' points
  must at least add up to the confirmed team score.
- 2026-12-24: A wrong score or scorer rejects the game. A differing side stat (fouls are counted differently) only bars that number.
