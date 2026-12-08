# Sharp Side

Coach Brooks' betting edges page: NFL, college football, NBA, college basketball.

- Page: `index.html` (GitHub Pages)
- Data puller: `scripts/fetch.py` (stdlib Python, run by `.github/workflows/refresh.yml`)
- Schedule: full refresh at 7 AM ET; pre-game check every 30 min refreshes leagues with a game 60–120 min out
- Lines: Pinnacle's website feed first, ESPN fallback when blocked. Edges = book price vs Pinnacle no-vig fair price, plus model ratings.
- Rules baked in: no Memphis football, no Clemson; 2-hour cool-off after a logged loss.
- Bets are stored on the phone (localStorage) and auto-grade from `data/closes.json`.
