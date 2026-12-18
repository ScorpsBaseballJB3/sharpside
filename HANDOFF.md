# Sharp Side — Handoff

Live page: GitHub Pages for ScorpsBaseballJB3/sharpside (index.html + data/*.json, refreshed by scripts/).

## Current decisions (newest wins)
- Simple layout: one-line plays, tabs Plays / Board / My Bets, extra stats under "More details", Board = today only.
- Refresh 7 AM + ~90 min before each game. Pinnacle lines first, ESPN fallback, no API keys.
- Edge = sharp fair line + Claude's ratings as second opinion. $10 plays, $15 STRONG, no daily cap, no bankroll.
- "My Book": -110 or better (-110..-101) counts as +100 (Dec 10 rule). Other books at real prices.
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
- DK/FD prop lines: FanDuel DONE (v38), DK blocked. Could not test a free no-key source from this session (a check was blocked); open item.
- Dec 9: he decided NOT to add ATS / similar-spread records (info or model). Skipped.
- Totals (Up/Down, day net) shown rounded to the nearest $5.
- Dec 8 (latest): NO bankroll and NO daily budget. Running total starts at $0 on Dec 7 (START_DAY in index.html); My Bets shows Today + Since Dec 7. Flat stakes: $10 a play, $15 STRONG. He started on credit and is fine with that.

- Dec 8: My Bets shows live score + clock on each bet (updates ~90s), a "✓ covering / ✗ not covering" tag on spreads, and "on track / off track · on pace for X" on totals. Fixed chance-to-cash bug (it read the clock wrong when live feed had no period/clock, so Unders looked near 0%).

- Dec 9 slate ($70, straights): Michigan St -3.5 $20, UMass -3 $15, Toledo -3 $20 (all -110 = +100), Over 163 Utah St/BYU $15 at -120, BYU -4 $20, Fresno St -2 $20 (total $110).

- Dec 10 (TNF Vikings @ Patriots) props: Aaron Jones Sr. O8.5 rec yds -112, Hunter Henry U25.5 rec yds -115, Aaron Jones Sr. U9.5 rush att -108 - $10 each (changed from 20/15/15 on Dec 10). Auto-graded from ESPN box score.
- v31: player props can be logged from the prop sheet (tap a prop on a game card -> ＋ Log this bet); yards/receptions/attempts/points etc. auto-grade, others need a W/L tap. Name match allows "Aaron Jones" vs "Aaron Jones Sr.".

- Dec 10: GitHub was skipping most 15-min cron runs. Now .github/workflows/refresh-loop.yml starts at 6 AM, 11 AM, 4 PM, 9 PM ET and loops fetch.py auto every 15 min for ~5h (stops 2-6 AM ET). refresh.yml is now manual-only (workflow_dispatch).

- Dec 10 (v32): Report tab (page plays record/profit/ROI/CLV/beat-close, splits by tier/league/bet type, his bets: page plays vs own picks; 7/30/all-time). Middles on Board (🎯 Middles: best home vs best away spread across books, both-win % and combined EV). 🧮 Parlay checker (header button; add legs with "＋ Parlay" in Check my book's line; true odds, +$0.20/$1 boost, EV, same-game warnings). 🚑 key injuries (worth 1.5+ pts, Out/Doubtful) under open bets.
- Phone alerts via ntfy: topic "sharpside-jb3-q7m4x2" (fetch.py alerts_and_recap, state in data/alerts.json). Sends new STRONG plays/team totals, books lagging, key injuries (2.5+ pts, or 1.5+ on games he has bets on), watch targets from data/watch.json (server watch list; the phone ☆ list is local only), and a 7 AM morning recap (data/recap.json, also shown as a card on Plays). Max 8 alerts per refresh, 6 AM-2 AM ET. First run only records, doesn't send.
- data/watch.json: Patriots +5 or better (TNF).

- He gets whatever line is on the ticket once he sends it in (any book's number is honored), so locking at share time is exact.
- Dec 10 (v37): bets added with ＋ are "⏳ not sent" (pending:true) and keep following the best line/book until the Day ticket is shared/saved (locks them at the ticket numbers + wagers) or he taps "Mark placed".
- Dec 10 (v36): ＋ on a play opens an inline betslip box (wager prefilled $10/$15 STRONG, to-win, best line+book); Add/Done logs it to My Bets at the best number now (fromPick, book = where the line is). Stays on Plays.
- Dec 10 (v35): each play shows "Best: <line> <price> at <book>" (best across all tracked books incl. Pinnacle; exact -110 counted as +100 for him, half point ≈ 2.5%). "📤 Day ticket" button in the slip bar: today's open bets at the best line now, editable wagers, share/save as a black-on-white PNG (game, pick+line+odds, where the line is from, wager, total).
- Dec 10: books whose moneyline no-vig % is 8+ pts off Pinnacle (or median) are dropped (BetMGM had Iowa St/Iowa sides swapped -> fake STRONG Iowa St ML +105).
- Dec 10 (v34): line-movement chart shows Pinnacle only; falls back to books (labeled) when Pinnacle has no line.
- Dec 10 MODEL UPGRADE (v33): (1) totals need +3% EV (spreads/ML still +2%). (2) Model totals now blend score-based O/D with market "pace" ratings fit from closing totals (weight wtot tuned daily: NFL .7, NBA 1.0, CBB .7). (3) NFL adds nflverse EPA (stats_team_week CSV from GitHub; weight wepa tuned daily, .25 now; falls back if download fails). (4) backtest_league runs each morning (walk-forward, last 3-4 wks): model miss vs close miss, and how often the model is right when it disagrees with the close by 1.5+. Model gets a vote (veto + STRONG check) only where right >=52% on 40+ disagreements (trust_sp / trust_tot in tune.json). As of Dec 10 it has NOT earned a vote anywhere (NFL sp 43%, NBA 47%, CBB 51%; totals 41-51%), so plays are market-only for now; model shown as info. (5) Report tab: beat-the-close bar (55% target), calibration table, model vs close table.
- Backtest results Dec 10: totals model miss improved NFL 11.34->11.16, NBA 16.0->15.26, CBB 14.27->13.19 (close 10.36/14.01/12.93). NFL spreads 9.64->9.46 with EPA (close 8.94).
- CFB closing lines still not backfilling from Action Network (0 of 901) - not fixed; season nearly over.

- Dec 10 (v39): Day ticket redrawn as a betslip (black header, a box per bet: pick+line, odds, game/time, "Line from <book>", WAGER and TO WIN boxes; footer Total Wager + Total Potential Winnings; -110 pays even money in to-win). "Check my book" has moneyline options (type the odds). Best-line finder ignores off-market lines (halves/quarters) and values a point at ~4%.
- Dec 10: REAL LINES ONLY. Removed the synthetic "My Book" (median line at -110). Every play is judged at a real book's posted line; exact -110 at any book = +100 for him (he can get any book's number). Team totals use Pinnacle's real line and prices.
- Dec 10 (v38): FanDuel player props (free event-page API, _ak key is FanDuel's public site key) for NFL+NBA games within 40h: shown next to Pinnacle ("FD line"), FD-only props added (marked FD), blended fair = 70% Pinnacle + 30% FanDuel when same line; prop sheet shows best Over/Under line between the two.

## Open items
- DraftKings props: DK blocks GitHub servers (403). Action Network props endpoints untested (scoreboard URL 404s from the probe). Not built.
- Confirm the parlay boost size (compare slip "to win" vs ticket after placing, or a past parlay ticket); his current assumption is +$0.20 per $1.
- (none)

## Speed notes (Dec 8)
- Fixed laggy taps: game details only built for the open game; cached date formatters, bets and game list per tap; removed blur effects on header/tab bar. Board render ~180ms → ~30ms (throttled test).

## Bets on the page (Dec 8)
- Bets are added to the page through data/mybets.json (entries with imp:true and a unique "at"); the page imports any new ones on load.
- Dec 8 slate ($200, all straights, -110 treated as +100): KC -3 $20, Under 142 DEN/KC $15, Under 157 ALA/HOU $20, Minnesota +11.5 $15, Under 162 ILL/MIN $15, Hawks +5 (-112) $15, Omaha +32 $20, Penn State +8 $15, Purdue +3 $15, Under 139 PUR/WIS $20, Under 166.5 QUE/CSU $15, Spurs -9.5 $15.
- Hawks +5 was already logged on the page at $20 / +100; real bet is $15 at -112 (edit or delete the old entry).


## v40 (Dec 10) — sticky Today buttons fix
- Background refreshes (10-min load, 90-sec live scores/props, reopen-app reload) no longer redraw the page while a finger is down, within 2 s of a tap/scroll, or while typing in any box; they wait and redraw after.

## v41 (Dec 10) — even-money rule widened
- NEWEST RULE (replaces 'exact -110 only'): his book pays even money (+100) on any price -110 or better (-110 through -101). -111 and worse pay as listed. Helper emv() in index.html; fetch.py uses -110 <= price <= -101.

## v42 (Dec 10) — clean report
- Report's page-play sections (records, by league/type, beat-the-close, calibration) count only plays that passed the real-lines rules (last seen >= 2026-12-10T15:50Z). 'Show old' chip toggles the pre-fix plays back in. Old plays can't be re-run: the history only stored one book line + Pinnacle, not every book. Your Bets section unchanged (real bets). Model-vs-close table already re-runs daily with the fixes.

## Dec 10 — refresh chain
- GitHub never fired the refresh-loop crons today (data sat at 10:52 AM). The loop now restarts itself at the end of each ~5h run (gh workflow run, actions: write), sleeping 2-6 AM ET instead of stopping. Crons stay as backup.

## v43 (Dec 10)
- Bug fix: 'Check my book's line' still let the untrusted model veto (mine<47% -> PASS). Now uses the same trust rule as the plays (model votes only where tune.json trust_sp/trust_tot is true; totals need +3%).
- Also: fetch.py auto mode used 'pregame' (only leagues with games 55-125 min out), so lines sat stale most of the day. Auto now runs 'lines' (all leagues) every round; 'full' still at 7 AM / new day.

## Dec 10 — his book
- His book ("My Book") is Rhode Island Sportsbook. It's not in the odds feed, so he'll send screenshots of its lines; Claude checks them vs Pinnacle (normal approx, sigma from tune.json, -110..-101 = +100). Dec 10 1:46 PM check: best at RI were Fullerton/Idaho St O165.5, Nicholls/Rice U148.5, Knicks/Hornets U208.5 (-106), Lamar/Portland O162, Air Force/Austin Peay O167.5, So Miss/McNeese O150.5.
- FOUND (Dec 10): RI Sportsbook (IGT app) gets its prices from Caesars. His 1:46 PM RI screenshots matched the feed's Caesars lines almost exactly (Bulls/Magic, Pelicans/Nets, Raptors/Bucks, Blazers/Mavs, Jazz/Lakers identical; others a few cents off). So Caesars in the feed = his RI book; screenshots / 'Paste RI lines' build likely unnecessary (pending his call).
- v44: page relabels Caesars as 'Caesars / RI' (display only, at load). No paste-RI box (his call).
- v45: page self-updates. Each load() fetches index.html (no-store), compares VERSION, and reloads into ?v=NN when newer (waits if finger down/typing/sheet open; max 2 tries per version per session).
- v46: Plays sorted best to weakest within each day (STRONG > PLAY > LEAN, then EV); team totals by EV.

## v47 (Dec 10) — FanDuel direct + lone-number check
- Action Network's FanDuel copy lagged the app (Cavs/Heat 236.5 in feed vs 233.5 in app). fetch.py now pulls FanDuel spreads/totals/MLs straight from FanDuel's sbapi (content-managed-page, customPageId nfl/nba/ncaab/ncaaf, NJ) and replaces AN's FanDuel entry each refresh. Untested from sandbox (FanDuel blocked here); check the refresh log line "fanduel direct: matched N".
- Lone-number check: if a play's line beats every other book by 1.5+ (totals) / 1+ (spreads), e.lone is set, STRONG drops to PLAY, and the page shows "⚠️ Only <book> — check the app" instead of "Stale line — bet now".

## Dec 10 3:22 PM — voted, waiting on GO
- [ ] 1. DraftKings main lines direct (like FanDuel; props were blocked, try main lines)
- [ ] 2. Report: your results by book
- [ ] 4. Line age on each best line ("FanDuel updated 3 min ago")
- [ ] 5. Model: no changes, keeps re-earning trust in the daily backtest (nothing to build)
- Skipped: 3 (where-I-can-bet setting)

## v48 (Dec 10) — built 1,2,4
- 1: fetch.py draftkings_lines() (sportsbook-nash v1 leagues: nfl 88808, nba 42648, cbb 92483, cfb 87637) replaces Action Network's DraftKings copy; fails quietly if GitHub is blocked (see log "draftkings lines"). Book merge now ignores spaces ("Draft Kings" == "DraftKings").
- 2: Report has "Your bets by book" (My Book / Caesars / Caesars / RI / Sportsbook RI all count as "RI Sportsbook").
- 4: each book line gets 'chg' (when its numbers last changed, kept across refreshes; stamp_line_age). Best line shows "· direct|via feed · set Xm ago".
- 5: model unchanged (keeps re-earning trust daily).
- DraftKings direct: 403 from GitHub on main lines too (same as props). Left in (fails quietly in <1s); DraftKings still comes via Action Network (via feed).
- Direct books: Pinnacle, FanDuel, Bovada (flag direct=True). Via Action Network feed: DraftKings, BetMGM, Caesars (=RI), BetRivers, bet365, ESPN BET, Fanatics, Bally Bet.

## v49 (Dec 10) — 5-minute lines
- refresh-loop now runs fetch every 5 min (start to start). Page reloads data every 5 min and reads data/*.json from raw.githubusercontent.com (no Pages rebuild wait; falls back to the site copy).
- Slip bets not yet sent still follow the best line; when it changes the row shows "↕ Line moved — was <old line/price/book>" for 3 hours.
- Note: GitHub Pages has a soft limit of ~10 builds/hour; data commits every 5 min can exceed it. Data is read from raw so plays still update; only code updates may lag.
- Dec 10 slip (RI, placed ~3:55 PM, $15 each, all pay even money): Fullerton/Idaho St O165.5 -110, Nicholls/Rice U148.5 -110, So Miss/McNeese O150 -110, Air Force/Austin Peay O168 -110, Heat -1.5 -109. Total $75. Added to data/mybets.json (imp).
- Dec 10 4:03 PM: My Bets cleaned (mybets rev 6, full restore): phone list replaced by server list = past bets + tonight's 3 Vikings props + the 5 RI bets. Any unsent page ＋ picks removed. He likes the Heat -1.5 himself (not a page play).
- v50: ± buttons next to line/odds inputs (line checker, prop sheet, manual bet) because the iPhone number pad has no minus key.

## Dec 11 — where he can bet (NEWEST)
- He's in RI: FanDuel Sportsbook (and other big books) not available; FanDuel redirects him to Predicts. He does NOT want prediction markets (Predicts/Kalshi). He bets only at RI Sportsbook (= Caesars prices on the page).
- Open idea (not built, needs GO): 'RI only' setting so plays/best line only use Caesars / RI (other books still shown for comparison).
- Dec 11 slip (RI, ~5:47 PM, $85): Celtics ML +110 $20, Wyoming -1 -110 $15, Wyoming/CSU O149.5 -110 $15, Purdue +3.5 -110 (bought +0.5) $15, Memphis -2 -110 $20. Added to mybets (imp).

## Dec 11 — weekly report (voted, waiting on GO)
- For someone else; PDF; contents: W-L, money in (wagered), money out (returned), up/down for the week, plus a day-by-day breakdown. NO ROI, no CLV.
- Delivery: both a 'Weekly report' button on the Report tab (makes the PDF on the phone) and a Friday ntfy alert with the link.
- Week = Saturday through Friday night (his call: Friday night ends it). Alert goes out Saturday ~9 AM once late Friday games are graded; button works anytime.
- v51 built: Report tab 'Weekly report' card (This week / Last week) makes a PDF on the phone with jsPDF (cdnjs, loaded on tap) and opens the share sheet. fetch.py sends ntfy Saturday 9 AM+ ET (st.weekly_day) linking ?report=week, which opens Report with the card highlighted.
- v52: weekly PDF redesigned per his ask: one page, no bet list. Big up/down hero, record, money in/out tiles, day-by-day bars, (best/worst day removed in v53).
- v53: removed best/worst day line from weekly PDF (his call).

## v54 (Dec 11) — RI-only mode (default ON)
- Plays tab leads with '🎯 Plays at RI': every pregame game's Caesars (=RI) spread/total/ML run through bcEval vs Pinnacle fair, with the even-money rule. Shows STRONG/PLAY only, by day, best first, ＋ logs at RI (book My Book). Chip toggles mode (ss_rionly); 'Show plays at other books' reveals the old list.
- First run Fri night: ~41 RI plays for Sat, mostly totals/spreads where RI sits 1-1.5 pts off Pinnacle at flat -110. Edge depends entirely on the even-money deal applying to every -110 bet; he should confirm RI's terms (any cap/limit).

## Dec 11 11:21 PM — voted, waiting on GO
- [ ] Clear RI / All books switch at the top of Plays (works both ways; chip exists but is easy to miss)
- [ ] 1 Injuries/lineups (ESPN injury reports; NBA stars out adjust ratings) — forward-only, can't be backtested
- [ ] 2 NBA rest/travel (back-to-backs, 3-in-4, road trips) — backtestable
- [ ] 3 Better CBB ratings (tempo/efficiency; try barttorvik from GitHub, fall back to own adj. efficiency)
- [ ] 4 Recent form: tune the recency half-life per league in the daily backtest

## v55 (Dec 11 night) — model upgrades 1-4 + switch
- Plays tab top: big '🎯 RI only | All books' switch (ss_rionly).
- 4 Recent form: tune_league grid half-life nba/cbb 10/20/35/60/90 d, nfl/cfb 35/70/120. Picked: NBA 10d, CBB 90d, NFL 120d.
- 2 Rest: rest_only() used in tune/backtest, grid weight 0/0.5/1/1.5 (tune key wrest) scales live rest_travel. Picked NBA 1.0, CBB 1.5, NFL 0. Backtest right-when-disagree: NBA sp 44->45, tot 43->45; NFL sp 46->47; CBB unchanged 50/51.
- 1 Injuries were already in the live model (ESPN injuries + player values) but can't be backtested; new forward test in predlog: first model number (msp0/mtot0) vs line then (nsp0/ntot0) vs close:  0.000000e+00 line moved toward the model, shown on Report ('Live model, forward test'). 550ver 40+ = finding something.
- 3 CBB T-Rank: load_torvik() pulls barttorvik.com/{yr}_team_results.csv on cbb runs; torvik_sp() -> e.trank_sp; logged as tk0 for the forward test. Not blended into the model until it forward-tests well. Check log line 'torvik ratings: N teams' (may be blocked).
- T-Rank (barttorvik) returns 403 to GitHub (Dec 11 test). Code fails quietly; no T-Rank numbers until a reachable source is found. Own tempo-free ratings would need possessions (box scores), not built.
- Dec 11: he CONFIRMED the RI even-money deal holds on every -110..-101 bet (no cap). RI plays are real edges.
- v56 (Dec 12 1:50 AM): bad-data guard. fetch.evaluate lines up each book's spread with Pinnacle/median: clear mirror images flipped (|ref|>=2.5), near-pick'em sign disagreements dropped. Any pick over +15 0.000000E+00V gets e.lone.bad, drops to PLAY, tag 'Too big to be real — check the app'. RI list marks >15 0x0p+0s '⚠️ CHECK APP' at the bottom of each day. Trigger: Caesars Texas Tech@Miami showed Miami +7 (flipped) = fake +62.8- v56 (Dec 12 1:50 AM): bad-data guard. fetch.evaluate lines up each book's spread with Pinnacle/median: clear mirror images flipped (abs(ref)>=2.5), near-pick'em sign disagreements dropped. Any pick over +15% EV gets e.lone.bad, drops to PLAY, tag 'Too big to be real - check the app'. RI list marks >15% as CHECK APP at the bottom of each day. Trigger: Caesars Texas Tech@Miami showed Miami +7 (flipped) = fake +62.8%.

## Dec 12 8 AM — on the list, waiting on GO
- [ ] Nightly RI alert ~11 PM ET (ntfy): tomorrow's STRONG plays at RI (label, line, edge, time), so he can bet before bed. Reason: last week the best RI numbers were gone by morning.

## Dec 12 8:08 AM — voted 1-6, waiting on GO
- [ ] 1 Target range per game ("What to look for at RI"): spread/total/ML numbers that make PLAY and STRONG at RI (-110 = even money), plus today's RI line vs it
- [ ] 2 Nightly RI alert ~11 PM ET (ntfy) with tomorrow's STRONG RI plays
- [ ] 3 Report: RI beat-the-close (his RI number vs Pinnacle close)
- [ ] 4 Daily play cap warning ("you've placed N bets today"; he sets N)
- [ ] 5 NFL weather for totals (wind/rain)
- [ ] 6 Line-move alerts on placed bets (for/against, so he learns which he got early)
- Dec 12: daily play cap for item 4 = 8 bets/day (his call).
- Dec 12 slip (RI, ~12:11 PM, $15 each, $90, all even money): Magic +2.5 -104, Toledo/WMU O150, Colgate/Iona U132, Texas PK (vs Miami), Knicks/Heat U222.5 -105, UAPB/E Illinois U141.5. Added to mybets (imp). All +EV vs Pinnacle at 1:14 PM (+0.5% to +4.6%).
- v57 (Dec 12 1:28 PM): mybets rev 7 with pendOthers:true. On load the phone marks every ungraded bet that isn't one of his real server bets as pending ("Not sent yet"); real bets untouched.

## v58 (Dec 12 2 PM) — built 1-6
- 1 targetRange(g): "🎯 What to look for at RI" on every game detail (above the line checker). Half-point grid around Pinnacle fair, -110 even money: spread per side, Over/Under, ML price; PLAY and ★STRONG numbers + RI's current line with ✓ when RI is in range.
- 2 fetch ri_plays(key,g) + nightly ntfy at 11 PM ET+ (st.ri_night): tomorrow's RI plays with +4%..+15% EV, top 8.
- 3 Report: "Your RI bets vs the close" (RI bets' line vs Pinnacle close in closes.json). First reading: 38% of 24 beat it (avg +0.1). Watch this.
- 4 Daily cap 8: capBanner on Plays/My Bets at 7+, toast after ＋/log at 8+ (counts placed bets today; toast also counts pending).
- 5 NFL/CFB weather was already in (open-meteo wind/rain cuts the fair total); target box shows wind note.
- 6 Placed-bet line moves: My Bets rows show "Sharp line now X · you're N pts better/worse"; fetch ntfy when Pinnacle moves 1.5+ vs a placed bet (mv|at|up/dn, once each way).
- Dec 12 ~2 PM: also placed at RI $15 each: Toledo +3 -110 (vs W Michigan, ~fair) and St John's -3 -110 (+3%). 8 bets today = at his cap.
- v59 (Dec 12 2 PM): mybets rev 8 dropOthers:true. Phone drops every bet that isn't in the server list (his real sent bets) unless it's already graded; keeps phone grades. Replaces rev 7 pendOthers.

## v60 (Dec 12 9 PM) — Simple mode (built)
- "✨ Simple mode" chip at top of Plays (ss_simple, default off; "Full view ›" switches back).
- Shows only: cap banner, RI STRONG/PLAY cards (big label, price, $ stake, "Still good at X"), ＋ button. CHECK-APP items hidden.
- Button "Show numbers to look for today": every game left today with the PLAY number per side + Over/Under.

## v61 (Dec 12 9:40 PM) — smoothness fixes
- Bottom tab bar was floating mid-screen on iPhone (iOS bug after keyboard/toolbar moves). Tab bar + slip bar now on their own layer and snap back on keyboard close, viewport resize, rotate, app re-open.
- Buttons: touch-action manipulation + no text-select/focus ring, so taps don't stick or zoom.
- Chance to cash shows 1–99% while live (never 100% before final).
- Standing ask: keep fixing little bugs, no sticky buttons, everything smooth.

## Dec 12 10 PM — league-wide player importance ranking (asked, NOT built)
- My answer: no for now. It wouldn't change picks (Pinnacle decides PLAY/STRONG), we can't beat Pinnacle to news, and there's only about 1 NFL week of history.json (too few ruled-out events to calibrate).
- Cheaper option if he wants it: fix player_values() so QB = whoever started the team's last game and usage shares count only games he played. About 30–50 lines. Fixes the notes and the model line.
- Where a ranking could actually pay: the NFL pick'em pool, whose spreads are locked when the sheet prints.

## v62 (Dec 12 10:10 PM) — no lost/sticky taps
- Redraws skip when the HTML hasn't changed (main, slip bar, league chips), so background refreshes don't swap buttons out from under a finger. Typed inputs and opened notes stay put too.
- Lost-tap rescue: if a redraw still replaced the button between touch and lift, the tap gets re-fired on whatever is under the finger now (only for clean taps under 0.6 s, no scrolling).
- focusout snap (v61) now runs only after typing in a box, not after every button tap.
- Tested: tabs, Simple/Full, RI/All toggles each flip once per tap; lost-tap rescue confirmed.
- Known iOS behavior that can't be fixed: a tap while the page is still gliding from a scroll just stops the glide.

## v63 (Dec 12 10:45 PM) — logged plays can't be added twice (built)
- Logged plays: once he taps ＋ on a play (Plays, RI, Simple, Board, line checker), it shows "✓ Logged" everywhere, and the ＋ is disabled so he can't add it twice. Match on game + market + side.
- Built: isLogged(gid,mk,side) checks his bets. RI section, Simple mode, line checker and Board ＋ show "✓ Logged" instead; the bclog handler and quickAdd refuse duplicates; keptBet now also matches RI-logged bets. Deleting the bet in My Bets frees the ＋ again. Tested: log → My Bets → Plays shows ✓ Logged, duplicate click blocked.

## Dec 12 11 PM — Dec 13 slip placed (mybets rev 9, dropOthers)
- Robert Morris +1.5 $15, North Texas +3.5 $20, Over 144.5 LMU/McNeese $15, Under 149.5 NDSU/Illinois St $15 (all -110 → even money, My Book). rev 10.
- Dropped from the page: everything not sent (McNeese -2.5, any other unsent slips). Falcons +3: he's waiting till morning (take +3 at -110 or better, or +3.5 up to -120).

## v64 (Dec 12 11:10 PM) — rolled back v62's tap tricks
- After v62/v63 he said buttons wouldn't open on his phone (My Bets / Sunday). Couldn't reproduce in a phone emulator, but v62's innerHTML override + lost-tap re-fire are the newest touch code, so they're removed. Kept: v61 tab-bar snap (focusout only after typing), button touch-action, v63 logged guard.
- If taps still fail on v64: ask which button and screen; check for an invisible overlay (sheet/toast) first.

## v65 (Dec 12 11:15 PM) — "From page plays" counted right
- Before: only bets added with the Plays-tab quick ＋ (fromPick) or an exact label match counted, so his RI bets at a different number (e.g. NT +3.5 vs page NT +3) fell into "own picks". Report showed 2-0.
- Now a bet counts as a page play if fromPick, OR plays.json has the same game + market + side (any line), OR the old label rule. RI/Simple ＋ sets fromPick:true; line checker stays "own pick".
- mybets rev 11: fromPick:true on Dec 13 RM +1.5, NT +3.5, Under 149.5; import copies fromPick onto bets already on the phone.
- Limit: past RI-only plays (never in plays.json) can't be recovered, so older ones may still sit under "own picks".

## v66 (Dec 12 11:20 PM) — Report reordered and trimmed
- Order now: 1) Beat the closing line bar (page plays), 2) period chips (7/30/all), 3) Your RI bets vs the close, 4) Your bets (all / page / own), 5) Page plays (All/STRONG/PLAY), 6) By league, 7) By bet type, 8) Weekly report PDF card (jumps to top when opened from the Saturday alert), 9) one-line CLV note.
- Removed: Your bets by book (all RI anyway), Calibration, My model vs the closing line, Live model forward test, clean/old toggle (clean plays only, always).
- Dec 12 11:16 PM: he finds bets by sending RI app screenshots to Claude (doesn't use RI mode). Rule from now on: when logging a screenshot bet that Claude called PLAY/STRONG, set fromPick:true in mybets.json so the Report counts it as a page play.

## Dec 12 11:19 PM — he can bet any reputable book through a contact
- New fact: he has someone who places bets for him at any line, any reputable book. RI is still his main book (even-money -110..-101 deal).
- Rule given: check RI first; another book wins only when it's at least half a point better (or same line at a better price than RI's even money).
- On the list, waiting on GO: show "RI or via contact" on plays (best other book vs RI side by side) and track contact bets separately on the Report.
- Dec 12 11:21 PM — contact's book list (he picked): FanDuel, DraftKings, BetMGM, Caesars, ESPN BET, BetRivers, Bally Bet. NOT bet365, Fanatics, Bovada. RI (My Book) still his own.
- Tie-break: when RI and a contact book are about even, send it to RI (even-money deal).
- Build spec (waiting on GO): plays pick the best of RI vs contact books (contact book must be ≥ half point better, or a better price than RI's even money); Day ticket / slip to send in lists Game · Line · Risk · Odds · Book for each bet; Report tracks "via contact" bets separately from RI.
- Pinnacle stays the fair-line source for everything (not a book to bet). Unchanged.
- Ticket look (he chose): a PNG picture styled like a sportsbook app bet slip (navy header with count + date, each bet: selection + odds, market type, game + time, book tag (RI green / contact blue), RISK and TO WIN boxes; footer total risk + pays). Share button opens the phone share sheet to text it. RI to-win uses even money at -110..-101.
- Dec 12 11:25 PM change (newest wins): slip shows NO market labels (no "Spread"/"Total points"). The word "contact" never appears anywhere on the page or slip; just the book name (RI, DraftKings, FanDuel...). The "Contact only" toggle becomes "Hide RI bets". Report splits by book name, not "via contact".
- Dec 12 11:27 PM (newest wins): NO 'Hide RI bets' toggle. The slip picture always shows all bets together (RI and other books).
- Dec 12 11:28 PM (newest wins): RI and other-book bets are handled exactly the same everywhere (slip, My Bets, Report). The only difference is the book name label on each bet.

## v67 (Dec 12 11:45 PM) — his books, bet-slip picture, book labels, QB/usage fix (built)
- Books he can bet: RI (My Book / Caesars feed, even money -110..-101) + FanDuel, DraftKings, BetMGM, ESPN BET, BetRivers, Bally Bet (Caesars = RI's feed, so it's RI). Code: MYBOOKS, isRIName, isMyBook, bookLabel, effP (even money only at RI), bookTag.
- Plays list ("🎯 My books" mode, Simple mode): each side judged at every one of his books; another book replaces RI only if it's ≥1.5% EV better (ties → RI). Book tag on every play. "Still good at" only on RI plays.
- bestLine (slip/pending/Board "Best:"): only his books; same RI-wins-ties rule. profit() pays even money only at RI.
- "📤 Send slip" (was Day ticket): every open bet whose game hasn't started, sorted by time, one picture styled like a sportsbook slip (navy header with count + date, pick + odds, game · time, book tag RI green / others blue, RISK + TO WIN boxes, totals). No market words, never says "contact". Opens the phone share sheet; sending locks the bets.
- My Bets rows and Report "By book" table show the book label.
- fetch.py: nfl_last_starters() — QB = whoever threw most in the team's most recent game (from results/nfl.json + box score), cached in data/nfl_starters.json until new results. WR/TE/RB shares are per game played vs team per-game totals.
- Dec 12 11:35 PM — on the list, waiting on GO: one permanent tracking link (…/sharpside/?slip) instead of pictures. When he taps Send slip / marks placed, the page saves the bets to the repo (uses the existing one-time GitHub connection). The link shows open bets in bet-slip style with live scores, then W/L and the day's total; the rest of the page stays hidden. He sends it once; it updates on its own. Picture stays as a backup button.
- Dec 12 11:37 PM (newest wins) tracking link spec: shows HISTORY, not just today. Week buttons (Sat–Fri weeks: this week, last week, older). Inside a week, grouped by day; each bet shows the same info as the slip (pick, odds, game · time, book tag, risk, to win) plus its result (live score → W/L/P) and each day's total; week total at top.
- Dec 12 11:38 PM tracking link adds: each bet shows the time he placed it (time Send slip was tapped). Trustworthy/uneditable: the link page is view-only; bets go to an append-only log (data/ledger.json) — once a bet is in, it can't be changed or removed from the page; a correction is added as a new crossed-out/void entry, never a silent edit. Each entry carries its placed time; footer links to the GitHub history of the ledger so anyone can check nothing was changed after the fact.
- Dec 12 11:42 PM tracking link look: mockup shown (navy header 'Bet tracker' + 🔒 View only, week chips, record + up/down tiles, day headers with day total, each bet: pick + odds, game · time, book tag, Risk/Win, result pill (Open gray / live amber / W green / L red), 🕒 Placed time; 'Verify' button opens a small key popup EVERY time: green = bet added (good), red = something removed (shouldn't happen), 🕒 saved before game, ✓ grades filled in later = fine; then 'Open GitHub history' link.
- Dec 12 11:45 PM changes (newest wins): no week chips. Top shows THIS WEEK only; below it a 'History' list of past weeks (tap a week to open it). Tally = Money in / Money out / Up-down on settled bets, plus a line '$X riding · N open' for bets not graded yet. Verify key = only the two color rows: green = bet added (good), red = something removed (shouldn't happen).
- Dec 12 11:49 PM money display (newest wins): big number = RUNNING TOTAL since Dec 7 ($0 start), green ▲ up / red ▼ down. Under it: 'This week ▲ $X · Won $Y · Lost $Z' (won = profit on winning bets, lost = stakes lost; won − lost = week). '$X still riding' only when open bets. Days in history: 'Sat, Dec 12 · ▲ $18'. Pending his OK on won/lost wording.
- Dec 12 11:52 PM (newest wins): top-right corner = TOTAL like a balance since Dec 7 ($0): placing a bet subtracts its risk right away; a win adds back risk + winnings; push adds back risk. Under it '$X riding'. One continuous list (newest day first) until Fri Dec 18 — no weekly split yet; decide how to roll to next week then. Verify key: green/red rows only. Mockup approved pending his OK.
- Dec 12 11:55 PM picked: (4) past days collapsed (today open; older days show only their result until tapped), (5) live scores refresh on their own ~every minute while games are on. Plus a bar under the header: left = date dropdown listing every day (pick one to jump to it); right = 'This week' box with the week's numbers: bets placed, record, up/down. Not picked: record under total, trend line, beat-the-close check, link preview.
- Dec 12 11:55 PM correction (newest wins): the bar has TWO dropdowns side by side: [Day ▾] lists every day (jump to that day's bets) and [Week ▾] lists every Sat–Fri week (shows that week's bets day by day with the week's numbers: bets placed, record, up/down).
- Dec 12 11:57 PM (newest wins): NO folded past-days list. The page shows only the day picked in the Day dropdown (default today) or the week picked in the Week dropdown. Bet rows compact: 2 lines each (line 1: pick · odds · book tag · result pill; line 2: game · time · risk/win · placed time). All info kept.

## v68 (Dec 13 12:05 AM) — bet tracker link (built)
- Link: https://scorpsbaseballjb3.github.io/sharpside/tracker.html (view only; own home-screen icon tracker-180/512.png: green money book with $ (he picked option 2)).
- data/ledger.json = append-only log ({v, entries:[{id, t:"bet"|"void", ref, placed, saved, gid, lg, game, start, day, label, mk, side, line, listed, price, book, stake, player, stat, res, src}]}). Seeded from all 57 bets on record (src "records"; Dec 13 four have placed times). scripts/ledger.py only ADDS (existing ids ignored); .github/workflows/ledger.yml (dispatch input "bets") runs it and commits "Ledger: +N bet(s)". Fix a bet = add {t:"void", ref:id} + a new bet, never edit.
- Phone (index v68): Send slip, Mark placed and ＋ on RI/Simple lists queue bets to ss_ledq and dispatch ledger.yml with the saved GitHub token (same one the ↻ refresh uses); retries on load. "🔗 Copy tracker link" in the Send slip sheet.
- RULE: when Claude logs bets into mybets.json from screenshots, ALSO append them to data/ledger.json (python scripts/ledger.py '<json>') with placed time.
- Tracker page: corner Total = settled profit − open stakes (balance style), "$X riding"; Day ▾ and Week ▾ (Sat–Fri) dropdowns; week line (bets, record, up/down, open); 2-line rows (pick · odds · book tag · result pill / game · time · risk to win · 🕒 placed); grades itself from ESPN scoreboards (live, refresh every 60 s while live) with results/games.json fallback, props from props.json; even money only at RI. Verify → key (green added / red removed) + GitHub history link.
- One running list until Fri Dec 18; decide then how weeks roll.
- Dec 13 12:12 AM tracker redesign BUILT: clean white header with big total + '$X riding', two dropdowns, one week line, 2-line rows (pick · odds / game · time · book as plain text · placed time light gray), money block on right (B). Money block: open = '$15' + 'pays $30'; live = amber with score; win = green ONE number = risk + winnings ('$30' + 'paid'); loss = red '−$15' + 'lost'. Verify as small link at bottom.
- Dec 13 12:18 AM on the list, waiting on GO: (A) Verify uses GitHub's own save time and shows two lines: '✓ Nothing changed or removed' and '✓ Every bet saved before its game' (late saves in red); bets show GitHub save time. (B) Email receipt on every ledger save (no app for the other person): ledger.yml sends an email (subject 'N bets saved · time', bets list, GitHub save time). Needs repo secrets he sets himself: MAIL_USER (sending Gmail, ideally a spare), MAIL_PASS (Gmail app password — never send it to Claude), MAIL_TO (recipient). No ntfy for them.
- Dec 13 12:21 AM: email receipts DROPPED (too confusing). The texted Send-slip picture is the other person's timestamped receipt. Still on the list: (A) Verify v2 with GitHub save times + 'every bet saved before its game' check.
- Dec 13 12:30 AM BUILT (tracker): Verify shows 3 checks — ✓ nothing changed or removed (every ledger commit compared), ✓ every bet saved before its game (GitHub commit time vs game start; 'records' carried-over bets excluded and counted), ✓ matches what you saw last time (viewer's phone copy in localStorage tr_seen, never overwritten; red banner on the page if a seen bet changes/disappears). Key = green all good / red something changed. 'ⓘ How it works' button (starts closed) flips between bets and a short visual key; '← Back to bets' returns. Badges: not built — iOS web apps can only badge with web push (needs a push server + viewer allowing notifications); revisit if wanted.
- Dec 13 12:35 AM on the list, waiting on GO: remove the Send slip popup/picture. Every ＋ adds a bet as WAITING (not sent). In My Bets each waiting bet has two buttons: 'Wait' (stays, follows best line) and '🔒 Lock in'. Lock in opens an in-page 'Are you sure?' (bet, book, odds, risk; 'This can't be changed') with Cancel / Lock in; only then it's marked placed and saved to the ledger/tracker. Locked bets show a lock and lose the edit/delete buttons.
- Dec 13 12:37 AM (newest wins): waiting bets show only '🔒 Lock in' (no Wait button); its confirm has Cancel / Lock in. Add 'Lock in all (N)' at top of My Bets: THREE confirms in a row (1: list of all bets + total; 2: 'Sure? These can't be changed'; 3: 'Last chance: lock in N bets for $X?').
- Dec 13 12:40 AM BUILT v69: Send slip button/picture removed from the slip bar (code kept, unused). Every add (＋ on plays, RI/Simple lists, prop sheet, manual Log a bet) = waiting (pending); manual/prop adds have hold:true so they keep his typed number. Waiting bets show '⏳ Waiting' + '🔒 Lock in' (confirm: Cancel left / Lock in right). 'Lock in all (N)' at top of My Bets with 3 confirms; the OK button switches sides (right, left, right). Locking = lockBets + sendLedger (tracker). Locked bets have no ✕ (W/L/P grading stays). Tested: one lock + lock-all 3 steps, queue fills, no delete on locked.
- Tracker link status: done (ledger, clean look, verify 3 checks, phone copy, How it works). Needs his phone's GitHub token connected (↻ once) for locked bets to reach the tracker.
- LATER (noted): notification badges on the tracker = needs web push server + viewer allowing notifications.
- Dec 13 12:52 AM tracker tap fixes: Verify opens/closes from its button, tapping the popup, or tapping anywhere outside (dim backdrop); all buttons touch-action manipulation + no text select. 'How it works' section = one live '✓ Verified' badge (checks run quietly on load). Tested open/close, How it works toggle x4, day/week dropdowns.
- Dec 13 12:55 AM: tracker shows/loads ONLY the betting record (pick, line, odds, book, when locked, risk, paid/lost, game/time, scores, totals). Ledger has no EV/tier/fair/model fields; tracker no longer loads games.json (scores from ESPN + plain results files only). Keep it that way.
- Dec 13 1:05 AM tracker look (picking, not built): sportsbook bet-history cards (status badge OPEN/LIVE/WON/LOST, pick + odds big, slim matchup line with REAL ESPN team logos + abbreviations + game time/Final, RISK | PAYOUT/PAID boxes, book + locked time), Open/Settled tabs + day dropdown, total card on top. NO live score box. Color theme not chosen yet (options: light, night blue, black+green, navy+red).
- Dec 13 1:06 AM: theme 2 (night blue) picked for now, lukewarm — colors easy to swap; he may send a screenshot of colors he likes.
- Dec 13 1:15 AM BUILT tracker redesign: night-blue theme (CSS vars --page #0a1424, --card #132238, --acc #1f7aff, --tot #4cc3ff, won #3ddc97, lost #ff6b6b, live #ffb547). Top card: MY BETS · TOTAL big number + chips ($ riding, Week ▲/▼, ✓ Verified live), ⓘ How it works. Tabs Open (n) / Settled; Settled has Day ▾ / Week ▾ + summary line + day headers. Sportsbook cards: status badge, book · 🕒 locked time, pick + odds, matchup with real ESPN logos + abbreviations (falls back to the game name if ESPN data missing), game time/Live/Final, RISK | PAYOUT/PAID. No live score box. Logos/scores from ESPN scoreboards (cached per league+day).
- Dec 13 1:11 AM: settled cards show the final score on the matchup line (winner's score bold), e.g. TENN 71 @ PUR 69 · Final. Open/live unchanged.
- Dec 13 1:19 AM v70: Simple mode REMOVED. v71 BUILT: tap any play on Plays → game details card slides up as a sheet (lines, fair, RI targets, injuries, weather, checker); tap outside to close, stays on Plays.
- Dec 14 12:30 PM BUG FIXED: two lock-ins 1 s apart (Vermont -3.5 + Lipscomb PK, Sun 11:06 AM) ran two ledger saves at once; the second push raced and Lipscomb PK was lost (run 49131909511 log shows it was received). Restored it with src:"recovered" + original placed time; tracker Verify counts it as "restored after a failed save", not late. ledger.yml now resets to fresh main and re-applies before every push attempt (8 tries), so concurrent saves can't drop a bet.
- v72: My Bets totals exclude waiting (unlocked) bets and show exact cents (no $5 rounding) so they match the tracker.
- Dec 14 12:35 PM v73: every locked bet in My Bets shows its tracker status: '✓ Tracker' (in ledger.json), '⏳ Saving…' (locked < 5 min ago), or '⚠️ Not on tracker · Retry' (bets locked since Dec 13 15:00Z only). Page loads data/ledger.json with each data refresh; lockBets stamps lockedAt.
- Dec 14 12:41 PM: tracker first-visit note ('👋 Hi Coach!' + 5 lines + Got it), shows once per phone (localStorage tr_hello).
- Dec 14 12:45 PM v74: NO BETS AFTER A GAME STARTS. Phone hides Lock in once a bet's game started (shows '⛔ Game started — can't lock in'; Lock in all skips them). ledger.py refuses any bet whose start time has passed by GitHub's clock (src "recovered" exempt). Tracker note adds: 🕒 time locked in, ⛔ can't be added once a game starts, 🏦 shows the sportsbook the line came from.

## Dec 16 11:06 AM — page touch-up votes (waiting on GO)
- YES: (1) tap any row on Plays (incl. team totals/props/watch) → game card sheet; (2) sport chips filter every section on Plays; (3) Plays defaults to My books but KEEP an All books option; (4) one header menu for search/line checker/refresh; (5) game card: pick, fair, RI targets first, model/line movement behind More details; (6) bigger tap targets; (8) remove Team totals section on Plays; (10) remove Page's record + Report card panels from My Bets (Report has them); (11) delete unused Send-slip picture code.
- NO: (7) night-blue restyle, (9) remove bets-vs-money bars.
- Dec 16 11:23 AM also YES: (12) 🔒 Lock in right on the Plays row after ＋ (same confirm); (14) started games drop off Plays; (15) Plays grouped by start time (tonight first, times shown, then tomorrow); (17) clear 'Lines: X min ago' freshness line. NO: (13) bet counter, (16) alerts open game.
- Dec 16 11:26 AM also YES: (19) badge on My Bets tab with waiting-to-lock count; (20) tap top bar → scroll to top; (22) swipe left/right to switch tabs. NO: (18) reopen last tab, (21) search opens card.
- Dec 16 11:28 AM also YES: (24) pull-down also triggers a fresh line pull (like ↻); (25) Board shows only games not started, with a 'Finished' toggle; (27) instant open from last-loaded data while new numbers load. NO: (23) undo, (26) plays-only Board filter.
- Dec 16 11:29 AM also YES: (28) Report trimmed to beat-the-close bar, your record, weekly PDF button; rest under 'More'; (29) slip bar = one thin '⏳ N waiting · Lock in' line that jumps to them; (30) A / A+ text size switch; (31) one-line 'what changed' popup after each version update. FULL BUILD LIST: 1,2,3,4,5,6,8,10,11,12,14,15,17,19,20,22,24,25,27,28,29,30,31.
- Dec 16 11:30 AM: (22) swipe between tabs DROPPED. Build in TWO passes. Pass 1 (Plays + game card): 1,2,3,5,8,12,14,15,17. Pass 2 (navigation + cleanup): 4,6,10,11,19,20,24,25,27,28,29,30,31.
- Dec 16 11:50 AM PASS 1 BUILT (v75): Plays → tap anywhere on a play/watch row opens the game card sheet (buttons excluded); sport chips filter the My books list + watch list; started games drop off (notStarted = pre and start time not passed); My books list sorted by start time with TODAY/TOMORROW headers and 🕒 time sub-headers (best first within a time); ＋ turns into '🔒 Lock in' on the row (same confirm) then '🔒 Locked' (rowAction/betFor); All books rows get the same Lock in; 'Show plays at other books' button removed (All books toggle kept); '● Lines: X min ago' line (green ≤7, amber ≤20, red older); Team totals sections + card team-total strip removed; game card order = verdict + Fair/Market grid (factsLite), line checker + RI targets, injuries, Log button; model cells, line movement, vs market, props, buy tag under More details. Fixed v74 name clash (gameStarted → betStarted for bets).
- PASS 2 still to build: 4,6,10,11,19,20,24,25,27,28,29,30,31.
- Dec 16 11:40 AM bug sweep: no duplicate function/const names; simulated every tab × sport, all books + days, every game card open+More, 40 game sheets, line checker, log sheet, report periods, My Bets days, lock-all, tracker (hello, Settled, every week/day, How it works, Verify) — 0 JS errors. Line refresh every 5 min confirmed (2–6 AM sleep as designed; 'cancelled' runs are the normal handoff). Nightly RI alert (Dec 15), weekly (Sat Dec 12), morning recap (Dec 16) all fired.

## Dec 16 11:40 AM — RULE CHANGE (newest wins): even money at EVERY book
- He can bet ANY book except Bovada (via his contact), and ANY book pays him EVEN MONEY on -110 to -101. RI is still his main book; ties go to RI.
- v76: MYBOOKS = FanDuel, DraftKings, BetMGM, ESPN BET, BetRivers, Bally Bet, bet365, Fanatics (+ RI/Caesars feed). Bovada never. effP = emv at every book; riPlays judges every book with even money; tracker pay() even money at every book. My books / All books switch REMOVED — one list (RIONLY always true, ss_rionly cleared). Pinnacle is still only the fair line.
- Follow-up idea (not built): nightly 11 PM alert still scans RI (Caesars) only.
- Dec 16 11:55 AM v77: Plays list = ★ STRONG PLAYS section first (all sports, by start time), then every other play grouped by sport (NFL, NBA, CBB, CFB) and by time. Each row shows 🕒 time (day name if not today).
- Dec 16 2:40 PM v78: tiers raised (newest wins): PLAY = +3% EV (spreads and totals, also team totals), STRONG = +6% EV — page (bcEval) and fetch.py (thr_of, strong, team totals, RI nightly alert now STRONG-only ≥6%). Reason: even money at every book made +4% STRONG too easy (39 STRONGs). After change: 16 STRONG / 28 PLAY across today+tomorrow.
- Dec 16 2:45 PM v79: PLAY bar raised to +4% EV (newest wins; STRONG stays +6%). Page bcEval, fetch.py thr_of, team totals, ri_plays floor.
- Dec 16 2:42 PM v80: STRONG section sorted by strength (biggest EV first); other plays still by sport then time.
- Dec 16 2:55 PM v81 PASS 2 done:
  - ☰ header menu (search, parlay checker, refresh, A / A+ text size [ss_big, body.big zoom 1.12], how it works) replaces 🔍🧮↻? buttons
  - bigger tap targets (hbtn 40px, chips, bet action buttons, skip, tabs)
  - My Bets: Page's record + Report card panels removed; Send-slip/ticket code deleted
  - My Bets tab badge = waiting count; thin slip bar "⏳ N waiting · $X · 🔒 Lock in" (only when waiting bets)
  - tap header background = scroll to top
  - opening page (or pull-down in home-screen app mode, custom pull-to-refresh) asks GitHub for fresh lines if data >6 min old (firstPull)
  - Board shows only games not started; "Started / finished" chip shows the rest (boardFin)
  - instant open: games/closes/plays saved in Cache Storage "ss-data", bootCache() draws them before fresh load
  - Report: CLV bar, period chips, Your bets record, weekly PDF; rest under "📊 More stats" (repMore)
  - one-line "what's new" toast after updates (WHATSNEW, ss_seenv)
  - Plays game popup: sticky "✕ Close" bar on top, Close button at bottom, swipe down to close
  - guide text updated to STRONG 6% / PLAY 4%
- Dec 16 2:50 PM v82: Plays tab grouped by day (📅 Today / Tomorrow / weekday). Inside each day: ★ STRONG best edge first, then other plays by sport, then time.
- Dec 16 2:58 PM v83: Plays card tap handled first in a capture listener (always opens the game popup). Game popup: big white '✕ Close' pill floating above it (#gsx, .sheet.gs), popup max 78vh so the dark area above can be tapped to close; sticky top ✕, bottom ✕ and swipe-down still there.
- Dec 16 10:05 PM v84: 🎲 PARLAY BUILDER (replaces old 🧮 checker; PBOOST removed). Open: "🎲 Make a parlay" button on Plays, or ☰ menu.
  - Sportsbook-style sheet: Moneyline (default) / Spread / Total tabs; games by day; each side shows best price at any of his books (bestLine), book, edge badge (+x.x%, ★ if STRONG), yellow "no edge", "too short" (ML favs < -250 blocked), ⛔ Clemson / Memphis football blocked.
  - Quick builds: 🛡️ Safest (highest hit chance) / 💰 Biggest edge, 2/3/4 legs; pool chips ★ STRONG / ★+✓ PLAY / Any edge. One leg per game (tapping other side swaps).
  - Sticky slip: legs ✕, warnings, ODDS / HITS / EDGE / PAYS, $5/$10, ＋ Save (waiting bet) or 🔒 Lock in (normal lockOne confirm). -110..-101 legs pay even. Mixed books OK.
  - Bet object: mk "parlay", book "Parlay", legs[] {gid,lg,game,start,mk,side,line,listed,book,label}, gid = earliest leg, hold:true, payDec. Counts as 1 bet toward cap. No lock-in once ANY leg started (betStarted). Grading: any leg L = L; ties drop the leg; payDec recalculated.
  - Ledger: ledger.py KEEP has "legs" (sanitized); entry start = earliest leg start.
  - Tracker: parlay card "🎲 N-leg parlay" with each leg ✅/❌/➖/🔴/⚪, book, game, score; pays product of leg prices; scores loaded per leg.
  - Fix: Plays day groups sort by game start (dayKey is MM/DD/YYYY).
- Dec 16: ROI check — his ledger bets 79 (40-38-1) +$70 on $1,305 = +5.4%; page plays 237 (118-114) +$38 = +1.3%. Both already paid at even money. Gap is within luck for this sample size.
- Dec 16 10:00 PM v85: parlay ML favorite cap moved to -350 (was -250; newest wins).
- Dec 16 10:00 PM CHECKPOINT (Coach's decision): page plays so far 237 → 118-114, +$38 (+1.3%); STRONG 47-48 (even), PLAY 64-61; beat close 165 / worse 7 / avg +0.75 pts. Plan: keep flat $10/$15 + 8-bet cap. Re-check about every 300 more plays: if money starts matching CLV → consider bigger stakes; if still ~even while beating close → revisit STRONG bar / books. Bring this up when the sample grows.
- Dec 17 12:25 PM v86: Report top bar relabeled "Page's plays · beat the close" + note (page posted line vs close; his bets are in the table).
- Dec 17 4:40 PM v87: bad-price filter. A book whose no-vig price is >8 pts off the median of other books at the same number is ignored (page bookOdd in bestLine + riPlays; fetch.py _odd in pick candidates). Plays with >15% EV are dropped from Plays (no more CHECK rows). Game details show '⚠️ BetMGM spread price looks wrong — ignored'. Trigger: BetMGM Thunder -2.5 +155 (real -115).
- Dec 17 11:30 PM v88: My Bets day toggle hardened — each bet row drawn in try/catch (a bad bet shows '⚠️ couldn't draw' instead of breaking the whole list); errors saved to ss_lasterr and shown as 'Last glitch' in ☰ menu. Joe reported Friday Dec 18 group wouldn't open (couldn't reproduce). Note: ledger has Timberwolves -2 at Bovada (he doesn't bet Bovada).
- Dec 17 11:35 PM v89: Plays rows: waiting bet shows '🔒 Lock in' + '✕ Remove' (tap twice: 'Tap again'). Locked bets still can't be removed. Fixed: buttons inside a play card no longer fall through to 'go to Board'.
- Dec 17 11:30 PM v90: My Bets days = one open at a time (tap a day opens it and closes the others; tap the open day closes it). Day tap handled first in capture listener; page keeps the tapped header in place. touch-action:manipulation on buttons/cards/day headers so quick taps aren't eaten by iPhone double-tap zoom.
- Dec 17 11:40 PM v91: My Bets day open/close no longer redraws the page — all days are drawn once (.dayb hidden/shown), tap just shows/hides (instant on phone). Still one day open at a time.
- Dec 18 12:15 AM v92 SMOOTHNESS PASS: render() only swaps #main when the HTML actually changed (m._html) — no flicker, logos don't reload, background 5-min/90-sec updates do nothing if nothing changed. Background redraws also wait 2s after any scroll (not just touches). Report 'More stats' = show/hide (no redraw). Tap test: every visible button/chip/day header/toggle on all 4 tabs tapped on iPhone-size screen — all responded, none slow, 0 errors.
- Dec 18 5:00 PM: fetch.py recent_offers() adds g.rb to games.json for the GROUP TRACKER (best price per side+line at LEGAL books over last 15 min; skips odd books, alt lines >1.5 pts spread/>3 total from median, and spread/total prices outside ±250). Group tracker lives in keepclaudegoing/group-tracker (Code.gs + index.html), separate from Sharp Side.
