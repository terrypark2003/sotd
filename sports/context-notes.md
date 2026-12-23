# SOTD context notes

- 2026-12-23: Every post needs fresh approval. The code is a hash of the kit, so an approval cannot be reused and
  later edits cancel it. The check sits in publish.py and threads.py, not only in the runner, so no caller can skip it.
- 2026-12-23: The hourly job only commits drafts. New predictions wait in the draft's predictions.json; saving them
  earlier would let "we called it" refer to a post nobody saw.
- 2026-12-23: ESPN scoreboard refuses date ranges (HTTP 400). Ask one day at a time.
