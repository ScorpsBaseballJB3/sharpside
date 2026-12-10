# Sharp Side — Handoff

Live page: GitHub Pages for ScorpsBaseballJB3/sharpside (index.html + data/*.json, refreshed by scripts/).

## Current decisions (newest wins)
- Simple layout: one-line plays, tabs Plays / Board / My Bets, extra stats under "More details", Board = today only.
- Refresh 7 AM + ~90 min before each game. Pinnacle lines first, ESPN fallback, no API keys.
- Edge = sharp fair line + Claude's ratings as second opinion. $10 plays, $15 STRONG, no daily cap, no bankroll.
- "My Book": -110 counts as +100 (exact -110 only). Other books at real prices.
- Bets auto-graded from finals (no W/L buttons once final) + running balance.
- Flag Memphis football / Clemson. After-loss cooldown lock removed (Dec 7).
- Skip a play: ✕ under ＋ on Plays tab → "Skipped (n)" per day, ↩︎ to restore (saved per device).
- Dec 8: "Buying points?" button replaced by a tag on spreads/totals: green "✓ Buy ½ pt" or red "✗ Don't buy" with EV change (½ pt at ~-15 cents more juice).

- Dec 8: Any bet listed at -110 is ALWAYS treated as even money (+100). Parlays also get a boost at his book: his call (Dec 8): boost = +$0.20 added to the profit per $1 wagered (20 cents per dollar), still unconfirmed; price parlays with that and say it is an estimate.

- 🔍 button in header opens team search: upcoming/live games (tap to jump to it on Board), my bets on that team, recent finals with cover/total result (from closes.json).
- Dec 9: TEAM TOTALS added (v27). Pinnacle team_total market -> pin.tt_h/tt_a. Fair team score from Pinnacle no-vig; "My Book" assumed to hang the fair number (rounded to .5) at -110 = +100. PLAY at +2% EV, STRONG at +4% if model agrees (team sd = 0.72 x total sd). Shown as a strip on Board cards, a "Team totals" section on Plays, loggable (mk "tt", team home/away) and auto-graded. Not in the page's official play record yet.
- Dec 9 (v28): "Check my book's line" box inside each open game card (Board/Plays): pick spread/total/team total side, type his book's line (+ odds, default -110 = +100) -> PLAY/STRONG/PASS, EV, pts vs fair, model %; ＋ logs that exact bet.
- Dec 9 (v29): one-time reset brought back all skipped plays (flag ss_skipclr1); "↩︎ Restore all" button on each day's Skipped row.
- Dec 9 (v30): Watch list: in "Check my book's line" tap ☆ Watch to save a target number (stored on phone, ss_watch); "🎯 Watching" at top of Plays, "Target hit" when books reach it. Board has "📈 Big movers · last 24h" (spread move 1+, total 2+, which side the money is on) and "🐢 Books lagging" (Pinnacle moved 1+, books still on the old number -> grab it).
- DK/FD prop lines: NOT built. Could not test a free no-key source from this session (a check was blocked); open item.
- Dec 9: he decided NOT to add ATS / similar-spread records (info or model). Skipped.
- Totals (Up/Down, day net) shown rounded to the nearest $5.
- Dec 8 (latest): NO bankroll and NO daily budget. Running total starts at $0 on Dec 7 (START_DAY in index.html); My Bets shows Today + Since Dec 7. Flat stakes: $10 a play, $15 STRONG. He started on credit and is fine with that.

- Dec 8: My Bets shows live score + clock on each bet (updates ~90s), a "✓ covering / ✗ not covering" tag on spreads, and "on track / off track · on pace for X" on totals. Fixed chance-to-cash bug (it read the clock wrong when live feed had no period/clock, so Unders looked near 0%).

- Dec 9 slate ($70, straights): Michigan St -3.5 $20, UMass -3 $15, Toledo -3 $20 (all -110 = +100), Over 163 Utah St/BYU $15 at -120, BYU -4 $20, Fresno St -2 $20 (total $110).

- Dec 10 (TNF Vikings @ Patriots) props: Aaron Jones Sr. O8.5 rec yds -112 $20, Hunter Henry U25.5 rec yds -115 $15, Aaron Jones Sr. U9.5 rush att -108 $15. Auto-graded from ESPN box score.
- v31: player props can be logged from the prop sheet (tap a prop on a game card -> ＋ Log this bet); yards/receptions/attempts/points etc. auto-grade, others need a W/L tap. Name match allows "Aaron Jones" vs "Aaron Jones Sr.".

- Dec 10: GitHub was skipping most 15-min cron runs. Now .github/workflows/refresh-loop.yml starts at 6 AM, 11 AM, 4 PM, 9 PM ET and loops fetch.py auto every 15 min for ~5h (stops 2-6 AM ET). refresh.yml is now manual-only (workflow_dispatch).

- Dec 10 (v32): Report tab (page plays record/profit/ROI/CLV/beat-close, splits by tier/league/bet type, his bets: page plays vs own picks; 7/30/all-time). Middles on Board (🎯 Middles: best home vs best away spread across books, both-win % and combined EV). 🧮 Parlay checker (header button; add legs with "＋ Parlay" in Check my book's line; true odds, +$0.20/$1 boost, EV, same-game warnings). 🚑 key injuries (worth 1.5+ pts, Out/Doubtful) under open bets.
- Phone alerts via ntfy: topic "sharpside-jb3-q7m4x2" (fetch.py alerts_and_recap, state in data/alerts.json). Sends new STRONG plays/team totals, books lagging, key injuries (2.5+ pts, or 1.5+ on games he has bets on), watch targets from data/watch.json (server watch list; the phone ☆ list is local only), and a 7 AM morning recap (data/recap.json, also shown as a card on Plays). Max 8 alerts per refresh, 6 AM-2 AM ET. First run only records, doesn't send.
- data/watch.json: Patriots +5 or better (TNF).

## Open items
- DK/FanDuel prop lines next to Pinnacle + blended prop % (he wants them even as a rough guide). Need a no-key source tested from GitHub Actions (Action Network props endpoint is the likely one).
- Confirm the parlay boost size (compare slip "to win" vs ticket after placing, or a past parlay ticket); his current assumption is +$0.20 per $1.
- (none)

## Speed notes (Dec 8)
- Fixed laggy taps: game details only built for the open game; cached date formatters, bets and game list per tap; removed blur effects on header/tab bar. Board render ~180ms → ~30ms (throttled test).

## Bets on the page (Dec 8)
- Bets are added to the page through data/mybets.json (entries with imp:true and a unique "at"); the page imports any new ones on load.
- Dec 8 slate ($200, all straights, -110 treated as +100): KC -3 $20, Under 142 DEN/KC $15, Under 157 ALA/HOU $20, Minnesota +11.5 $15, Under 162 ILL/MIN $15, Hawks +5 (-112) $15, Omaha +32 $20, Penn State +8 $15, Purdue +3 $15, Under 139 PUR/WIS $20, Under 166.5 QUE/CSU $15, Spurs -9.5 $15.
- Hawks +5 was already logged on the page at $20 / +100; real bet is $15 at -112 (edit or delete the old entry).
