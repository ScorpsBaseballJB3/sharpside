#!/usr/bin/env python3
"""Sharp Side data puller.

Runs on GitHub Actions (stdlib only). Pulls lines from Pinnacle's website feed
(falls back to ESPN when blocked), ESPN schedules/scores/injuries/weather,
fits team ratings from this season's results, and writes data/*.json for the page.

Modes:
  full     - morning refresh: update results, ratings, every league's games
  pregame  - refresh only leagues with a game starting in ~60-120 minutes
  auto     - full at 7 AM ET (or when no data yet), otherwise pregame
"""
import json, math, os, sys, time, re, urllib.request, urllib.error
import datetime as dt
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
UTC = dt.timezone.utc
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")

LEAGUES = {
    "nfl": dict(name="NFL", path="football/nfl", pin=889, sigma=13.5, tsigma=10.0, hfa=1.5,
                cap=24, half=70, start="2026-09-01", groups=None, thresh=3.5, days=8, injuries=True),
    "nba": dict(name="NBA", path="basketball/nba", pin=487, sigma=12.0, tsigma=17.0, hfa=2.0,
                cap=25, half=35, start="2026-10-18", groups=None, thresh=5.0, days=2, injuries=True),
    "cbb": dict(name="College Basketball", path="basketball/mens-college-basketball", pin=493,
                sigma=11.0, tsigma=15.0, hfa=3.0, cap=30, half=35, start="2026-11-01", groups="50",
                thresh=5.0, days=2, injuries=False),
    "cfb": dict(name="College Football", path="football/college-football", pin=880, sigma=16.0,
                tsigma=13.0, hfa=2.5, cap=28, half=70, start="2026-08-22", groups="80",
                thresh=6.0, days=8, injuries=False),
}

ESPN = "https://site.api.espn.com/apis/site/v2/sports"
PIN = "https://guest.api.arcadia.pinnacle.com/0.1"
PIN_KEY = "CmX2KcMrXuFmNg6YFbmTxE0y9CIrOi0R"  # the key Pinnacle's own public website sends
EVEN_MONEY = True  # Coach (Dec 10): any price -110 or better (-110..-101) pays him +100
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"

LOG = []
CLOSES = {}
def log(*a):
    s = " ".join(str(x) for x in a)
    print(s, flush=True)
    LOG.append(s)

# ---------------------------------------------------------------- http
def get_json(url, headers=None, tries=3):
    h = {"User-Agent": UA, "Accept": "application/json"}
    h.update(headers or {})
    err = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=h)
            with urllib.request.urlopen(req, timeout=25) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            err = e
            if e.code in (401, 403, 404, 451):
                break
        except Exception as e:  # noqa
            err = e
        time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"{url} -> {err}")

def http_get(url, headers=None, tries=2):
    h = {"User-Agent": UA}; h.update(headers or {})
    err = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=25) as r:
                return r.read()
        except Exception as e:  # noqa
            err = e; time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"{url} -> {err}")

def load(name, default):
    p = os.path.join(DATA, name)
    if os.path.exists(p):
        try:
            with open(p) as f:
                return json.load(f)
        except Exception:
            pass
    return default

def save(name, obj):
    p = os.path.join(DATA, name)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        json.dump(obj, f, separators=(",", ":"))

# ---------------------------------------------------------------- math
def ncdf(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))

def ninv(p):
    p = min(max(p, 1e-6), 1 - 1e-6)
    lo, hi = -8.0, 8.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if ncdf(mid) < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2

def dec(am):
    if am is None:
        return None
    am = float(am)
    return 1 + am / 100 if am > 0 else 1 + 100 / abs(am)

def implied(am):
    d = dec(am)
    return 1 / d if d else None

def devig(a, b):
    """Power-method no-vig probability of side a (handles favorite/longshot bias)."""
    pa, pb = implied(a), implied(b)
    if not pa or not pb:
        return None
    if pa + pb <= 1:
        return pa / (pa + pb)
    lo, hi = 1.0, 3.0
    for _ in range(60):
        k = (lo + hi) / 2
        if pa ** k + pb ** k > 1:
            lo = k
        else:
            hi = k
    k = (lo + hi) / 2
    return pa ** k / (pa ** k + pb ** k)

def num(x):
    try:
        if x is None or x == "":
            return None
        s = str(x).strip().lower()
        if s in ("even", "ev", "pk", "pick"):
            return 0.0
        s = s.lstrip("ou")
        return float(s)
    except Exception:
        return None

# ---------------------------------------------------------------- rules
def rule_flag(lg, home, away):
    return None  # rules removed Dec 8 at Coach's request — the model decides
    for t in (home, away):
        loc = (t.get("loc") or t.get("name") or "").lower()
        if "clemson" in loc:
            return "Clemson game - your rule: no Clemson bets"
        if lg == "cfb" and loc.startswith("memphis"):
            return "Memphis football - your rule: no Memphis football bets"
    return None

# ---------------------------------------------------------------- ESPN
def sb_url(L, day):
    u = f"{ESPN}/{L['path']}/scoreboard?dates={day:%Y%m%d}&limit=500"
    if L["groups"]:
        u += f"&groups={L['groups']}"
    return u

def team_of(c):
    t = c.get("team", {})
    rec = (c.get("records") or [{}])[0].get("summary") if c.get("records") else None
    rank = (c.get("curatedRank") or {}).get("current")
    return dict(id=str(t.get("id")), name=t.get("displayName"), short=t.get("shortDisplayName"),
                loc=t.get("location"), nick=t.get("name"), abbr=t.get("abbreviation"),
                logo=t.get("logo"), color=t.get("color"), alt=t.get("alternateColor"), record=rec,
                rank=rank if rank and rank < 99 else None)

def parse_odds(o, home, away):
    if not o:
        return None
    out = dict(book=(o.get("provider") or {}).get("name") or "ESPN")
    # spread from home team's view
    sp = None
    det = (o.get("details") or "").strip()
    m = re.match(r"^([A-Za-z0-9&.\-' ]+?)\s+([+-]?\d+(?:\.\d+)?)$", det)
    if det.upper() in ("EVEN", "PK"):
        sp = 0.0
    elif m:
        ab, v = m.group(1).strip().upper(), float(m.group(2))
        if ab == (home.get("abbr") or "").upper():
            sp = v
        elif ab == (away.get("abbr") or "").upper():
            sp = -v
    ps = o.get("pointSpread") or {}
    if sp is None:
        sp = num(((ps.get("home") or {}).get("close") or {}).get("line"))
    if sp is None and o.get("spread") is not None:
        sp = num(o.get("spread"))
    out["sp"] = sp
    out["sp_open"] = num(((ps.get("home") or {}).get("open") or {}).get("line"))
    ho, ao = o.get("homeTeamOdds") or {}, o.get("awayTeamOdds") or {}
    out["sp_h_price"] = num(ho.get("spreadOdds")) or num(((ps.get("home") or {}).get("close") or {}).get("odds"))
    out["sp_a_price"] = num(ao.get("spreadOdds")) or num(((ps.get("away") or {}).get("close") or {}).get("odds"))
    tot = o.get("total") or {}
    out["tot"] = num(o.get("overUnder")) or num(((tot.get("over") or {}).get("close") or {}).get("line"))
    out["tot_open"] = num(((tot.get("over") or {}).get("open") or {}).get("line"))
    out["o_price"] = num(o.get("overOdds")) or num(((tot.get("over") or {}).get("close") or {}).get("odds"))
    out["u_price"] = num(o.get("underOdds")) or num(((tot.get("under") or {}).get("close") or {}).get("odds"))
    ml = o.get("moneyline") or {}
    out["ml_h"] = num(ho.get("moneyLine")) or num(((ml.get("home") or {}).get("close") or {}).get("odds"))
    out["ml_a"] = num(ao.get("moneyLine")) or num(((ml.get("away") or {}).get("close") or {}).get("odds"))
    if out["sp"] is None and out["tot"] is None and out["ml_h"] is None:
        return None
    return out

def parse_event(ev):
    comp = (ev.get("competitions") or [{}])[0]
    cs = {c.get("homeAway"): c for c in comp.get("competitors", [])}
    if "home" not in cs or "away" not in cs:
        return None
    home, away = team_of(cs["home"]), team_of(cs["away"])
    st = (comp.get("status") or ev.get("status") or {}).get("type", {})
    g = dict(id=str(ev.get("id")), start=ev.get("date"), home=home, away=away,
             neutral=bool(comp.get("neutralSite")), state=st.get("state"),
             completed=bool(st.get("completed")), status=st.get("shortDetail"),
             hs=num(cs["home"].get("score")), as_=num(cs["away"].get("score")),
             note=((comp.get("notes") or [{}])[0].get("headline") if comp.get("notes") else None),
             venue=(comp.get("venue") or {}).get("fullName"),
             city=((comp.get("venue") or {}).get("address") or {}).get("city"),
             vstate=((comp.get("venue") or {}).get("address") or {}).get("state"),
             indoor=(comp.get("venue") or {}).get("indoor"),
             tv=", ".join(b.get("names", [""])[0] for b in comp.get("broadcasts", []) if b.get("names")) or None)
    w = comp.get("weather") or ev.get("weather")
    if w:
        g["weather"] = dict(text=w.get("displayValue"), temp=w.get("temperature") or w.get("highTemperature"))
    g["odds"] = parse_odds((comp.get("odds") or [None])[0], home, away)
    return g

def espn_day(L, day):
    try:
        js = get_json(sb_url(L, day))
    except Exception as e:
        log("  ESPN fail", day, e)
        return []
    out = []
    for ev in js.get("events", []):
        g = parse_event(ev)
        if g:
            out.append(g)
    return out

def espn_injuries(L):
    if not L["injuries"]:
        return {}
    try:
        js = get_json(f"{ESPN}/{L['path']}/injuries")
    except Exception as e:
        log("  injuries fail", e)
        return {}
    out = {}
    for t in js.get("injuries", []):
        lst = []
        for i in t.get("injuries", []):
            a = i.get("athlete") or {}
            stt = i.get("status") or (i.get("type") or {}).get("description")
            if not stt or stt.lower() in ("active",):
                continue
            lst.append(dict(p=a.get("displayName"), pos=((a.get("position") or {}).get("abbreviation")),
                            s=stt, c=(i.get("shortComment") or "")[:160]))
        out[str(t.get("id"))] = lst
        if t.get("displayName"):
            out[t["displayName"]] = lst
    return out

# ---------------------------------------------------------------- team-name matching
SYN = {"uconn": "connecticut", "ole miss": "mississippi", "umass": "massachusetts", "unlv": "nevada las vegas",
       "lsu": "louisiana state", "usc": "southern california", "ucf": "central florida", "smu": "southern methodist",
       "tcu": "texas christian", "byu": "brigham young", "vcu": "virginia commonwealth", "utep": "texas el paso",
       "utsa": "texas san antonio", "fiu": "florida international", "fau": "florida atlantic",
       "nc state": "north carolina state", "pitt": "pittsburgh", "uab": "alabama birmingham",
       "ucla": "california los angeles", "umbc": "maryland baltimore county", "uic": "illinois chicago",
       "liu": "long island university", "siue": "siu edwardsville", "ualr": "little rock", "ul monroe": "louisiana monroe",
       "louisiana lafayette": "louisiana", "miami fl": "miami", "miami florida": "miami", "miami oh": "miami ohio",
       "app state": "appalachian state", "etsu": "east tennessee state", "mtsu": "middle tennessee",
       "middle tennessee state": "middle tennessee", "sfa": "stephen f austin", "csun": "cal state northridge",
       "uc san diego": "california san diego", "usc upstate": "south carolina upstate", "unc": "north carolina",
       "st johns": "saint johns", "st marys": "saint marys", "st josephs": "saint josephs", "st bonaventure": "saint bonaventure",
       "st peters": "saint peters", "st thomas": "saint thomas", "st francis pa": "saint francis pa",
       "texas a and m corpus christi": "texas a and m cc", "southeastern louisiana": "se louisiana",
       "seattle u": "seattle", "omaha": "nebraska omaha", "iu indy": "iu indianapolis", "iupui": "iu indianapolis",
       "detroit": "detroit mercy", "purdue fort wayne": "fort wayne", "east texas a and m": "texas a and m commerce"}

def norm(s):
    s = (s or "").lower().replace("&", " and ").replace("'", "").replace(".", "")
    s = re.sub(r"\(([^)]*)\)", r" \1 ", s)
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    s = " ".join(s.split())
    s = re.sub(r"^st ", "saint ", s)
    s = re.sub(r" st$", " state", s)
    s = re.sub(r" st ", " state ", s)
    return SYN.get(s, s)

def aliases(t):
    out = set()
    for k in ("name", "short", "loc"):
        if t.get(k):
            out.add(norm(t[k]))
    if t.get("loc") and t.get("nick"):
        out.add(norm(f"{t['loc']} {t['nick']}"))
    if t.get("abbr"):
        out.add(norm(t["abbr"]))
    return {a for a in out if a}

def name_match(pname, al):
    p = norm(pname)
    if not p:
        return False
    if p in al:
        return True
    for a in al:
        if len(a) >= 4 and len(p) >= 4 and (p.startswith(a + " ") or a.startswith(p + " ")):
            return True
    return False

# ---------------------------------------------------------------- FanDuel player props (free, no key; DraftKings blocks GitHub)
FD_AK = "FhMFpcPWXMeyZxOx"
FD_TABS = {"nfl": ["passing-props", "receiving-props", "rushing-props"],
           "nba": ["player-points", "player-rebounds", "player-assists", "player-threes", "player-combos"]}
FD_STAT = {"receiving yds": "Receiving Yards", "total receptions": "Receptions", "receptions": "Receptions", "rushing yds": "Rushing Yards",
           "passing yds": "Passing Yards", "passing tds": "Touchdown Passes", "rush attempts": "Rush Attempts", "rushing attempts": "Rush Attempts",
           "pass completions": "Pass Completions", "pass attempts": "Pass Attempts", "passing attempts": "Pass Attempts",
           "points": "Points", "rebounds": "Rebounds", "assists": "Assists", "made threes": "Threes Made", "threes": "Threes Made",
           "3-pointers made": "Threes Made", "pts + reb + ast": "Pts & Rebs & Asts", "points + rebounds + assists": "Pts & Rebs & Asts",
           "interceptions": "Interceptions", "rushing + receiving yds": "Rush + Rec Yards"}

def pnorm(n):
    n = re.sub(r"[^a-z ]", "", (n or "").lower().replace(".", ""))
    return " ".join(w for w in n.split() if w not in ("jr", "sr", "ii", "iii", "iv"))

def fanduel_props(key, now):
    if key not in FD_TABS:
        return []
    sport = {"nfl": "nfl", "nba": "nba"}[key]
    base = "https://sbapi.nj.sportsbook.fanduel.com/api"
    hdr = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
    js = get_json(f"{base}/content-managed-page?page=CUSTOM&customPageId={sport}&_ak={FD_AK}&timezone=America%2FNew_York", hdr, tries=2)
    att = js.get("attachments", {})
    evs = att.get("events", {})
    game_ids = {m.get("eventId") for m in att.get("markets", {}).values() if m.get("marketType") == "MATCH_HANDICAP_(2-WAY)"}
    out = []
    for eid in game_ids:
        ev = evs.get(str(eid)) or {}
        nm, st = ev.get("name") or "", ev.get("openDate")
        if " @ " not in nm or not st:
            continue
        try:
            hrs = (dt.datetime.fromisoformat(st.replace("Z", "+00:00")) - now).total_seconds() / 3600
        except Exception:
            continue
        if hrs < -1 or hrs > 40:
            continue
        away, home = nm.split(" @ ", 1)
        props = {}
        for tab in FD_TABS[key]:
            try:
                j = get_json(f"{base}/event-page?_ak={FD_AK}&eventId={eid}&tab={tab}", hdr, tries=1)
            except Exception:
                continue
            for m in (j.get("attachments", {}).get("markets", {}) or {}).values():
                mn = m.get("marketName") or ""
                if " - " not in mn or "alt " in mn.lower() or "1st" in mn.lower() or "qtr" in mn.lower() or "half" in mn.lower():
                    continue
                player, stat = mn.split(" - ", 1)
                stat = FD_STAT.get(stat.strip().lower())
                if not stat:
                    continue
                o = u = line = None
                for r in m.get("runners", []):
                    rn = (r.get("runnerName") or "").lower()
                    try:
                        price = r["winRunnerOdds"]["americanDisplayOdds"]["americanOdds"]
                    except Exception:
                        price = None
                    if rn.endswith(" over"):
                        o, line = price, r.get("handicap")
                    elif rn.endswith(" under"):
                        u = price
                if o and u and line:
                    props[(pnorm(player), stat)] = dict(p=player.strip(), s=stat, line=line, o=o, u=u)
        if props:
            out.append(dict(home=home, away=away, start=st, props=list(props.values())))
    log(f"  fanduel props: {len(out)} games, {sum(len(x['props']) for x in out)} props")
    return out

FD_PAGE = {"nfl": "nfl", "nba": "nba", "cbb": "ncaab", "cfb": "ncaaf"}

def fanduel_lines(key, now):
    """FanDuel's own spreads/totals/moneylines (Action Network's FanDuel copy can lag the app)."""
    if key not in FD_PAGE:
        return []
    base = "https://sbapi.nj.sportsbook.fanduel.com/api"
    hdr = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
    js = get_json(f"{base}/content-managed-page?page=CUSTOM&customPageId={FD_PAGE[key]}&_ak={FD_AK}&timezone=America%2FNew_York", hdr, tries=2)
    att = js.get("attachments", {})
    evs, mkts = att.get("events", {}), att.get("markets", {})
    by_ev = {}
    for m in mkts.values():
        mt = (m.get("marketType") or "").upper()
        mn = (m.get("marketName") or "").lower()
        if m.get("inPlay") or any(w in mn for w in ("half", "quarter", "1st", "2nd", "alt", "team total", "period")):
            continue
        kind = ("sp" if mt == "MATCH_HANDICAP_(2-WAY)" else "tot" if mt in ("TOTAL_POINTS_(OVER/UNDER)", "TOTAL_POINTS_(OVER/UNDER)_") or (mt.startswith("TOTAL_POINTS") and "OVER" in mt)
                else "ml" if mt in ("MONEY_LINE", "MONEYLINE") else None)
        if kind and m.get("eventId") is not None:
            by_ev.setdefault(str(m["eventId"]), {}).setdefault(kind, m)
    def odds(r):
        try:
            return float(r["winRunnerOdds"]["americanDisplayOdds"]["americanOdds"])
        except Exception:
            return None
    out = []
    for eid, mk in by_ev.items():
        ev = evs.get(eid) or {}
        nm, st = ev.get("name") or "", ev.get("openDate")
        sep = " @ " if " @ " in nm else (" v " if " v " in nm else None)
        if not sep or not st:
            continue
        try:
            hrs = (dt.datetime.fromisoformat(st.replace("Z", "+00:00")) - now).total_seconds() / 3600
        except Exception:
            continue
        if hrs < -0.1 or hrs > 48:      # pregame only
            continue
        away, home = [x.strip() for x in nm.split(sep, 1)]
        if "(" in away or "(" in home:   # women's "(W)" and virtual/sim games
            continue
        b = dict(book="FanDuel", direct=True)
        def side_of(r, i):
            rn = (r.get("runnerName") or "").strip()
            if rn == home or (home and rn and (rn in home or home in rn)):
                return "home"
            if rn == away or (away and rn and (rn in away or away in rn)):
                return "away"
            return "away" if i == 0 else "home"   # FanDuel lists away first
        if "sp" in mk:
            rs = mk["sp"].get("runners") or []
            if len(rs) == 2:
                d = {side_of(r, i): r for i, r in enumerate(rs)}
                if "home" in d and "away" in d and d["home"].get("handicap") is not None:
                    b.update(sp=float(d["home"]["handicap"]), sp_h=odds(d["home"]), sp_a=odds(d["away"]))
        if "tot" in mk:
            rs = mk["tot"].get("runners") or []
            ov = next((r for r in rs if (r.get("runnerName") or "").lower().startswith("over")), None)
            un = next((r for r in rs if (r.get("runnerName") or "").lower().startswith("under")), None)
            if ov and un and ov.get("handicap") is not None:
                b.update(tot=float(ov["handicap"]), o=odds(ov), u=odds(un))
        if "ml" in mk:
            rs = mk["ml"].get("runners") or []
            if len(rs) == 2:
                d = {side_of(r, i): r for i, r in enumerate(rs)}
                if "home" in d and "away" in d:
                    b.update(ml_h=odds(d["home"]), ml_a=odds(d["away"]))
        if any(k in b for k in ("sp", "tot", "ml_h")):
            out.append(dict(home=home, away=away, start=st, books=[b]))
    log(f"  fanduel lines: {len(out)} games")
    return out

DK_LEAGUE = {"nfl": 88808, "nba": 42648, "cbb": 92483, "cfb": 87637}

def draftkings_lines(key, now):
    """DraftKings' own main lines (may be blocked from GitHub; fails quietly)."""
    if key not in DK_LEAGUE:
        return []
    hdr = {"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X)", "Accept": "application/json",
           "Origin": "https://sportsbook.draftkings.com", "Referer": "https://sportsbook.draftkings.com/"}
    js = get_json(f"https://sportsbook-nash.draftkings.com/api/sportscontent/dkusnj/v1/leagues/{DK_LEAGUE[key]}", hdr, tries=1)
    evs = {str(e.get("id")): e for e in js.get("events", [])}
    mkts = {}
    for m in js.get("markets", []):
        nm = ((m.get("marketType") or {}).get("name") or m.get("name") or "").lower()
        if any(w in nm for w in ("half", "quarter", "1st", "alt", "team total", "period")):
            continue
        kind = "sp" if nm in ("spread", "point spread", "run line", "puck line") else "tot" if nm in ("total", "total points") else "ml" if nm in ("moneyline", "money line") else None
        if kind:
            mkts[str(m.get("id"))] = (str(m.get("eventId")), kind)
    def am_(x):
        try:
            return float(str(x).replace("\u2212", "-").replace("−", "-").replace("+", ""))
        except Exception:
            return None
    lines = {}
    for sel in js.get("selections", []):
        mk = mkts.get(str(sel.get("marketId")))
        if not mk:
            continue
        eid, kind = mk
        ot = (sel.get("outcomeType") or sel.get("label") or "").lower()
        price = am_(((sel.get("displayOdds") or {}).get("american")))
        pts = sel.get("points")
        d = lines.setdefault(eid, {})
        if kind == "sp" and ot in ("home", "away"):
            d["sp_" + ot[0]] = price
            if ot == "home" and pts is not None:
                d["sp"] = float(pts)
        elif kind == "tot" and ot in ("over", "under"):
            d["o" if ot == "over" else "u"] = price
            if pts is not None:
                d["tot"] = float(pts)
        elif kind == "ml" and ot in ("home", "away"):
            d["ml_" + ot[0]] = price
    out = []
    for eid, d in lines.items():
        e = evs.get(eid) or {}
        st = e.get("startEventDate")
        parts = e.get("participants") or []
        home = next((x.get("name") for x in parts if (x.get("venueRole") or "").lower() == "home"), None)
        away = next((x.get("name") for x in parts if (x.get("venueRole") or "").lower() == "away"), None)
        if (not home or not away) and " @ " in (e.get("name") or ""):
            away, home = [x.strip() for x in e["name"].split(" @ ", 1)]
        if not home or not away or not st or "(" in home + away:
            continue
        try:
            hrs = (dt.datetime.fromisoformat(st.replace("Z", "+00:00")[:25]) - now).total_seconds() / 3600
        except Exception:
            hrs = 0
        if hrs < -0.1 or hrs > 48:
            continue
        b = dict(book="DraftKings", direct=True)
        if d.get("sp") is not None and d.get("sp_h") and d.get("sp_a"):
            b.update(sp=d["sp"], sp_h=d["sp_h"], sp_a=d["sp_a"])
        if d.get("tot") is not None and d.get("o") and d.get("u"):
            b.update(tot=d["tot"], o=d["o"], u=d["u"])
        if d.get("ml_h") and d.get("ml_a"):
            b.update(ml_h=d["ml_h"], ml_a=d["ml_a"])
        if len(b) > 2:
            out.append(dict(home=home, away=away, start=st, books=[b]))
    log(f"  draftkings lines: {len(out)} games")
    return out

def stamp_line_age(leagues, prev, now_s):
    """each book line gets 'chg' = when its numbers last changed (kept across refreshes)."""
    pb = {}
    for L in (prev or {}).get("leagues", []):
        for g in L.get("games", []):
            pb[g["id"]] = {b.get("book"): b for b in g.get("books", [])}
    keys = ("sp", "sp_h", "sp_a", "tot", "o", "u", "ml_h", "ml_a")
    for L in leagues:
        for g in L.get("games", []):
            old_ = pb.get(g["id"], {})
            for b in g.get("books", []):
                o = old_.get(b.get("book"))
                same = o and all(o.get(k) == b.get(k) for k in keys)
                b["chg"] = (o.get("chg") or now_s) if same else now_s

def merge_fd_props(g, fd):
    cur = g.get("props") or []
    idx = {(pnorm(p["p"]), p["s"]): p for p in cur}
    for f in fd:
        fo = devig(f["o"], f["u"])
        fdd = dict(line=f["line"], o=f["o"], u=f["u"], fo=round(fo, 3) if fo else None)
        p = idx.get((pnorm(f["p"]), f["s"]))
        if p:
            p["fd"] = fdd
            if p.get("fo") is not None and fo is not None and p["line"] == f["line"]:
                p["fb"] = round(0.7 * p["fo"] + 0.3 * fo, 3)   # blended fair: Pinnacle weighted most
        else:
            cur.append(dict(p=f["p"], s=f["s"], line=f["line"], o=f["o"], u=f["u"], fo=fdd["fo"], src="FanDuel", fd=fdd))
    g["props"] = sorted(cur, key=lambda x: (x["p"], x["s"]))

def match_games(games, ext, label):
    """ext: list of dict(home, away, start, ...). Returns {espn_id: (ext_game, flipped)}."""
    out, used, miss = {}, set(), []
    def t(x):
        try:
            return dt.datetime.fromisoformat(str(x).replace("Z", "+00:00"))
        except Exception:
            return None
    gt = {g["id"]: t(g["start"]) for g in games}
    al = {g["id"]: (aliases(g["home"]), aliases(g["away"])) for g in games}
    for i, x in enumerate(ext):
        xt = t(x.get("start"))
        best = None
        for g in games:
            if g["id"] in out or gt[g["id"]] is None or xt is None:
                continue
            dtm = abs((xt - gt[g["id"]]).total_seconds())
            if dtm > 4 * 3600:
                continue
            ha, aa = al[g["id"]]
            hm, am_ = name_match(x["home"], ha), name_match(x["away"], aa)
            fh, fa = name_match(x["home"], aa), name_match(x["away"], ha)
            if hm and am_:
                best = (g, False); break
            if fh and fa:
                best = (g, True); break
            if dtm <= 20 * 60 and (hm or am_) and best is None:
                best = (g, False)
            elif dtm <= 20 * 60 and (fh or fa) and best is None:
                best = (g, True)
        if best:
            out[best[0]["id"]] = (x, best[1]); used.add(i)
        else:
            miss.append(f"{x['away']} @ {x['home']}")
    if miss:
        log(f"  {label} unmatched ({len(miss)}): " + "; ".join(miss[:8]))
    return out

def flip_line(b):
    """book line dict from the other team's view -> swap home/away."""
    return dict(book=b.get("book"), sp=-b["sp"] if b.get("sp") is not None else None, sp_h=b.get("sp_a"), sp_a=b.get("sp_h"),
                tot=b.get("tot"), o=b.get("o"), u=b.get("u"), ml_h=b.get("ml_a"), ml_a=b.get("ml_h"),
                **({"direct": True} if b.get("direct") else {}))

# ---------------------------------------------------------------- player values for injuries
def _byathlete(sport, sort, limit):
    url = (f"https://site.web.api.espn.com/apis/common/v3/sports/{sport}/statistics/byathlete?region=us&lang=en"
           f"&contentorigin=espn&isqualified=false&page=1&limit={limit}&sort={sort}")
    js = get_json(url, tries=2)
    names = {c.get("name"): c.get("names") or [] for c in js.get("categories", [])}
    out = {}
    for a in js.get("athletes", []):
        ath = a.get("athlete") or {}
        vals = {"_team": str(ath.get("teamId") or ""), "_pos": ((ath.get("position") or {}).get("abbreviation") or "")}
        for c in a.get("categories", []):
            for k, v in zip(names.get(c.get("name"), []), c.get("values", [])):
                vals[f"{c.get('name')}.{k}"] = v
                vals.setdefault(k, v)
        if ath.get("displayName"):
            out[ath["displayName"]] = vals
    return out

def nfl_last_starters(L, raw):
    """team id -> the QB who threw the most in that team's most recent game (cached until new results)."""
    res = load("results/nfl.json", {"through": None, "games": []})
    cache = load("nfl_starters.json", {})
    if cache.get("through") and cache.get("through") == res.get("through"):
        return cache.get("s", {})
    last = {}
    for g in sorted(res.get("games", []), key=lambda x: x.get("d") or ""):
        last[str(g.get("h"))] = g.get("id"); last[str(g.get("a"))] = g.get("id")
    qb_team = {nm: str(v.get("_team")) for nm, v in raw.items() if v.get("_pos") == "QB"}
    best, s = {}, {}
    for gid in set(last.values()):
        try:
            box = box_stats(L["path"], gid)[0]
        except Exception as e:
            log(f"  starters box {gid} failed {str(e)[-60:]}"); continue
        for nm, st in box.items():
            tid = qb_team.get(nm)
            py = st.get("passingYards")
            if tid and py is not None and last.get(tid) == gid and py > best.get(tid, -1):
                best[tid] = py; s[tid] = nm
    if s:
        save("nfl_starters.json", {"through": res.get("through"), "s": s})
        log(f"  nfl starters from last games: {len(s)}")
    return s

def player_values(key, L):
    """name -> {'val': points of margin the player is worth, 'why': short reason}."""
    out = {}
    if key == "nba":
        raw = _byathlete(L["path"], "offensive.avgPoints%3Adesc", 600)
        for nm, v in raw.items():
            g = lambda k: v.get(k) or 0.0
            pts, fgm, fga = g("avgPoints"), g("avgFieldGoalsMade"), g("avgFieldGoalsAttempted")
            ftm, fta = g("avgFreeThrowsMade"), g("avgFreeThrowsAttempted")
            gmsc = (pts + 0.4 * fgm - 0.7 * fga - 0.4 * (fta - ftm) + 0.45 * g("avgRebounds") + g("avgSteals")
                    + 0.7 * g("avgAssists") + 0.7 * g("avgBlocks") - 0.4 * g("avgFouls") - g("avgTurnovers"))
            box = max(0.0, gmsc - 4) * 0.42
            mins = max(0.0, g("avgMinutes") - 15) * 0.2
            out[nm] = dict(val=round(0.6 * box + 0.4 * mins, 2), gp=g("gamesPlayed"), team=v["_team"],
                           why=f"game score {gmsc:.1f}, {g('avgMinutes'):.0f} min")
        return out
    if key == "nfl":
        raw = {}
        for sort in ("passing.passingYards", "receiving.receivingYards", "rushing.rushingYards",
                     "defensive.sacks", "defensive.passesDefended", "defensive.totalTackles"):
            try:
                for nm, v in _byathlete(L["path"], sort + "%3Adesc", 250).items():
                    raw.setdefault(nm, {}).update(v)
            except Exception as e:
                log(f"  nfl stats {sort} failed {str(e)[-60:]}")
        team = {}
        for nm, v in raw.items():
            t = team.setdefault(v.get("_team"), dict(rec=0.0, rush=0.0, qb=None, qby=-1))
            t["rec"] += v.get("receiving.receivingYards", 0) or 0
            t["rush"] += v.get("rushing.rushingYards", 0) or 0
            py = v.get("passing.passingYards", 0) or 0
            if v.get("_pos") == "QB" and py > t["qby"]:
                t["qb"], t["qby"] = nm, py
        try:   # QB = whoever started the team's last game, not the season yardage leader
            for tid, nm in nfl_last_starters(L, raw).items():
                if tid in team:
                    team[tid]["qb"] = nm
        except Exception as e:
            log(f"  nfl starters failed {str(e)[-60:]}")
        gpk = lambda v: v.get("general.gamesPlayed") or v.get("gamesPlayed") or 0
        for v in raw.values():   # team games = most games any player on the team has played
            t = team.get(v.get("_team"))
            if t is not None:
                t["g"] = max(t.get("g", 0), gpk(v))
        def share(v, stat, tot, t):   # per game he actually played, vs the team's per-game total
            yds, gp, tg = v.get(stat, 0) or 0, gpk(v), t.get("g") or 0
            if not tot:
                return 0.0
            if gp and tg:
                return min(1.0, (yds / gp) / (tot / tg))
            return yds / tot
        for nm, v in raw.items():
            t = team.get(v.get("_team")) or {}
            pos = v.get("_pos")
            val, why = 0.0, ""
            if pos == "QB":
                if t.get("qb") == nm:
                    q = v.get("passing.adjQBR") or v.get("passing.QBR") or 50
                    val = max(2.5, min(7.0, 4.0 + (q - 50) * 0.06)); why = f"starting QB, QBR {q:.0f}"
                else:
                    val, why = 0.3, "backup QB (didn't start last game)"
            elif pos in ("WR", "TE"):
                sh = share(v, "receiving.receivingYards", t.get("rec"), t)
                val = min(1.5, 0.3 + 3.0 * sh); why = f"{sh*100:.0f}% of team receiving yds in his games"
            elif pos in ("RB", "FB"):
                sh = share(v, "rushing.rushingYards", t.get("rush"), t)
                val = min(0.8, 0.2 + 1.0 * sh); why = f"{sh*100:.0f}% of team rushing yds in his games"
            else:
                sk, pd = v.get("defensive.sacks", 0) or 0, v.get("defensive.passesDefended", 0) or 0
                tk = v.get("defensive.totalTackles", 0) or 0
                val = min(1.2, 0.2 + 0.08 * sk + 0.04 * pd + 0.004 * tk)
                why = f"{sk:g} sacks, {pd:g} PD, {tk:g} tackles"
            out[nm] = dict(val=round(val, 2), gp=v.get("general.gamesPlayed") or v.get("gamesPlayed") or 0, team=v.get("_team"), why=why)
        return out
    return out

STATUS_W = {"out": 1.0, "doubtful": 0.8, "questionable": 0.4, "day-to-day": 0.3}
NFL_POS_DEFAULT = {"OT": 0.35, "T": 0.35, "G": 0.25, "C": 0.3, "OL": 0.3, "K": 0.4, "PK": 0.4, "P": 0.1, "LS": 0.1}

def injury_impact(key, lst, pv, team_gp):
    """points the team is worse by, plus who."""
    tot, who = 0.0, []
    for i in lst or []:
        w = STATUS_W.get((i.get("s") or "").lower(), 0)
        if not w:
            continue
        v = pv.get(i.get("p"))
        if v:
            pts = v["val"]
            if key == "nba" and team_gp:
                pts *= min(1.0, (v.get("gp") or 0) / team_gp)
        elif key == "nfl":
            pts = NFL_POS_DEFAULT.get(i.get("pos") or "", 0.15)
        else:
            pts = 0.0
        pts *= w
        if pts >= 0.3:
            tot += pts; who.append(f"{i.get('p')} {i.get('s')} −{pts:.1f}")
    return round(min(tot, 14.0), 1), who

# ---------------------------------------------------------------- weather (football, outdoor)
GEO = {}

def weather_for(g):
    if g.get("indoor") or not g.get("city"):
        return None
    try:
        st = dt.datetime.fromisoformat(g["start"].replace("Z", "+00:00"))
    except Exception:
        return None
    if (st - dt.datetime.now(UTC)).days > 6:
        return None
    k = f"{g['city']},{g.get('vstate') or ''}"
    if k not in GEO:
        try:
            js = get_json(f"https://geocoding-api.open-meteo.com/v1/search?name={urllib.request.quote(g['city'])}&count=5&country_code=US", tries=2)
            rs = js.get("results") or []
            pick = next((r for r in rs if (g.get("vstate") or "").lower() in (r.get("admin1") or "").lower()), rs[0] if rs else None)
            GEO[k] = [pick["latitude"], pick["longitude"]] if pick else None
        except Exception:
            GEO[k] = None
    ll = GEO.get(k)
    if not ll:
        return None
    js = get_json(f"https://api.open-meteo.com/v1/forecast?latitude={ll[0]}&longitude={ll[1]}&hourly=wind_speed_10m,wind_gusts_10m,precipitation,temperature_2m&wind_speed_unit=mph&temperature_unit=fahrenheit&forecast_days=7&timezone=UTC", tries=2)
    hr = js.get("hourly") or {}
    key = st.strftime("%Y-%m-%dT%H:00")
    times = hr.get("time") or []
    if key not in times:
        return None
    i = times.index(key)
    pick = lambda n: (hr.get(n) or [None] * (i + 3))[i:i + 3]
    wind = max(x for x in pick("wind_speed_10m") if x is not None)
    rain = sum(x or 0 for x in pick("precipitation"))
    temp = pick("temperature_2m")[0]
    return dict(wind=round(wind), gust=round(max(x for x in pick("wind_gusts_10m") if x is not None)), rain=round(rain, 1), temp=round(temp) if temp is not None else None)

# ---------------------------------------------------------------- rest / travel
TZ = {"ME": -5, "NH": -5, "VT": -5, "MA": -5, "RI": -5, "CT": -5, "NY": -5, "NJ": -5, "PA": -5, "DE": -5, "MD": -5, "DC": -5,
      "VA": -5, "WV": -5, "NC": -5, "SC": -5, "GA": -5, "FL": -5, "OH": -5, "MI": -5, "IN": -5, "KY": -5, "ON": -5, "QC": -5,
      "TN": -6, "AL": -6, "MS": -6, "LA": -6, "AR": -6, "MO": -6, "IA": -6, "MN": -6, "WI": -6, "IL": -6, "TX": -6, "OK": -6,
      "KS": -6, "NE": -6, "SD": -6, "ND": -6, "MB": -6, "CO": -7, "WY": -7, "MT": -7, "NM": -7, "UT": -7, "ID": -7, "AZ": -7,
      "AB": -7, "CA": -8, "NV": -8, "OR": -8, "WA": -8, "BC": -8, "AK": -9, "HI": -10}

def rest_travel(key, g, th, ta):
    """home-margin adjustment (+ favours home) and notes."""
    adj, notes = 0.0, []
    gday = dt.datetime.fromisoformat(g["start"].replace("Z", "+00:00")).astimezone(ET).date()
    def rest(t):
        if not t or not t.get("last"):
            return None
        return (gday - dt.date.fromisoformat(t["last"])).days - 1
    for side, t, team, sgn in (("home", th, g["home"], 1), ("away", ta, g["away"], -1)):
        r = rest(t)
        if r is None:
            continue
        nm = team.get("short") or team.get("name")
        if key == "nba":
            if r <= 0:
                adj -= sgn * 1.5; notes.append(f"{nm} back-to-back −1.5")
            if (t.get("g7") or 0) >= 4:
                adj -= sgn * 0.7; notes.append(f"{nm} 4 games in 7 days −0.7")
        elif key == "nfl":
            if r >= 12:
                adj += sgn * 1.0; notes.append(f"{nm} off a bye +1.0")
            elif r <= 4:
                adj -= sgn * 0.5; notes.append(f"{nm} short week −0.5")
        elif key in ("cbb", "cfb") and r <= 0:
            adj -= sgn * 1.0; notes.append(f"{nm} no rest −1.0")
    # travel: away team's home time zone vs venue
    if not g.get("neutral"):
        hz, az = TZ.get(g.get("vstate") or ""), TZ.get(TEAMS.get(g["away"]["id"], ""))
        if hz is not None and az is not None and abs(hz - az) >= 2:
            pen = {"nba": 0.6, "nfl": 0.8, "cbb": 0.5, "cfb": 0.5}[key]
            nm = g["away"].get("short")
            adj += pen; notes.append(f"{nm} {abs(hz - az)} time zones −{pen}")
            et_hour = dt.datetime.fromisoformat(g["start"].replace("Z", "+00:00")).astimezone(ET).hour
            if key == "nfl" and az <= -7 and et_hour <= 13:
                adj += 0.5; notes.append(f"{nm} west coast team, 1 PM ET body clock −0.5")
    return round(adj, 1), notes

# ---------------------------------------------------------------- Pinnacle
def pinnacle(L):
    h = {"X-API-Key": PIN_KEY, "Referer": "https://www.pinnacle.com/", "Origin": "https://www.pinnacle.com"}
    mu = get_json(f"{PIN}/leagues/{L['pin']}/matchups", h)
    mk = get_json(f"{PIN}/leagues/{L['pin']}/markets/straight", h)
    games = {}
    props = {}
    for m in mu:
        sp_ = m.get("special") or {}
        if m.get("type") == "special" and sp_.get("category") == "Player Props":
            par = m.get("parentId") or (m.get("parent") or {}).get("id")
            parts = {p.get("id"): (p.get("name") or "").lower() for p in m.get("participants", [])}
            if par:
                props.setdefault(par, {})[m["id"]] = dict(desc=sp_.get("description") or m.get("description"), parts=parts)
            continue
        if m.get("type") != "matchup" or m.get("parent") or m.get("parentId"):
            continue
        parts = {p.get("alignment"): p.get("name") for p in m.get("participants", [])}
        if "home" not in parts or "away" not in parts:
            continue
        games[m["id"]] = dict(book="Pinnacle", home=parts["home"], away=parts["away"], start=m.get("startTime"), pid=m["id"])
    propmk = {pid: pm for par in props.values() for pid, pm in par.items()}
    for k in mk:
        if k.get("matchupId") in propmk and k.get("period") == 0 and k.get("type") == "total":
            pm = propmk[k["matchupId"]]
            o = u = None
            for pr in k.get("prices", []):
                nm = pm["parts"].get(pr.get("participantId"), "")
                if nm.startswith("over"): o = pr
                elif nm.startswith("under"): u = pr
            if o and u:
                pm.update(line=o.get("points"), o=o.get("price"), u=u.get("price"))
    for k in mk:
        g = games.get(k.get("matchupId"))
        if not g or k.get("period") != 0 or k.get("isAlternate"):
            continue
        pr = {p.get("designation"): p for p in k.get("prices", [])}
        t = k.get("type")
        if t == "spread" and "home" in pr and "away" in pr:
            g["sp"] = pr["home"].get("points"); g["sp_h"] = pr["home"].get("price"); g["sp_a"] = pr["away"].get("price")
        elif t == "total" and "over" in pr and "under" in pr:
            g["tot"] = pr["over"].get("points"); g["o"] = pr["over"].get("price"); g["u"] = pr["under"].get("price")
        elif t == "moneyline" and "home" in pr and "away" in pr:
            g["ml_h"] = pr["home"].get("price"); g["ml_a"] = pr["away"].get("price")
        elif t == "team_total" and k.get("side") in ("home", "away") and "over" in pr and "under" in pr:
            g["tt_h" if k["side"] == "home" else "tt_a"] = dict(line=pr["over"].get("points"), o=pr["over"].get("price"), u=pr["under"].get("price"))
    for gid, g in games.items():
        lst = []
        for pm in (props.get(gid) or {}).values():
            if pm.get("line") is None:
                continue
            m = re.match(r"^(.*?)\s*\((.*)\)\s*$", pm.get("desc") or "")
            if m:
                player, stat = m.group(1), m.group(2)
            else:
                d_ = pm.get("desc") or ""
                k_ = d_.find(" Total ")
                player, stat = (d_[:k_], d_[k_ + 1:]) if k_ > 0 else (d_, "")
            stat = stat.replace("Total ", "")
            fo = devig(pm["o"], pm["u"])
            lst.append(dict(p=player, s=stat, line=pm["line"], o=pm["o"], u=pm["u"], fo=round(fo, 3) if fo else None))
        if lst:
            g["props"] = sorted(lst, key=lambda x: (x["p"], x["s"]))
    return [g for g in games.values() if "sp" in g or "ml_h" in g or "tot" in g]

# ---------------------------------------------------------------- Action Network (public scoreboard, many books)
AN_SPORT = {"nfl": "nfl", "cfb": "ncaaf", "nba": "nba", "cbb": "ncaab"}
AN_BOOKS = {2426: "Sportsbook RI", 3324: "Bally Bet", 15: "Consensus", 30: "Open", 68: "DraftKings", 69: "FanDuel", 71: "BetRivers", 75: "BetMGM",
            79: "bet365", 123: "Caesars", 972: "Fanatics", 76: "PointsBet", 247: "ESPN BET", 1006: "Fanatics"}

WEEK1 = {"nfl": dt.date(2026, 9, 8), "cfb": dt.date(2026, 8, 25)}  # Tuesday before week 1

def action_network(key, days):
    out = []
    seen_weeks = set()
    for d in days:
        if key in WEEK1:
            wk = max(1, (d - WEEK1[key]).days // 7 + 1)
            if wk in seen_weeks:
                continue
            seen_weeks.add(wk)
            url = (f"https://api.actionnetwork.com/web/v1/scoreboard/{AN_SPORT[key]}?period=game"
                   f"&bookIds=15,30,68,69,71,75,79,123,972,247,2426,3324&week={wk}&season=2026")
            if key == "cfb":
                url += "&division=FBS"
        else:
            url = (f"https://api.actionnetwork.com/web/v1/scoreboard/{AN_SPORT[key]}?period=game"
                   f"&bookIds=15,30,68,69,71,75,79,123,972,247,2426,3324&date={d:%Y%m%d}")
        if key == "cbb":
            url += "&division=D1"
        hdr = {"Origin": "https://www.actionnetwork.com", "Referer": "https://www.actionnetwork.com/"}
        try:
            js = get_json(url, hdr, tries=1)
        except Exception as e1:
            try:
                js = get_json(url.replace("/web/v1/", "/web/v2/"), hdr, tries=1)
            except Exception as e2:
                raise RuntimeError(f"v1: {str(e1)[-60:]} | v2: {str(e2)[-60:]}")
        for g in js.get("games", []):
            teams = {t.get("id"): t for t in g.get("teams", [])}
            ht, at = teams.get(g.get("home_team_id")), teams.get(g.get("away_team_id"))
            if not ht or not at:
                continue
            base = dict(home=ht.get("full_name") or ht.get("display_name"), away=at.get("full_name") or at.get("display_name"),
                        start=g.get("start_time"), books=[])
            cons = ((g.get("markets") or {}).get("15") or {}).get("event") or {}
            def cside(lst, nm):
                for o in lst or []:
                    if o.get("side") == nm:
                        return o
            ch, ca = cside(cons.get("spread"), "home"), cside(cons.get("spread"), "away")
            co = cside(cons.get("total"), "over")
            base["cons_sp"] = num(ch.get("value")) if ch else None
            base["cons_tot"] = num(co.get("value")) if co else None
            pub = {}
            for mkt, sides in (("spread", ("home", "away")), ("total", ("over", "under")), ("moneyline", ("home", "away"))):
                for o in cons.get(mkt) or []:
                    bi = o.get("bet_info") or {}
                    if o.get("side") in sides and bi:
                        pub.setdefault(mkt, {})[o["side"]] = dict(t=(bi.get("tickets") or {}).get("percent"), m=(bi.get("money") or {}).get("percent"))
            if pub:
                base["pub"] = pub
            for bid, mk in (g.get("markets") or {}).items():
                try:
                    bid = int(bid)
                except Exception:
                    continue
                if bid in (15, 30):
                    continue
                ev = (mk or {}).get("event") or {}
                b = dict(book=AN_BOOKS.get(bid, f"Book {bid}"))
                def side(lst, nm):
                    for o in lst or []:
                        if o.get("side") == nm and not o.get("is_live"):
                            return o
                    return None
                sh, sa = side(ev.get("spread"), "home"), side(ev.get("spread"), "away")
                if sh and sa:
                    b.update(sp=num(sh.get("value")), sp_h=num(sh.get("odds")), sp_a=num(sa.get("odds")))
                to, tu = side(ev.get("total"), "over"), side(ev.get("total"), "under")
                if to and tu:
                    b.update(tot=num(to.get("value")), o=num(to.get("odds")), u=num(tu.get("odds")))
                mh, ma = side(ev.get("moneyline"), "home"), side(ev.get("moneyline"), "away")
                if mh and ma:
                    b.update(ml_h=num(mh.get("odds")), ml_a=num(ma.get("odds")))
                if len(b) > 1:
                    base["books"].append(b)
            if base["books"] or base.get("pub") or base.get("cons_sp") is not None:
                out.append(base)
    return out

# ---------------------------------------------------------------- Bovada (public JSON)
BOV_PATH = {"nfl": "football/nfl", "cfb": "football/college-football", "nba": "basketball/nba",
            "cbb": "basketball/college-basketball"}

def bovada(key):
    js = get_json(f"https://www.bovada.lv/services/sports/event/v2/events/A/description/{BOV_PATH[key]}?marketFilterId=def&preMatchOnly=true&lang=en")
    out = []
    for grp in js or []:
        for ev in grp.get("events", []):
            comp = {("home" if c.get("home") else "away"): c.get("name") for c in ev.get("competitors", [])}
            if "home" not in comp or "away" not in comp:
                continue
            b = dict(book="Bovada", direct=True)
            for dg in ev.get("displayGroups", []):
                for m in dg.get("markets", []):
                    per = ((m.get("period") or {}).get("description") or "").lower()
                    if per not in ("game", "match", "live game") or (m.get("period") or {}).get("live"):
                        continue
                    desc = (m.get("description") or "").lower()
                    oc = {o.get("type"): o for o in m.get("outcomes", [])}
                    def pr(o):
                        p = (o or {}).get("price") or {}
                        return num(p.get("american")), num(p.get("handicap"))
                    if desc.startswith("point spread") and "H" in oc and "A" in oc and "sp" not in b:
                        (ph, hh), (pa, _) = pr(oc["H"]), pr(oc["A"])
                        b.update(sp=hh, sp_h=ph, sp_a=pa)
                    elif desc.startswith("total") and "O" in oc and "U" in oc and "tot" not in b:
                        (po, ho), (pu, _) = pr(oc["O"]), pr(oc["U"])
                        b.update(tot=ho, o=po, u=pu)
                    elif desc.startswith("moneyline") and "H" in oc and "A" in oc and "ml_h" not in b:
                        b.update(ml_h=pr(oc["H"])[0], ml_a=pr(oc["A"])[0])
            st = ev.get("startTime")
            start = dt.datetime.fromtimestamp(st / 1000, UTC).isoformat() if st else None
            if len(b) > 1:
                out.append(dict(home=comp["home"], away=comp["away"], start=start, books=[b]))
    return out

# ---------------------------------------------------------------- results + ratings
PV = {}
PREDLOG = {}
TEAMS = {}  # team id -> home state (from venues), persisted in data/teams.json

def note_home(g):
    if not g.get("neutral") and g.get("vstate") and g["home"].get("id"):
        TEAMS[g["home"]["id"]] = g["vstate"]

def backfill_market(key, L, res, max_days=130):
    """Fill closing spread/total for this season's finished games from Action Network's consensus line."""
    if res.get("mkt_v") != 2:
        res["mkt_days"] = [] if key in ("nfl", "cfb") else res.get("mkt_days", [])
        res["mkt_v"] = 2
    done_days = set(res.get("mkt_days", []))
    byday = {}
    for rg in res["games"]:
        if rg.get("sp") is None or rg.get("tot") is None:
            byday.setdefault(rg["d"], []).append(rg)
    todo = sorted(d for d in byday if d not in done_days)[:max_days]
    filled = 0
    an_week = {}
    for ds in todo:
        d = dt.date.fromisoformat(ds)
        try:
            if key in WEEK1:
                wk = max(1, (d - WEEK1[key]).days // 7 + 1)
                if wk not in an_week:
                    an_week[wk] = action_network(key, [d])
                an = an_week[wk]
            else:
                an = action_network(key, [d])
        except Exception as e:
            log(f"  backfill {ds} failed {str(e)[-60:]}")
            continue
        eg = espn_day(L, d)
        for g in eg:
            note_home(g)
        mp = match_games(eg, [x for x in an if abs((dt.datetime.fromisoformat(str(x.get('start')).replace('Z', '+00:00')).astimezone(ET).date() - d).days) <= 1], "backfill") if an else {}
        rid = {rg["id"]: rg for rg in byday[ds]}
        for gid, (x, flipped) in mp.items():
            rg = rid.get(gid)
            if not rg:
                continue
            sp = x.get("cons_sp")
            if sp is None and x.get("books"):
                v = sorted(b["sp"] for b in x["books"] if b.get("sp") is not None)
                sp = v[len(v) // 2] if v else None
            tot = x.get("cons_tot")
            if tot is None and x.get("books"):
                v = sorted(b["tot"] for b in x["books"] if b.get("tot") is not None)
                tot = v[len(v) // 2] if v else None
            if sp is not None and rg.get("sp") is None:
                rg["sp"] = -sp if flipped else sp; filled += 1
            if tot is not None and rg.get("tot") is None:
                rg["tot"] = tot
        done_days.add(ds)
    res["mkt_days"] = sorted(done_days)
    if todo:
        log(f"  market backfill: {len(todo)} days, {filled} closing lines")
    return res

def update_results(key, L, today):
    res = load(f"results/{key}.json", {"through": None, "games": []})
    start = dt.date.fromisoformat(L["start"])
    if res["through"]:
        start = max(start, dt.date.fromisoformat(res["through"]) - dt.timedelta(days=1))
    end = today - dt.timedelta(days=1)
    if start > end:
        try:
            backfill_market(key, L, res); save(f"results/{key}.json", res)
        except Exception as e:
            log(f"  backfill failed {e}")
        return res
    for rg in res["games"]:
        c = CLOSES.get(rg["id"]) or {}
        if rg.get("sp") is None and (c.get("psp") is not None or c.get("bsp") is not None):
            rg["sp"] = c.get("psp") if c.get("psp") is not None else c.get("bsp")
        if rg.get("tot") is None and (c.get("ptot") is not None or c.get("btot") is not None):
            rg["tot"] = c.get("ptot") if c.get("ptot") is not None else c.get("btot")
    have = {g["id"] for g in res["games"]}
    d = start
    n = 0
    while d <= end:
        for g in espn_day(L, d):
            note_home(g)
            if g["completed"] and g["hs"] is not None and g["id"] in CLOSES and not CLOSES[g["id"]].get("final"):
                CLOSES[g["id"]].update(hs=g["hs"], as_=g["as_"], final=True)
            if not g["completed"] or g["hs"] is None or g["as_"] is None or g["id"] in have:
                continue
            o = g.get("odds") or {}
            c = CLOSES.get(g["id"]) or {}
            csp = c.get("psp") if c.get("psp") is not None else c.get("bsp")
            ctot = c.get("ptot") if c.get("ptot") is not None else c.get("btot")
            res["games"].append(dict(id=g["id"], d=d.isoformat(), h=g["home"]["id"], a=g["away"]["id"],
                                     hs=g["hs"], as_=g["as_"], n=g["neutral"],
                                     sp=csp if csp is not None else o.get("sp"),
                                     tot=ctot if ctot is not None else o.get("tot")))
            have.add(g["id"])
            n += 1
        d += dt.timedelta(days=1)
    res["through"] = end.isoformat()
    try:
        backfill_market(key, L, res)
    except Exception as e:
        log(f"  backfill failed {e}")
    save(f"results/{key}.json", res)
    log(f"  results +{n} (total {len(res['games'])})")
    return res

TUNE = {}

def fit_ratings(key, L, res, today, games=None, params=None, store=True):
    games = res["games"] if games is None else games
    P = params if params is not None else TUNE.get(key, {})
    teams = set()
    for g in games:
        teams.add(g["h"]); teams.add(g["a"])
    if not games:
        return None
    hfa, cap, half = P.get("hfa", L["hfa"]), L["cap"], P.get("half", L["half"])
    wmk = P.get("wmk", 0.7)
    W = []
    tot_pts = tot_w = 0
    for g in games:
        age = (today - dt.date.fromisoformat(g["d"])).days
        w = 0.5 ** (age / half)
        W.append(w)
        tot_pts += w * (g["hs"] + g["as_"]); tot_w += 2 * w
    avg = tot_pts / tot_w
    R = {t: 0.0 for t in teams}; O = {t: 0.0 for t in teams}; D = {t: 0.0 for t in teams}
    M = {t: 0.0 for t in teams}
    k = 1.0  # pull toward average (prior games)
    for _ in range(60):
        nr = {t: [0.0, k] for t in teams}
        for g, w in zip(games, W):
            h = 0 if g["n"] else hfa
            mg = max(-cap, min(cap, g["hs"] - g["as_"]))
            nr[g["h"]][0] += w * (mg - h + R[g["a"]]); nr[g["h"]][1] += w
            nr[g["a"]][0] += w * (-mg + h + R[g["h"]]); nr[g["a"]][1] += w
        R = {t: v[0] / v[1] for t, v in nr.items()}
        mean = sum(R.values()) / len(R)
        R = {t: v - mean for t, v in R.items()}
        # market-implied ratings from closing spreads (expected home margin = -sp)
        nm = {t: [0.0, 0.5] for t in teams}
        for g, w in zip(games, W):
            if g.get("sp") is None:
                continue
            h = 0 if g["n"] else hfa
            exp = -g["sp"]
            nm[g["h"]][0] += w * (exp - h + M[g["a"]]); nm[g["h"]][1] += w
            nm[g["a"]][0] += w * (-exp + h + M[g["h"]]); nm[g["a"]][1] += w
        M = {t: v[0] / v[1] for t, v in nm.items()}
        mm = sum(M.values()) / len(M)
        M = {t: v - mm for t, v in M.items()}
        no = {t: [0.0, k] for t in teams}; nd = {t: [0.0, k] for t in teams}
        for g, w in zip(games, W):
            h = 0 if g["n"] else hfa / 2
            no[g["h"]][0] += w * (g["hs"] - avg - D[g["a"]] - h); no[g["h"]][1] += w
            no[g["a"]][0] += w * (g["as_"] - avg - D[g["h"]] + h); no[g["a"]][1] += w
            nd[g["a"]][0] += w * (g["hs"] - avg - O[g["h"]] - h); nd[g["a"]][1] += w
            nd[g["h"]][0] += w * (g["as_"] - avg - O[g["a"]] + h); nd[g["h"]][1] += w
        O = {t: v[0] / v[1] for t, v in no.items()}
        D = {t: v[0] / v[1] for t, v in nd.items()}
    # blend: market-implied ratings carry most weight once a team has 3+ priced games
    priced = {t: 0 for t in teams}
    for g in games:
        if g.get("sp") is not None:
            priced[g["h"]] += 1; priced[g["a"]] += 1
    R = {t: (wmk * M[t] + (1 - wmk) * R[t]) if priced[t] >= 3 else R[t] for t in teams}
    # market "pace" ratings from closing totals: total ~ avgT + T[home] + T[away]
    pt = [(g, w) for g, w in zip(games, W) if g.get("tot") is not None]
    T, avgT = {t: 0.0 for t in teams}, None
    if len(pt) >= 20:
        avgT = sum(w * g["tot"] for g, w in pt) / sum(w for g, w in pt)
        for _ in range(40):
            nt = {t: [0.0, 0.5] for t in teams}
            for g, w in pt:
                nt[g["h"]][0] += w * (g["tot"] - avgT - T[g["a"]]); nt[g["h"]][1] += w
                nt[g["a"]][0] += w * (g["tot"] - avgT - T[g["h"]]); nt[g["a"]][1] += w
            T = {t: v[0] / v[1] for t, v in nt.items()}
    # team-specific home court from the market: how much more the market gives each team at home
    hres = {t: [0.0, 0] for t in teams}
    for g in games:
        if g.get("sp") is None or g["n"]:
            continue
        hres[g["h"]][0] += (-g["sp"]) - (M[g["h"]] - M[g["a"]]); hres[g["h"]][1] += 1
    kh = 10.0
    HCA = {t: round((v[0] + kh * hfa) / (v[1] + kh), 2) for t, v in hres.items()}
    if not store:
        return dict(R=R, O=O, D=D, avg=avg, HCA=HCA, hfa=hfa, T=T, avgT=avgT)
    # team form
    by = {t: [] for t in teams}
    for g in sorted(games, key=lambda x: x["d"]):
        by[g["h"]].append((g["d"], g["hs"] - g["as_"], "N" if g["n"] else "H", g.get("sp"), g["a"], g.get("tot"), g["hs"] + g["as_"]))
        by[g["a"]].append((g["d"], g["as_"] - g["hs"], "N" if g["n"] else "A", -g["sp"] if g.get("sp") is not None else None, g["h"], g.get("tot"), g["hs"] + g["as_"]))
    order = sorted(R, key=lambda t: -R[t])
    rank = {t: i + 1 for i, t in enumerate(order)}
    out = dict(avg=avg, n=len(games), teams={})
    for t in teams:
        lst = by[t]
        last5 = lst[-5:]
        ats = [x for x in lst if x[3] is not None][-10:]
        aw = sum(1 for x in ats if x[1] + x[3] > 0); al = sum(1 for x in ats if x[1] + x[3] < 0)
        ous = [x for x in lst if x[5] is not None][-10:]
        ov = sum(1 for x in ous if x[6] > x[5]); un = sum(1 for x in ous if x[6] < x[5])
        road = 0
        for x in reversed(lst):
            if x[2] == "A":
                road += 1
            else:
                break
        ats_all = [x for x in lst if x[3] is not None]
        sw = sum(1 for x in ats_all if x[1] + x[3] > 0); sl = sum(1 for x in ats_all if x[1] + x[3] < 0)
        cov = round(sum(x[1] + x[3] for x in ats_all) / len(ats_all), 1) if ats_all else None
        ou_all = [x for x in lst if x[5] is not None]
        so = sum(1 for x in ou_all if x[6] > x[5]); su = sum(1 for x in ou_all if x[6] < x[5])
        tdiff = round(sum(x[6] - x[5] for x in ou_all) / len(ou_all), 1) if ou_all else None
        out["teams"][t] = dict(hca=HCA.get(t), pg=priced[t], ats_s=f"{sw}-{sl}" if ats_all else None, cov=cov,
                               ou_s=f"{so}-{su}" if ou_all else None, tdiff=tdiff, mk=round(M[t], 2), r=round(R[t], 2), o=round(O[t], 2), d=round(D[t], 2), rk=rank[t], gp=len(lst),
                               t=round(T[t], 2) if avgT is not None else None,
                               last=lst[-1][0] if lst else None,
                               form="".join("W" if x[1] > 0 else "L" for x in last5),
                               l5=round(sum(x[1] for x in last5) / len(last5), 1) if last5 else None,
                               ats=f"{aw}-{al}" if ats else None, ou=f"{ov}-{un}" if ous else None,
                               road=road,
                               g7=sum(1 for x in lst if (today - dt.date.fromisoformat(x[0])).days <= 7))
    out["count"] = len(teams)
    out["hfa"] = hfa
    out["avgT"] = round(avgT, 2) if avgT is not None else None
    if store:
        save(f"ratings/{key}.json", out)
    return out

# ---------------------------------------------------------------- probability (push-aware, NFL key numbers)
NFL_W = {0: 0.25, 1: 1.05, 2: 0.85, 3: 2.4, 4: 1.15, 5: 0.9, 6: 1.25, 7: 1.7, 8: 1.05, 9: 0.85, 10: 1.35,
         11: 0.9, 12: 0.85, 13: 1.0, 14: 1.3, 15: 0.95, 16: 1.0, 17: 1.2, 18: 1.0, 20: 1.05, 21: 1.15, 24: 1.1, 28: 1.1}
_PMF = {}

def nfl_pmf(mu, sigma):
    k = (round(mu, 1), sigma)
    if k in _PMF:
        return _PMF[k]
    pm = {}
    for m in range(-70, 71):
        base = ncdf((m + 0.5 - mu) / sigma) - ncdf((m - 0.5 - mu) / sigma)
        pm[m] = base * NFL_W.get(abs(m), 1.0)
    z = sum(pm.values())
    pm = {m: v / z for m, v in pm.items()}
    _PMF[k] = pm
    return pm

def side_probs(key, mu, sigma, thresh, sgn):
    """P(win), P(push) for 'value' X~(mu,sigma) vs threshold. sgn=+1 wins when X > thresh, -1 when X < thresh."""
    if key == "nfl" and sigma > 12:  # NFL margins only
        pm = nfl_pmf(mu, sigma)
        w = sum(v for m, v in pm.items() if (m - thresh) * sgn > 0)
        p = sum(v for m, v in pm.items() if m == thresh)
        return w, p
    integer = abs(thresh - round(thresh)) < 1e-9
    if integer:
        lo, hi = ncdf((thresh - 0.5 - mu) / sigma), ncdf((thresh + 0.5 - mu) / sigma)
        push = hi - lo
        win = (1 - hi) if sgn > 0 else lo
        return win, push
    c = ncdf((thresh - mu) / sigma)
    return ((1 - c) if sgn > 0 else c), 0.0

def spread_probs(key, mu, sigma, home_line, side):
    # home covers when margin > -home_line ; away covers when margin < -home_line
    return side_probs(key, mu, sigma, -home_line, 1 if side == "home" else -1)

def total_probs(mu, sigma, line, side):
    return side_probs("tot", mu, sigma, line, 1 if side == "over" else -1)

def invert(fn, target, lo=-80.0, hi=320.0):
    """find mu such that fn(mu) == target, fn increasing in mu."""
    for _ in range(70):
        mid = (lo + hi) / 2
        if fn(mid) < target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2

def mu_spread(key, sigma, home_line, p_home):
    def f(m):
        w, p = spread_probs(key, m, sigma, home_line, "home")
        l = 1 - w - p
        return w / (w + l) if w + l > 0 else 0.5
    return invert(f, p_home, -80, 80)

def mu_total(sigma, line, p_over):
    def f(m):
        w, p = total_probs(m, sigma, line, "over")
        l = 1 - w - p
        return w / (w + l) if w + l > 0 else 0.5
    return invert(f, p_over, line - 80, line + 80)

def ev_of(pw, pp, price):
    d = dec(price)
    return pw * (d - 1) - (1 - pw - pp)

def fair_from_books(key, L, books):
    """average market view from a list of two-sided book lines."""
    mus, tmus, mls = [], [], []
    for b in books:
        if b.get("sp") is not None and b.get("sp_h") and b.get("sp_a"):
            pv = devig(b["sp_h"], b["sp_a"])
            if pv:
                mus.append(mu_spread(key, L["sigma"], b["sp"], pv))
        if b.get("tot") is not None and b.get("o") and b.get("u"):
            pv = devig(b["o"], b["u"])
            if pv:
                tmus.append(mu_total(L["tsigma"], b["tot"], pv))
        if b.get("ml_h") and b.get("ml_a"):
            pv = devig(b["ml_h"], b["ml_a"])
            if pv:
                mls.append(pv)
    avg = lambda x: sum(x) / len(x) if x else None
    return avg(mus), avg(tmus), avg(mls), max(len(mus), len(tmus), len(mls))

def fmt_sp(v):
    if v is None:
        return "-"
    if v == 0:
        return "PK"
    return f"{v:+g}"

def fmt_am(v):
    if v is None:
        return ""
    v = int(round(v))
    return f"+{v}" if v > 0 else str(v)

def reprice(p):
    if p is None:
        return None
    if EVEN_MONEY and -110 <= round(p) <= -101:
        return 100.0
    return p

# ---------------------------------------------------------------- backtest + tuning
# ---------------------------------------------------------------- college hoops tempo-free ratings (Bart Torvik T-Rank)
BT = {}
def _btn(x):
    x = (x or "").lower().replace(".", "").replace("&", "and").replace("'", "")
    for a, b in (("saint ", "st "), ("state", "st"), (" university", ""), ("-", " ")):
        x = x.replace(a, b)
    return " ".join(x.split())

def load_torvik(today):
    """adjusted offense/defense per 100 possessions + tempo for every D-I team (season named by its ending year)."""
    yr = today.year + 1 if today.month >= 8 else today.year
    import csv, io
    raw = http_get(f"https://barttorvik.com/{yr}_team_results.csv", {"User-Agent": "Mozilla/5.0"}, tries=2)
    if isinstance(raw, bytes): raw = raw.decode("utf-8", "ignore")
    rows = list(csv.DictReader(io.StringIO(raw)))
    out = {}
    for r in rows:
        try:
            out[_btn(r.get("team"))] = dict(o=float(r["adjoe"]), d=float(r["adjde"]), t=float(r.get("adjt") or r.get("adj tempo") or 68))
        except Exception:
            continue
    return out

def torvik_sp(g):
    """T-Rank home spread (negative = home favored), or None."""
    if not BT:
        return None
    def find(t):
        for k in (t.get("loc"), t.get("short"), t.get("name")):
            v = BT.get(_btn(k))
            if v: return v
        return None
    h, a = find(g["home"]), find(g["away"])
    if not h or not a:
        return None
    avg_t = sum(v["t"] for v in BT.values()) / len(BT)
    poss = h["t"] * a["t"] / avg_t
    margin = ((h["o"] - h["d"]) - (a["o"] - a["d"])) * poss / 200 + (0 if g.get("neutral") else 3.0)
    return round(-margin, 1)

def team_rest_index(train):
    """last game date and game dates per team, from already-played games."""
    idx = {}
    for g in train:
        for t in (g["h"], g["a"]):
            idx.setdefault(t, []).append(g["d"])
    return idx

def rest_only(key, d, h, a, idx):
    """home-margin rest adjustment for a game on day d (same rules as rest_travel, minus travel)."""
    day = dt.date.fromisoformat(d); adj = 0.0
    for t, sgn in ((h, 1), (a, -1)):
        ds = [x for x in idx.get(t, []) if x < d]
        if not ds:
            continue
        r = (day - dt.date.fromisoformat(max(ds))).days - 1
        if key == "nba":
            if r <= 0: adj -= sgn * 1.5
            if sum(1 for x in ds if (day - dt.date.fromisoformat(x)).days <= 7) >= 4: adj -= sgn * 0.7
        elif key == "nfl":
            if r >= 12: adj += sgn * 1.0
            elif r <= 4: adj -= sgn * 0.5
        elif key in ("cbb", "cfb") and r <= 0:
            adj -= sgn * 1.0
    return adj


def tune_league(key, L, res, today):
    """Walk-forward test on the last ~2 weeks: fit on earlier games, predict later ones, keep the best settings.
    Also sets the spread/total spread-of-outcomes (sigma) from how far results land from closing lines."""
    games = sorted(res["games"], key=lambda g: g["d"])
    if len(games) < 60:
        return None
    cut = (today - dt.timedelta(days=14)).isoformat()
    train = [g for g in games if g["d"] < cut]; test = [g for g in games if g["d"] >= cut]
    if len(train) < 40 or len(test) < 15:
        n = int(len(games) * 0.8); train, test = games[:n], games[n:]
    base = L["hfa"]
    grid_h = sorted({round(base - 1, 1), base, round(base + 1, 1)})
    grid_w = [0.5, 0.7, 0.85, 1.0]
    grid_l = [35, 70, 120] if key in ("nfl", "cfb") else [10, 20, 35, 60, 90]   # recent form: how fast old games fade
    grid_r = [0.0, 0.5, 1.0, 1.5]                                                  # rest/back-to-back weight
    ridx = team_rest_index(games)
    best = None
    cday = dt.date.fromisoformat(test[0]["d"])
    for hf in grid_h:
        for wm in grid_w:
            for hl in grid_l:
                fit = fit_ratings(key, L, res, cday, games=train, params=dict(hfa=hf, wmk=wm, half=hl), store=False)
                if not fit:
                    continue
                base_ = []
                for g in test:
                    if g["h"] not in fit["R"] or g["a"] not in fit["R"]:
                        continue
                    pred = fit["R"][g["h"]] - fit["R"][g["a"]] + (0 if g["n"] else hf)
                    base_.append((pred, rest_only(key, g["d"], g["h"], g["a"], ridx), g["hs"] - g["as_"]))
                if len(base_) < 10:
                    continue
                for wr in grid_r:
                    mae = sum(abs(m - (p + wr * r)) for p, r, m in base_) / len(base_)
                    if best is None or mae < best["mae"]:
                        best = dict(hfa=hf, wmk=wm, half=hl, wrest=wr, mae=round(mae, 2), n=len(base_))
    if not best:
        return None
    closeerr = [abs((g["hs"] - g["as_"]) + g["sp"]) for g in test if g.get("sp") is not None]
    best["mae_close"] = round(sum(closeerr) / len(closeerr), 2) if closeerr else None
    sp_res = [(g["hs"] - g["as_"]) + g["sp"] for g in games if g.get("sp") is not None]
    tt_res = [(g["hs"] + g["as_"]) - g["tot"] for g in games if g.get("tot") is not None]
    sd = lambda v: (sum(x * x for x in v) / len(v)) ** 0.5 if len(v) >= 30 else None
    s1, s2 = sd(sp_res), sd(tt_res)
    if s1:
        best["sigma"] = round(min(L["sigma"] * 1.25, max(L["sigma"] * 0.8, s1)), 2)
    if s2:
        best["tsigma"] = round(min(L["tsigma"] * 1.25, max(L["tsigma"] * 0.8, s2)), 2)
    best["date"] = today.isoformat()
    log(f"  tuned: home {best['hfa']}, market weight {best['wmk']}, half-life {best['half']}d, rest x{best.get('wrest')}, "
        f"model miss {best['mae']} vs closing line {best['mae_close']}, sigma {best.get('sigma')}/{best.get('tsigma')}")
    return best

# ---------------------------------------------------------------- NFL efficiency (EPA) from nflverse (free, GitHub)
NFL_ESPN_ABBR = {"1": "ATL", "2": "BUF", "3": "CHI", "4": "CIN", "5": "CLE", "6": "DAL", "7": "DEN", "8": "DET", "9": "GB", "10": "TEN",
                 "11": "IND", "12": "KC", "13": "LV", "14": "LA", "15": "MIA", "16": "MIN", "17": "NE", "18": "NO", "19": "NYG",
                 "20": "NYJ", "21": "PHI", "22": "ARI", "23": "PIT", "24": "LAC", "25": "SF", "26": "SEA", "27": "TB", "28": "WAS",
                 "29": "CAR", "30": "JAX", "33": "BAL", "34": "HOU"}
_EPA = {}
NFL_E = {}

def nfl_epa_rows(season=2026):
    """per team-game offensive EPA from nflverse stats_team_week; None if unavailable."""
    if season in _EPA:
        return _EPA[season]
    import csv, io
    rows = None
    try:
        req = urllib.request.Request(f"https://github.com/nflverse/nflverse-data/releases/download/stats_team/stats_team_week_{season}.csv",
                                     headers={"User-Agent": "Mozilla/5.0"})
        txt = urllib.request.urlopen(req, timeout=30).read().decode("utf-8")
        rows = []
        for r in csv.DictReader(io.StringIO(txt)):
            if r.get("season_type") != "REG" and r.get("season_type") != "POST":
                continue
            f = lambda k: float(r.get(k) or 0)
            rows.append(dict(wk=int(r["week"]), team=r["team"], opp=r["opponent_team"],
                             epa=f("passing_epa") + f("rushing_epa"), plays=f("attempts") + f("carries") + f("sacks_suffered")))
        log(f"  nflverse EPA: {len(rows)} team-games")
    except Exception as ex:
        log(f"  nflverse EPA unavailable ({str(ex)[:80]}) - NFL model runs on scores + market only")
    _EPA[season] = rows
    return rows

def nfl_epa_ratings(rows, before_wk, half_wk=6.0):
    """net EPA per game (offense minus defense allowed), recency weighted, from weeks < before_wk."""
    use = [r for r in rows if r["wk"] < before_wk]
    if not use:
        return None
    off, dfn = {}, {}
    for r in use:
        w = 0.5 ** ((before_wk - r["wk"]) / half_wk)
        off.setdefault(r["team"], []).append((w, r["epa"]))
        dfn.setdefault(r["opp"], []).append((w, r["epa"]))
    wm = lambda L: sum(w * v for w, v in L) / sum(w for w, _ in L) if L else 0.0
    return {t: wm(off.get(t, [])) - wm(dfn.get(t, [])) for t in set(off) | set(dfn)}

def backtest_league(key, L, res, today):
    """Walk-forward test (refit before every game day) over the last 3 weeks (4 for NFL).
    Grades my ratings against the closing line, picks the totals blend, and decides whether
    the model has earned a vote in each market (right more than 52% when it disagrees with the close)."""
    P = TUNE.get(key, {})
    games = sorted(res["games"], key=lambda g: g["d"])
    days = sorted({g["d"] for g in games})
    if len(games) < 80 or not days:
        return None
    start = (dt.date.fromisoformat(days[-1]) - dt.timedelta(days=28 if key == "nfl" else 21)).isoformat()
    sp_rows, tot_rows = [], []
    erows = nfl_epa_rows() if key == "nfl" else None
    ridx = team_rest_index(games); wr = P.get("wrest", 1.0)
    for d in [x for x in days if x >= start]:
        train = [g for g in games if g["d"] < d]
        test = [g for g in games if g["d"] == d]
        if len(train) < 40 or not test:
            continue
        fit = fit_ratings(key, L, res, dt.date.fromisoformat(d), games=train, params=P, store=False)
        if not fit:
            continue
        for g in test:
            h, a = g["h"], g["a"]
            if h not in fit["R"] or a not in fit["R"]:
                continue
            if g.get("sp") is not None:
                hf = 0 if g["n"] else fit["HCA"].get(h, fit["hfa"])
                pred = fit["R"][h] - fit["R"][a] + hf + wr * rest_only(key, d, h, a, ridx)
                ep = None
                if erows:
                    E = nfl_epa_ratings(erows, (dt.date.fromisoformat(d) - WEEK1["nfl"]).days // 7 + 1) or {}
                    eh, ea = E.get(NFL_ESPN_ABBR.get(h)), E.get(NFL_ESPN_ABBR.get(a))
                    ep = None if eh is None or ea is None else eh - ea + hf
                sp_rows.append((pred, -g["sp"], g["hs"] - g["as_"], ep if ep is not None else pred, g["hs"] - g["as_"]))
            if g.get("tot") is not None and fit.get("avgT") is not None:
                hh = 0 if g["n"] else fit["hfa"] / 2
                sc = (fit["avg"] + fit["O"][h] + fit["D"][a] + hh) + (fit["avg"] + fit["O"][a] + fit["D"][h] - hh)
                mk = fit["avgT"] + fit["T"].get(h, 0) + fit["T"].get(a, 0)
                tot_rows.append((sc, mk, g["tot"], g["hs"] + g["as_"]))
    if len(sp_rows) < 30:
        return None
    mae = lambda rows, f: round(sum(abs(f(r) - r[-1]) for r in rows) / len(rows), 2)
    def disagree(rows, f, close_i, th):
        dis = [r for r in rows if abs(f(r) - r[close_i]) >= th and r[-1] != r[close_i]]
        right = sum(1 for r in dis if (f(r) > r[close_i]) == (r[-1] > r[close_i]))
        return len(dis), (round(100 * right / len(dis)) if dis else None)
    out = {"bt_date": today.isoformat()}
    we = 0.0
    if erows:
        sc_ = {w: mae(sp_rows, lambda r, w=w: (1 - w) * r[0] + w * r[3]) for w in (0.0, 0.25, 0.5)}
        we = min(sc_, key=lambda w: sc_[w])
        out["wepa"] = we
    fsp = lambda r: (1 - we) * r[0] + we * r[3]
    n1, r1 = disagree(sp_rows, fsp, 1, 1.5)
    bt = {"sp": dict(n=len(sp_rows), old=mae(sp_rows, lambda r: r[0]), model=mae(sp_rows, fsp), close=mae(sp_rows, lambda r: r[1]), dis_n=n1, dis_right=r1)}
    if erows:
        bt["sp"]["epa_w"] = we
    out["trust_sp"] = bool(n1 >= 40 and r1 is not None and r1 >= 52)
    if len(tot_rows) >= 30:
        grid = [0.0, 0.5, 0.7, 0.85, 1.0]
        scores = {w: mae(tot_rows, lambda r, w=w: w * r[1] + (1 - w) * r[0]) for w in grid}
        wbest = min(grid, key=lambda w: scores[w])
        n2, r2 = disagree(tot_rows, lambda r: wbest * r[1] + (1 - wbest) * r[0], 2, 1.5)
        bt["tot"] = dict(n=len(tot_rows), old=scores[0.0], model=scores[wbest], close=mae(tot_rows, lambda r: r[2]), w=wbest, dis_n=n2, dis_right=r2)
        out["wtot"] = wbest
        out["trust_tot"] = bool(n2 >= 40 and r2 is not None and r2 >= 52)
    # forward test of the LIVE model (injuries, rest, travel included): when it disagreed with the line
    # by 1.5+ when first seen, did the closing line move toward it?
    fwd = {}
    for mk, m0, n0, c in (("sp", "msp0", "nsp0", "csp"), ("tot", "mtot0", "ntot0", "ctot"), ("trank", "tk0", "tkn0", "csp")):
        tw = aw = 0
        for v in PREDLOG.values():
            if v.get("lg") != key or v.get(m0) is None or v.get(c) is None or abs(v[m0] - v[n0]) < 1.5 or v[c] == v[n0]:
                continue
            if (v[c] - v[n0] > 0) == (v[m0] - v[n0] > 0): tw += 1
            else: aw += 1
        if tw + aw:
            fwd[mk] = dict(n=tw + aw, toward=round(100 * tw / (tw + aw)))
    bt["fwd"] = fwd
    out["bt"] = bt
    log(f"  backtest {key}: spreads model {bt['sp']['model']} vs close {bt['sp']['close']} (right {r1}% of {n1} disagreements)"
        + (f"; totals {bt['tot']['old']}→{bt['tot']['model']} vs close {bt['tot']['close']} (right {bt['tot']['dis_right']}%)" if "tot" in bt else ""))
    return out

def apply_tune():
    for k, t in TUNE.items():
        if k in LEAGUES:
            for f in ("sigma", "tsigma"):
                if t.get(f):
                    LEAGUES[k][f] = t[f]

# ---------------------------------------------------------------- edges
def evaluate(key, L, g, rt, inj):
    hm, aw = g["home"], g["away"]
    sig, tsig = L["sigma"], L["tsigma"]
    books = g.get("books") or []
    pin = g.get("pin")
    # Dec 12: some feeds hand us a book's spread with home/away flipped (Caesars Miami +7 vs -7 everywhere).
    # Line each book up with Pinnacle (or the median); flip clear mirror images, drop ambiguous near-pick'em ones.
    ref = pin.get("sp") if pin and pin.get("sp") is not None else None
    if ref is None:
        vals = sorted(b["sp"] for b in books if b.get("sp") is not None)
        ref = vals[len(vals) // 2] if len(vals) >= 3 else None
    if ref is not None:
        for b in books:
            sp = b.get("sp")
            if sp is None or b.get("book") == "Pinnacle" or sp == 0 or ref == 0 or (sp > 0) == (ref > 0):
                continue
            if abs(-sp - ref) + 1.0 < abs(sp - ref) and abs(ref) >= 2.5:
                b["sp"], b["sp_h"], b["sp_a"] = -sp, b.get("sp_a"), b.get("sp_h"); b["flipfix"] = True
            elif abs(sp - ref) >= 1.5:
                b["sp"] = b["sp_h"] = b["sp_a"] = None   # near pick'em and disagrees on who's favored: can't trust it
    e = dict()
    # model
    th = (rt or {}).get("teams", {}).get(hm["id"]); ta = (rt or {}).get("teams", {}).get(aw["id"])
    mu_m = tot_m = None
    if th and ta and th["gp"] >= 3 and ta["gp"] >= 3:
        lhfa = (rt or {}).get("hfa", L["hfa"])
        hfa = 0 if g["neutral"] else (th.get("hca") if th.get("hca") is not None else lhfa)
        e["hca"] = None if g["neutral"] else round(hfa, 1)
        mu_m = th["r"] - ta["r"] + hfa
        if key == "nfl" and NFL_E and TUNE.get("nfl", {}).get("wepa"):
            eh, ea = NFL_E.get(NFL_ESPN_ABBR.get(hm["id"])), NFL_E.get(NFL_ESPN_ABBR.get(aw["id"]))
            if eh is not None and ea is not None:
                we = TUNE["nfl"]["wepa"]
                mu_m = (1 - we) * mu_m + we * (eh - ea + hfa)
                e["epa"] = dict(h=round(eh, 1), a=round(ea, 1))
        hh = 0 if g["neutral"] else hfa / 2
        tot_m = (rt["avg"] + th["o"] + ta["d"] + hh) + (rt["avg"] + ta["o"] + th["d"] - hh)
        if rt.get("avgT") is not None and th.get("t") is not None and ta.get("t") is not None:
            wt = TUNE.get(key, {}).get("wtot", 0.7)
            tot_m = wt * (rt["avgT"] + th["t"] + ta["t"]) + (1 - wt) * tot_m
    model_ok = bool(th and ta and th.get("pg", 0) >= 5 and ta.get("pg", 0) >= 5)
    e["model_ok"] = model_ok
    adjs = []
    if mu_m is not None:
        a, notes = rest_travel(key, g, th, ta)
        wr = TUNE.get(key, {}).get("wrest", 1.0)
        mu_m += wr * a; adjs += notes if wr else []
        ih, wh = injury_impact(key, (inj.get(hm["id"]) or inj.get(hm["name"]) or []), PV.get(key, {}), (th or {}).get("gp", 0))
        ia, wa = injury_impact(key, (inj.get(aw["id"]) or inj.get(aw["name"]) or []), PV.get(key, {}), (ta or {}).get("gp", 0))
        if ih or ia:
            mu_m += ia - ih
            adjs += [f"{hm['short']}: " + "; ".join(wh)] if wh else []
            adjs += [f"{aw['short']}: " + "; ".join(wa)] if wa else []
    wx = g.get("wx")
    if tot_m is not None and wx and key in ("nfl", "cfb"):
        cut = 0.0
        if wx.get("wind", 0) > 12:
            cut += min(6.0, (wx["wind"] - 12) * 0.3)
        if wx.get("rain", 0) >= 2:
            cut += 1.5
        if cut:
            tot_m -= cut; adjs.append(f"Weather: {wx['wind']} mph wind{', rain' if wx.get('rain', 0) >= 2 else ''} → total −{cut:.1f}")
    # reverse line movement: most bets on one side, line moves the other way
    rlm = None
    pub = (g.get("pub") or {}).get("spread") or {}
    h = g.get("hist") or []
    k_ = "psp" if any(x.get("psp") is not None for x in h) else "bsp"
    vals = [x.get(k_) for x in h if x.get(k_) is not None]
    if pub.get("home") and pub.get("away") and len(vals) >= 2:
        mv = vals[-1] - vals[0]  # + means home got more points (moved toward away)
        heavy = "home" if (pub["home"].get("t") or 0) >= 60 else ("away" if (pub["away"].get("t") or 0) >= 60 else None)
        if heavy == "home" and mv >= 0.5:
            rlm = dict(side="away", t=pub["home"]["t"], mv=mv)
        elif heavy == "away" and mv <= -0.5:
            rlm = dict(side="home", t=pub["away"]["t"], mv=mv)
    if rlm:
        e["rlm"] = rlm
        if mu_m is not None:
            mu_m += 0.5 if rlm["side"] == "home" else -0.5
            adjs.append(f"Reverse line move toward {(hm if rlm['side']=='home' else aw)['short']} +0.5")
    e["adj"] = adjs
    e["model_sp"] = round(-mu_m, 1) if mu_m is not None else None
    if key == "cbb":
        e["trank_sp"] = torvik_sp(g)
    e["model_tot"] = round(tot_m, 1) if tot_m is not None else None
    def med(v):
        v = sorted(x for x in v if x is not None)
        return v[len(v) // 2] if v else None
    ref_sp = pin.get("sp") if pin and pin.get("sp") is not None else med([b.get("sp") for b in books])
    ref_tot = pin.get("tot") if pin and pin.get("tot") is not None else med([b.get("tot") for b in books])
    _mlv = [devig(b["ml_h"], b["ml_a"]) for b in books if b.get("ml_h") and b.get("ml_a")]
    ref_ml = devig(pin["ml_h"], pin["ml_a"]) if pin and pin.get("ml_h") and pin.get("ml_a") else med(_mlv)
    clean = []
    for b in books:
        b = dict(b)
        if ref_sp is not None and b.get("sp") is not None and abs(b["sp"] - ref_sp) > 4:
            log(f"    dropped {b.get('book')} spread {b['sp']} vs {ref_sp} ({aw['short']} @ {hm['short']})"); b["sp"] = None
        if ref_tot is not None and b.get("tot") is not None and abs(b["tot"] - ref_tot) > 7:
            log(f"    dropped {b.get('book')} total {b['tot']} vs {ref_tot} ({aw['short']} @ {hm['short']})"); b["tot"] = None
        if ref_ml is not None and b.get("ml_h") and b.get("ml_a"):
            pv = devig(b["ml_h"], b["ml_a"])
            spb = b.get("sp") if b.get("sp") is not None else ref_sp
            backwards = spb is not None and abs(spb) >= 2.5 and b["ml_h"] != b["ml_a"] and ((spb > 0) == (b["ml_h"] < b["ml_a"]))  # favorite on ML is the dog on the spread
            if pv is None or abs(pv - ref_ml) > 0.05 or backwards:   # flipped / stale moneyline (e.g. sides swapped)
                log(f"    dropped {b.get('book')} moneyline {b['ml_a']}/{b['ml_h']} ({aw['short']} @ {hm['short']})"); b["ml_h"] = b["ml_a"] = None
        clean.append(b)
    books = clean
    # fair price: Pinnacle first, else consensus of 2+ books
    src = None
    mu_f = tot_f = ml_f = None
    if pin:
        mu_f, tot_f, ml_f, n = fair_from_books(key, L, [pin])
        if n:
            src = "pin"
    if src is None and len(books) >= 2:
        mu_f, tot_f, ml_f, n = fair_from_books(key, L, books)
        if n >= 2:
            src = "cons"
        else:
            mu_f = tot_f = ml_f = None
    # Real lines only (Dec 10): Coach can get any book's posted number; an exact -110 pays him +100.
    e["src"] = src or ("book" if books else None)
    e["nbooks"] = len([b for b in books if b.get("book") != "My Book"])
    if mu_f is not None:
        e["fair_sp"] = round(-mu_f, 1)
    if tot_f is not None:
        e["fair_tot"] = round(tot_f, 1)
    if ml_f is not None:
        e["fair_ml_h"] = round(ml_f, 3)
    # every option at every book -> best per side
    best = {}
    def consider(mk, side, label, line, price, book, pw_f, pp_f, pw_m, pp_m, pts):
        if price is None:
            return
        price = float(price)
        rp = reprice(price) if (EVEN_MONEY and -110 <= round(price) <= -101) else price
        c = dict(mk=mk, side=side, label=label, line=line, price=rp, listed=price, book=book,
                 p_fair=None if pw_f is None else pw_f / max(1e-9, 1 - pp_f),
                 ev_fair=None if pw_f is None else ev_of(pw_f, pp_f, rp),
                 p_mod=None if pw_m is None else pw_m / max(1e-9, 1 - pp_m),
                 ev_mod=None if pw_m is None else ev_of(pw_m, pp_m, rp), pts=pts)
        k = (mk, side)
        score = lambda x: (x["ev_fair"] if x["ev_fair"] is not None else (x["ev_mod"] if x["ev_mod"] is not None else -dec(x["price"])))
        if k not in best or score(c) > score(best[k]):
            best[k] = c
    def _odd(b, m):   # v87: price way off from every other book at the same number = bad data, skip it
        def get(x):
            if m == "sp": return (x["sp"], x.get("sp_h"), x.get("sp_a")) if x.get("sp") is not None and x.get("sp_h") and x.get("sp_a") else None
            if m == "tot": return (x["tot"], x.get("o"), x.get("u")) if x.get("tot") is not None and x.get("o") and x.get("u") else None
            return (0, x.get("ml_h"), x.get("ml_a")) if x.get("ml_h") and x.get("ml_a") else None
        nv = lambda h, a: (1 / dec(h)) / (1 / dec(h) + 1 / dec(a))
        me = get(b)
        if not me: return False
        ps = sorted(nv(v[1], v[2]) for v in (get(x) for x in books if x is not b) if v and v[0] == me[0])
        return bool(ps) and abs(nv(me[1], me[2]) - ps[len(ps) // 2]) > 0.08
    for b in books:
        bk = b.get("book") or "Book"
        if b.get("sp") is not None and not _odd(b, "sp"):
            for side, team, sgn in (("home", hm, 1), ("away", aw, -1)):
                line = b["sp"] * sgn
                price = b.get("sp_h" if side == "home" else "sp_a") or -110
                f = spread_probs(key, mu_f, sig, b["sp"], side) if mu_f is not None else (None, 0)
                m = spread_probs(key, mu_m, sig, b["sp"], side) if mu_m is not None else (None, 0)
                pts = None if mu_m is None else sgn * (mu_m + b["sp"])
                consider("spread", side, f"{team['short'] or team['name']} {fmt_sp(line)}", line, price, bk, f[0], f[1], m[0], m[1], pts)
        if b.get("tot") is not None and not _odd(b, "tot"):
            for side, sgn in (("over", 1), ("under", -1)):
                price = b.get("o" if side == "over" else "u") or -110
                f = total_probs(tot_f, tsig, b["tot"], side) if tot_f is not None else (None, 0)
                m = total_probs(tot_m, tsig, b["tot"], side) if tot_m is not None else (None, 0)
                pts = None if tot_m is None else sgn * (tot_m - b["tot"])
                consider("total", side, f"{'Over' if sgn == 1 else 'Under'} {b['tot']:g}", b["tot"], price, bk, f[0], f[1], m[0], m[1], pts)
        if b.get("ml_h") and b.get("ml_a") and not _odd(b, "ml"):
            pmh = None if mu_m is None else spread_probs(key, mu_m, sig, 0, "home")
            pmh = None if pmh is None else pmh[0] / max(1e-9, pmh[0] + (1 - pmh[0] - pmh[1]))
            for side, team, price in (("home", hm, b["ml_h"]), ("away", aw, b["ml_a"])):
                pf = None if ml_f is None else (ml_f if side == "home" else 1 - ml_f)
                pm = None if pmh is None else (pmh if side == "home" else 1 - pmh)
                consider("ml", side, f"{team['short'] or team['name']} ML", None, price, bk, pf, 0.0, pm, 0.0, None)
    for c in best.values():
        if c["ev_fair"] is not None and c["ev_fair"] > 0.15:
            c["suspect"] = True
    cands = sorted(best.values(), key=lambda c: (["spread", "total", "ml"].index(c["mk"]), c["side"]))

    flag = rule_flag(key, hm, aw)
    verdict, stake, pick, why, tier = "PASS", 0, None, [], None

    def injured_out(team):
        lst = inj.get(team["id"]) or inj.get(team["name"]) or []
        outs = [i for i in lst if (i["s"] or "").lower() in ("out", "doubtful")]
        return outs, [i for i in outs if i.get("pos") == "QB"]

    def got(c):
        return f"{fmt_am(c['listed'])} (you get +100)" if c["listed"] != c["price"] else fmt_am(c["price"])

    if not cands:
        why.append("No lines posted yet.")
    elif src:
        TU = TUNE.get(key, {})
        def trusted(c):   # model only gets a vote in markets where it has beaten the close when it disagreed
            return TU.get("trust_tot" if c.get("mk") == "total" else "trust_sp", False)
        def thr_of(c):    # totals need a bigger cushion (Dec 10 decision)
            return 0.04 if src == "pin" else 0.05   # Dec 16: PLAY = +4% (spreads and totals); even money at every book
        def vetoed(c):
            if not (model_ok and c["p_mod"] is not None and trusted(c)):
                return False
            return c["p_mod"] < (0.5 if c.get("mk") == "total" else 0.47)
        pool = [c for c in cands if c["ev_fair"] is not None and not c.get("suspect")]
        ok_ = [c for c in pool if c["ev_fair"] >= thr_of(c) and not vetoed(c)]
        top = max(ok_, key=lambda c: c["ev_fair"], default=None) or max(pool, key=lambda c: c["ev_fair"], default=None)
        thr = thr_of(top) if top else 0.02
        disagree = bool(top) and vetoed(top)
        if top and top["ev_fair"] >= thr and not disagree:
            pick = top
            if src == "pin":
                strong = top["ev_fair"] >= 0.06 and (not (model_ok and trusted(top)) or (top["p_mod"] or 0) >= 0.52)
                verdict, stake, tier = "PLAY", (15 if strong else 10), ("STRONG" if strong else "PLAY")
                why.append(f"Best number: {top['label']} {got(top)} at {top['book']}. Pinnacle's no-vig price says it hits "
                           f"{top['p_fair']*100:.1f}% → {top['ev_fair']*100:+.1f}% expected value.")
            else:
                verdict, stake, tier = "LEAN", 10, "LEAN"
                why.append(f"Best number: {top['label']} {got(top)} at {top['book']}. No Pinnacle line, so fair price is the "
                           f"average of {e['nbooks']} books: {top['p_fair']*100:.1f}% → {top['ev_fair']*100:+.1f}% EV. A step weaker than Pinnacle.")
            if model_ok and top["p_mod"] is not None:
                why.append(f"My ratings give it {top['p_mod']*100:.0f}% ({'agrees' if top['p_mod'] >= 0.5 else 'neutral'})"
                           + ("." if trusted(top) else " — info only: in this market my ratings haven't beaten the closing line yet, so they don't get a vote."))
            elif not model_ok:
                why.append("My ratings are still learning these teams' market prices, so they stay out of this one.")
        else:
            nm = "Pinnacle's fair price" if src == "pin" else f"the {e['nbooks']}-book average"
            why.append(f"No book beats {nm} by enough ({int(thr*100)}%+) on any side — pass.")
            if disagree:
                why.append(f"My ratings also disagree with {top['label']} ({top['p_mod']*100:.0f}%).")
            if top:
                pick = top
                why.append(f"Closest: {top['label']} {got(top)} at {top['book']}, {top['ev_fair']*100:+.1f}% EV.")
    else:
        top = None
        if model_ok:
            top = max((c for c in cands if c["mk"] != "ml" and c["pts"] is not None and c["ev_mod"] is not None),
                      key=lambda c: c["pts"], default=None)
        if top and top["pts"] >= L["thresh"] and top["ev_mod"] >= 0.04:
            pick, verdict, stake, tier = top, "LEAN", 10, "LEAN"
            why.append(f"Only one book has this game. My ratings are {top['pts']:.1f} pts off on {top['label']} — weakest signal.")
            if top["mk"] == "spread":
                outs, qb = injured_out(hm if top["side"] == "home" else aw)
                if qb or (key == "nba" and len(outs) >= 2):
                    verdict, stake, tier = "PASS", 0, None
                    why.append("Passed: that team has key players out — the line probably knows, my ratings don't.")
        else:
            why.append("Only one book has this game and nothing to check it against — pass.")
            if top:
                pick = top
    if flag:
        verdict, stake, tier = "NO BET", 0, None
        why.insert(0, flag)
    e.update(verdict=verdict, stake=stake, tier=tier, why=why, flag=flag)
    # predicted closing line (home view): start from the sharpest current number, then lean on known movers
    mk_sp = pin.get("sp") if pin and pin.get("sp") is not None else med([b.get("sp") for b in books if b.get("book") != "My Book"])
    mk_tot = pin.get("tot") if pin and pin.get("tot") is not None else med([b.get("tot") for b in books if b.get("book") != "My Book"])
    if mk_sp is not None:
        pc = mk_sp
        ps = (g.get("pub") or {}).get("spread") or {}
        for side, sg in (("home", -1), ("away", 1)):
            x = ps.get(side) or {}
            gap = (x.get("m") or 0) - (x.get("t") or 0)
            if gap >= 10:
                pc += sg * min(1.0, gap / 40)
        if model_ok and e.get("model_sp") is not None:
            pc += 0.15 * (e["model_sp"] - mk_sp)
        hv = [x.get("psp") for x in (g.get("hist") or []) if x.get("psp") is not None]
        if len(hv) >= 2:
            pc += 0.3 * (hv[-1] - hv[-2])
        e["pred_sp"] = round(pc * 2) / 2
    if mk_tot is not None:
        pt = mk_tot
        pt_ = (g.get("pub") or {}).get("total") or {}
        for side, sg in (("over", 1), ("under", -1)):
            x = pt_.get(side) or {}
            gap = (x.get("m") or 0) - (x.get("t") or 0)
            if gap >= 10:
                pt += sg * min(1.5, gap / 30)
        if model_ok and e.get("model_tot") is not None:
            pt += 0.15 * (e["model_tot"] - mk_tot)
        e["pred_tot"] = round(pt * 2) / 2
    # Dec 10: a number only one book shows, far off every other book, is usually a stale feed (FanDuel 236.5 vs 233.5 everywhere).
    if pick and verdict in ("PLAY", "LEAN") and pick["mk"] in ("spread", "total"):
        def val(line, side):   # higher = better for the bettor
            return -line if side == "over" else line
        others = []
        for b in books:
            if (b.get("book") or "") in ("Pinnacle", "My Book", pick["book"]):
                continue
            if pick["mk"] == "total" and b.get("tot") is not None:
                others.append(val(b["tot"], pick["side"]))
            elif pick["mk"] == "spread" and b.get("sp") is not None:
                others.append(val(b["sp"] * (1 if pick["side"] == "home" else -1), pick["side"]))
        if len(others) >= 2:
            gap = val(pick["line"], pick["side"]) - max(others)
            if gap >= (1.5 if pick["mk"] == "total" else 1.0):
                e["lone"] = dict(book=pick["book"], gap=round(gap, 1))
                if tier == "STRONG":
                    tier, stake = "PLAY", 10
                    e.update(tier=tier, stake=stake)
                why.append(f"⚠️ Only {pick['book']} shows this number — every other book is {gap:g}+ pts worse. Often a stale feed: check the app before betting.")
    if pick and (pick.get("ev") or 0) > 0.15 and not e.get("lone"):   # nothing real is this big: almost always bad data
        e["lone"] = dict(book=pick["book"], gap=0, bad=True)
        if tier == "STRONG":
            tier, stake = "PLAY", 10; e.update(tier=tier, stake=stake)
        why.append(f"⚠️ +{pick['ev']*100:.0f}% is too big to be real. Usually bad data — check {pick['book']}'s app before betting.")
    r3 = lambda v: None if v is None else round(v, 3)
    if pick and pin and verdict in ("PLAY", "LEAN") and not e.get("lone"):
        h = g.get("hist") or []
        if pick["mk"] == "spread" and pin.get("sp") is not None:
            ps = [x.get("psp") for x in h if x.get("psp") is not None]
            sgn = 1 if pick["side"] == "home" else -1
            pin_side_now = pin["sp"] * sgn
            if len(ps) >= 2 and (ps[-1] - ps[0]) * sgn <= -0.5 and pick["line"] - pin_side_now >= 0.5:
                e["stale"] = dict(was=round(ps[0] * sgn, 1), now=pin_side_now)
        elif pick["mk"] == "total" and pin.get("tot") is not None:
            pt = [x.get("ptot") for x in h if x.get("ptot") is not None]
            sgn = 1 if pick["side"] == "under" else -1  # under wants higher numbers
            if len(pt) >= 2 and (pt[-1] - pt[0]) * sgn <= -0.5 and (pick["line"] - pin["tot"]) * sgn >= 0.5:
                e["stale"] = dict(was=pt[0], now=pin["tot"])
    if pick:
        ev = pick["ev_fair"] if pick["ev_fair"] is not None else pick["ev_mod"]
        e["pick"] = dict(mk=pick["mk"], side=pick["side"], label=pick["label"], line=pick["line"], price=pick["price"],
                         listed=pick["listed"], book=pick["book"], p_fair=r3(pick["p_fair"]), p_mod=r3(pick["p_mod"]),
                         ev=None if ev is None else round(ev * 100, 1), pts=None if pick["pts"] is None else round(pick["pts"], 1))
    e["cands"] = [dict(label=c["label"], mk=c["mk"], side=c["side"], line=c["line"], price=c["price"], listed=c["listed"],
                       book=c["book"], evp=None if c["ev_fair"] is None else round(c["ev_fair"] * 100, 1),
                       evm=None if c["ev_mod"] is None else round(c["ev_mod"] * 100, 1)) for c in cands]
    # team totals: Pinnacle line; "My Book" assumed to hang the same number at -110 (pays +100)
    tts = []
    if pin and not flag:
        tts_sig = tsig * 0.72
        for team, tk, sgn in (("home", "tt_h", 1), ("away", "tt_a", -1)):
            tt = pin.get(tk) or {}
            if tt.get("line") is None or not tt.get("o") or not tt.get("u"):
                continue
            fo = devig(tt["o"], tt["u"])
            if fo is None:
                continue
            tm = (hm if team == "home" else aw)
            nm = tm.get("short") or tm["name"]
            mod = None
            if model_ok and tot_m is not None and mu_m is not None:
                mod = (tot_m + sgn * mu_m) / 2
            # Pinnacle's fair team score (where over/under is 50/50), then the -110 number a normal book would hang
            fair = tt["line"] + tts_sig * ninv(min(0.97, max(0.03, fo)))
            bl = tt["line"]   # real posted number only
            opts = []
            for side in ("over", "under"):
                po_f = 1 - ncdf((bl - fair) / tts_sig)
                pf = po_f if side == "over" else 1 - po_f
                price_l = tt["o"] if side == "over" else tt["u"]
                price = reprice(price_l) if (EVEN_MONEY and -110 <= round(price_l) <= -101) else price_l
                ev = ev_of(pf, 0.0, price)
                pm = None
                if mod is not None:
                    po = 1 - ncdf((bl - mod) / tts_sig)
                    pm = po if side == "over" else 1 - po
                opts.append(dict(team=team, side=side, label=f"{nm} {'Over' if side == 'over' else 'Under'} {bl:g}", line=bl,
                                 price=price, listed=price_l, book="Pinnacle", p_fair=r3(pf), p_mod=r3(pm),
                                 ev=round(ev * 100, 1), pin_line=tt["line"], pin_o=tt["o"], pin_u=tt["u"], fair=round(fair, 1),
                                 model=None if mod is None else round(mod, 1)))
            best_o = max(opts, key=lambda x: x["ev"])
            tier = None
            tt_trust = TUNE.get(key, {}).get("trust_tot", False)
            if best_o["ev"] >= 4.0 and not (tt_trust and best_o["p_mod"] is not None and best_o["p_mod"] < 0.47) and best_o["ev"] <= 15:
                tier = "STRONG" if best_o["ev"] >= 6.0 and (not tt_trust or best_o["p_mod"] is None or best_o["p_mod"] >= 0.52) else "PLAY"
            for o_ in opts:
                o_["tier"] = tier if o_ is best_o else None
            tts.append(dict(team=team, line=tt["line"], o=tt["o"], u=tt["u"], model=opts[0]["model"], fair=round(fair, 1), fair_over=r3(fo), opts=opts,
                            pick=best_o if tier else None))
            for o_ in opts:
                e.setdefault("cands", []).append(dict(label=o_["label"], mk="tt", side=o_["side"], team=team, line=o_["line"], price=o_["price"],
                                                     listed=o_["listed"], book=o_["book"], evp=o_["ev"], evm=None))
    e["tt"] = tts
    g["edge"] = e
    g["teamstats"] = {"home": th, "away": ta}
    g["inj"] = {"home": inj.get(hm["id"]) or inj.get(hm["name"]) or [],
                "away": inj.get(aw["id"]) or inj.get(aw["name"]) or []}


# ---------------------------------------------------------------- live player props (Coach's logged prop bets)
LG_BY_PATH = {L["path"]: k for k, L in LEAGUES.items()}

def box_stats(path, gid):
    js = get_json(f"{ESPN}/{path}/summary?event={gid}", tries=2)
    out = {}
    for team in (js.get("boxscore") or {}).get("players", []) or []:
        for cat in team.get("statistics", []) or []:
            keys = cat.get("keys") or []
            for a in cat.get("athletes", []) or []:
                nm = (a.get("athlete") or {}).get("displayName")
                for k, v in zip(keys, a.get("stats", []) or []):
                    try:
                        out.setdefault(nm, {})[k] = float(str(v).replace(",", ""))
                    except Exception:
                        pass
    comp = ((js.get("header") or {}).get("competitions") or [{}])[0]
    st = (comp.get("status") or {}).get("type") or {}
    return out, st.get("state"), bool(st.get("completed")), st.get("shortDetail")

def update_props():
    bets = load("mybets.json", [])
    if isinstance(bets, dict):
        bets = bets.get("bets", [])
    props = load("props.json", {})
    games = {}
    for b in bets:
        if b.get("mk") != "prop" or not b.get("player") or not b.get("stat"):
            continue
        key = str(b["at"])
        if props.get(key, {}).get("final"):
            continue
        L = LEAGUES.get(b.get("lg"))
        if not L:
            continue
        if b["gid"] not in games:
            try:
                games[b["gid"]] = box_stats(L["path"], b["gid"])
            except Exception as e:
                log("  props: " + ", ".join(f"{v['player']} {v['value']:g}" for v in props.values()))
                games[b["gid"]] = None
        g = games[b["gid"]]
        if not g:
            continue
        stats, state, done, det = g
        if state == "pre":
            continue
        nm_ = b["player"]
        if nm_ not in stats:  # "Aaron Jones" vs "Aaron Jones Sr."
            nm_ = next((k for k in stats if k.startswith(b["player"]) or b["player"].startswith(k)), nm_)
        val = (stats.get(nm_) or {}).get(b["stat"], 0.0)
        props[key] = dict(player=b["player"], stat=b["stat"], value=val, line=b["line"], side=b["side"],
                          final=done, status=det)
    save("props.json", props)
    if props:
        log("  props: " + ", ".join(f"{v['player']} {v['value']:g}" for v in props.values()))

# ---------------------------------------------------------------- play tracking
def log_pred(g, predlog, closes, key=None):
    e = g.get("edge") or {}
    if g["state"] == "pre" and (e.get("pred_sp") is not None or e.get("pred_tot") is not None):
        o = g.get("odds") or {}; p = g.get("pin") or {}
        prev = predlog.get(g["id"]) or {}
        nsp = p.get("sp") if p.get("sp") is not None else o.get("sp")
        ntot = p.get("tot") if p.get("tot") is not None else o.get("tot")
        predlog[g["id"]] = dict(start=g["start"], psp=e.get("pred_sp"), ptot=e.get("pred_tot"), nsp=nsp, ntot=ntot, lg=key or prev.get("lg"))
        for k_ in ("msp0", "nsp0", "mtot0", "ntot0"):
            if k_ in prev: predlog[g["id"]][k_] = prev[k_]
        if "msp0" not in prev and e.get("model_sp") is not None and nsp is not None and e.get("model_ok"):
            predlog[g["id"]].update(msp0=e["model_sp"], nsp0=nsp)
        if "tk0" in prev: predlog[g["id"]]["tk0"] = prev["tk0"]; predlog[g["id"]]["tkn0"] = prev.get("tkn0")
        elif e.get("trank_sp") is not None and nsp is not None:
            predlog[g["id"]].update(tk0=e["trank_sp"], tkn0=nsp)
        if "mtot0" not in prev and e.get("model_tot") is not None and ntot is not None and e.get("model_ok"):
            predlog[g["id"]].update(mtot0=e["model_tot"], ntot0=ntot)
    c = closes.get(g["id"])
    if c and g["id"] in predlog and "csp" not in predlog[g["id"]]:
        csp = c.get("psp") if c.get("psp") is not None else c.get("bsp")
        ctot = c.get("ptot") if c.get("ptot") is not None else c.get("btot")
        if csp is not None or ctot is not None:
            predlog[g["id"]].update(csp=csp, ctot=ctot)

def play_signals(g, e, pk):
    s = []
    if e.get("model_ok") and pk.get("p_mod") is not None:
        s.append("model agrees" if pk["p_mod"] >= 0.5 else "model disagrees")
    r = e.get("rlm")
    if r and pk["mk"] == "spread":
        s.append("reverse move with" if r["side"] == pk["side"] else "reverse move against")
    pub = (g.get("pub") or {}).get("spread") or {}
    if pk["mk"] == "spread" and pub.get(pk["side"]):
        x = pub[pk["side"]]
        if (x.get("m") or 0) - (x.get("t") or 0) >= 15:
            s.append("sharp money with")
        if (x.get("t") or 0) >= 65:
            s.append("public side")
        elif (x.get("t") or 100) <= 35:
            s.append("fade the public")
    if e.get("src") == "pin":
        s.append("vs Pinnacle")
    elif e.get("src") == "cons":
        s.append("vs book average")
    if g.get("wx") and pk["mk"] == "total":
        s.append("weather game")
    if any("back-to-back" in a or "time zones" in a or "bye" in a for a in e.get("adj", [])):
        s.append("rest/travel spot")
    return s

def track_plays(g, key, plays, ts):
    e = g.get("edge") or {}
    pid = g["id"]
    if g["state"] != "pre":
        return
    pk = e.get("pick")
    if e.get("verdict") in ("PLAY", "LEAN") and pk:
        p = plays.get(pid) or dict(first=ts)
        p.update(lg=key, game=f"{g['away']['short']} @ {g['home']['short']}", start=g["start"], label=pk["label"],
                 mk=pk["mk"], side=pk["side"], line=pk["line"], price=pk["price"], listed=pk["listed"], book=pk["book"],
                 ev=pk["ev"], stake=e["stake"], tier=e["tier"], src=e["src"], last=ts, status="open",
                 sig=play_signals(g, e, pk))
        plays[pid] = p
    elif pid in plays and plays[pid].get("status") == "open":
        plays[pid]["status"] = "pulled"
        plays[pid]["last"] = ts

def grade_plays(plays, closes):
    for pid, p in plays.items():
        if p.get("status") != "open" or p.get("res"):
            continue
        c = closes.get(pid)
        if not c:
            continue
        cl = c.get("psp") if c.get("psp") is not None else c.get("bsp")
        ct = c.get("ptot") if c.get("ptot") is not None else c.get("btot")
        if p["mk"] == "spread" and cl is not None and p.get("line") is not None:
            close_side = cl if p["side"] == "home" else -cl
            p["close"] = close_side; p["clv"] = round(p["line"] - close_side, 1)
        if p["mk"] == "total" and ct is not None and p.get("line") is not None:
            p["close"] = ct; p["clv"] = round((ct - p["line"]) if p["side"] == "over" else (p["line"] - ct), 1)
        if not c.get("final"):
            continue
        m = (c["hs"] - c["as_"]) * (1 if p["side"] == "home" else -1)
        if p["mk"] == "spread":
            x = m + p["line"]
        elif p["mk"] == "ml":
            x = m
        else:
            t = c["hs"] + c["as_"]
            x = (t - p["line"]) if p["side"] == "over" else (p["line"] - t)
        res = "W" if x > 0 else ("L" if x < 0 else "P")
        p["res"] = res
        p["profit"] = round(p["stake"] * (dec(p["price"]) - 1), 2) if res == "W" else (-p["stake"] if res == "L" else 0)
        p["score"] = f"{c.get('away')} {int(c['as_'])} - {c.get('home')} {int(c['hs'])}"

# ---------------------------------------------------------------- per league
def gather_books(key, L, games, days):
    """attach g['books'] (all bettable books) and g['pin'] (Pinnacle)."""
    status = {}
    for g in games:
        o = g.get("odds") or {}
        g["books"] = []
        if o:
            g["books"].append(dict(book=o.get("book") or "ESPN", sp=o.get("sp"), sp_h=o.get("sp_h_price"), sp_a=o.get("sp_a_price"),
                                   tot=o.get("tot"), o=o.get("o_price"), u=o.get("u_price"), ml_h=o.get("ml_h"), ml_a=o.get("ml_a")))
    def add(ext_games, label):
        mp = match_games(games, ext_games, label)
        n = 0
        for g in games:
            if g["id"] not in mp:
                continue
            x, flipped = mp[g["id"]]
            if x.get("pub"):
                pb = x["pub"]
                if flipped:
                    pb = {k: ({"home": v.get("away"), "away": v.get("home")} if k != "total" else v) for k, v in pb.items()}
                g["pub"] = pb
            nb = lambda x: norm(x).replace(" ", "")   # "Draft Kings" (ESPN) == "DraftKings"
            have = {nb(b["book"]) for b in g["books"]}
            for b in x["books"]:
                b2 = flip_line(b) if flipped else b
                if nb(b2["book"]) in have:
                    # replace the older copy with the fuller / direct one
                    g["books"] = [bb for bb in g["books"] if nb(bb["book"]) != nb(b2["book"])]
                g["books"].append(b2); have.add(nb(b2["book"]))
            n += 1
        return n
    try:
        pg = pinnacle(L)
        mp = match_games(games, pg, "pinnacle")
        for g in games:
            if g["id"] in mp:
                x, flipped = mp[g["id"]]
                g["pin"] = flip_line(x) if flipped else {k: x.get(k) for k in ("book", "sp", "sp_h", "sp_a", "tot", "o", "u", "ml_h", "ml_a")}
                g["pin"]["tt_h"], g["pin"]["tt_a"] = (x.get("tt_a"), x.get("tt_h")) if flipped else (x.get("tt_h"), x.get("tt_a"))
                if x.get("props"):
                    g["props"] = x["props"]
        status["Pinnacle"] = len(mp)
        log(f"  pinnacle: {len(pg)} games, matched {len(mp)}")
    except Exception as ex:
        status["Pinnacle"] = None
        log(f"  pinnacle failed ({str(ex)[:100]})")
    if key in FD_TABS:
        try:
            fdp = fanduel_props(key, dt.datetime.now(UTC))
            mpf = match_games(games, fdp, "fanduel")
            for g in games:
                if g["id"] in mpf:
                    merge_fd_props(g, mpf[g["id"]][0]["props"])
            status["FanDuel props"] = len(mpf)
        except Exception as ex:
            log(f"  fanduel props failed ({str(ex)[:100]})")
    try:
        an = action_network(key, days)
        status["Action Network"] = add(an, "action")
        log(f"  action network: {len(an)} games, matched {status['Action Network']}")
    except Exception as ex:
        status["Action Network"] = None
        log(f"  action network failed ({str(ex)[:100]})")
    try:   # DraftKings direct replaces Action Network's DraftKings copy (if GitHub isn't blocked)
        dkl = draftkings_lines(key, dt.datetime.now(UTC))
        status["DraftKings lines"] = add(dkl, "draftkings lines")
        log(f"  draftkings direct: matched {status['DraftKings lines']}")
    except Exception as ex:
        status["DraftKings lines"] = None
        log(f"  draftkings lines failed ({str(ex)[-120:]})")
    try:   # FanDuel direct replaces Action Network's (sometimes stale) FanDuel copy
        fdl = fanduel_lines(key, dt.datetime.now(UTC))
        status["FanDuel lines"] = add(fdl, "fanduel lines")
        log(f"  fanduel direct: matched {status['FanDuel lines']}")
    except Exception as ex:
        status["FanDuel lines"] = None
        log(f"  fanduel lines failed ({str(ex)[-160:]})")
    try:
        bv = bovada(key)
        status["Bovada"] = add(bv, "bovada")
        log(f"  bovada: {len(bv)} games, matched {status['Bovada']}")
    except Exception as ex:
        status["Bovada"] = None
        log(f"  bovada failed ({str(ex)[:100]})")
    return status

def refresh_league(key, L, now, full, hist, closes, plays):
    log(f"== {L['name']}")
    today = now.astimezone(ET).date()
    if key == "nfl":
        rows_ = nfl_epa_rows()
        NFL_E.clear()
        if rows_:
            NFL_E.update(nfl_epa_ratings(rows_, (today - WEEK1["nfl"]).days // 7 + 2) or {})
    if key == "cbb" and (full or not BT):
        try:
            BT.clear(); BT.update(load_torvik(today)); log(f"  torvik ratings: {len(BT)} teams")
        except Exception as ex:
            log(f"  torvik failed ({str(ex)[-100:]})")
    if full:
        res = update_results(key, L, today)
        if (TUNE.get(key) or {}).get("date") != today.isoformat():
            try:
                t = tune_league(key, L, res, today)
                if t:
                    old_bt = {k_: TUNE.get(key, {}).get(k_) for k_ in ("wtot", "trust_sp", "trust_tot", "bt", "bt_date")}
                    TUNE[key] = t; apply_tune()
                    TUNE[key].update({k_: v_ for k_, v_ in old_bt.items() if v_ is not None})
                bt_ = TUNE.get(key, {}).get("bt_date")
                if key != "cfb" and (not bt_ or (today - dt.date.fromisoformat(bt_)).days >= 1):
                    b = backtest_league(key, L, res, today)
                    if b:
                        TUNE.setdefault(key, {}).update(b)
            except Exception as ex:
                log(f"  tuning failed {ex}")
        rt = fit_ratings(key, L, res, today)
    else:
        rt = load(f"ratings/{key}.json", None)
    days = [today + dt.timedelta(days=i) for i in range(L["days"])]
    games = []
    for d in days:
        games += espn_day(L, d)
    seen = set(); uniq = []
    for g in games:
        if g["id"] not in seen:
            seen.add(g["id"]); uniq.append(g)
    games = uniq
    log(f"  games {len(games)}")
    status = gather_books(key, L, games, days)
    inj = espn_injuries(L)
    if key not in PV:
        try:
            PV[key] = player_values(key, L)
            log(f"  player values: {len(PV[key])}")
        except Exception as ex:
            PV[key] = {}; log(f"  player values failed {str(ex)[-80:]}")
    for g in games:
        note_home(g)
        if key in ("nfl", "cfb") and g["state"] == "pre":
            try:
                g["wx"] = weather_for(g)
            except Exception as ex:
                log(f"  weather failed {str(ex)[-60:]}")
    ts = now.strftime("%Y-%m-%dT%H:%MZ")
    for g in games:
        if g["state"] == "pre":
            o, p = g.get("odds") or {}, g.get("pin") or {}
            bks = [b for b in g["books"] if b.get("sp") is not None]
            best_sp = None
            snap = dict(t=ts, bsp=o.get("sp") if o.get("sp") is not None else (bks[0]["sp"] if bks else None),
                        btot=o.get("tot"), psp=p.get("sp"), ptot=p.get("tot"), bmh=o.get("ml_h"), pmh=p.get("ml_h"))
            h = hist.setdefault(g["id"], [])
            if not h and (o.get("sp_open") is not None or o.get("tot_open") is not None):
                h.append(dict(t="open", bsp=o.get("sp_open"), btot=o.get("tot_open")))
            if not h or any(h[-1].get(k) != snap[k] for k in ("bsp", "btot", "psp", "ptot", "bmh", "pmh")):
                h.append(snap)
            hist[g["id"]] = h[:1] + h[-39:] if len(h) > 40 else h
        g["hist"] = hist.get(g["id"], [])
        evaluate(key, L, g, rt, inj)
        track_plays(g, key, plays, ts)
        log_pred(g, PREDLOG, closes, key)
        if g["state"] in ("in", "post"):
            c = closes.setdefault(g["id"], dict(lg=key, start=g["start"], home=g["home"]["short"], away=g["away"]["short"]))
            if "bsp" not in c and g["hist"]:
                last = g["hist"][-1]
                c.update(bsp=last.get("bsp"), btot=last.get("btot"), psp=last.get("psp"), ptot=last.get("ptot"))
            if g["completed"]:
                c.update(hs=g["hs"], as_=g["as_"], final=True)
    return dict(key=key, name=L["name"], pin=bool(status.get("Pinnacle")), sources=status, updated=ts, games=games,
                rated=(rt or {}).get("count", 0), results=(rt or {}).get("n", 0))

# ---------------------------------------------------------------- phone alerts (ntfy) + morning recap
NTFY_TOPIC = "sharpside-jb3-q7m4x2"   # Coach subscribes to this in the free ntfy app

def ntfy(title, msg, tags="", prio="default", click="https://scorpsbaseballjb3.github.io/sharpside/"):
    try:
        req = urllib.request.Request(f"https://ntfy.sh/{NTFY_TOPIC}", data=msg.encode("utf-8"), method="POST",
                                     headers={"Title": title.encode("ascii", "ignore").decode() or "Sharp Side",
                                              "Tags": tags, "Priority": prio, "Click": click})
        urllib.request.urlopen(req, timeout=15).read()
        return True
    except Exception as e:
        log(f"  ntfy failed: {e}")
        return False

def _sp(v):
    return f"{v:+g}" if v else "PK"

def _cover(b, c):
    """grade a straight bet (spread/total/team total) from a final score; None if it can't."""
    hs, as_ = c.get("hs"), c.get("as_")
    if hs is None or as_ is None or b.get("line") is None:
        return None
    mk, side, L = b.get("mk"), b.get("side"), b["line"]
    if mk == "spread":
        x = (hs - as_ if side == "home" else as_ - hs) + L
    elif mk == "total":
        x = (hs + as_ - L) if side == "over" else (L - hs - as_)
    elif mk == "tt":
        t = hs if b.get("team") == "home" else as_
        x = (t - L) if side == "over" else (L - t)
    else:
        return None
    return "W" if x > 0 else "L" if x < 0 else "P"

def _profit(res, stake, price):
    if res == "W":
        return stake * (price / 100 if price > 0 else 100 / abs(price))
    return -stake if res == "L" else 0.0

def ri_plays(key, g):
    """plays at RI Sportsbook (Caesars prices) vs the page's fair line; -110..-101 pays even money."""
    e = g.get("edge") or {}
    b = next((x for x in g.get("books") or [] if (x.get("book") or "").lower().startswith("caesars")), None)
    if not b or e.get("fair_sp") is None:
        return []
    T = TUNE.get(key, {}); L = LEAGUES[key]
    sg, ts = T.get("sigma") or L["sigma"], T.get("tsigma") or L["tsigma"]
    dec_ = lambda a: 1 + a / 100 if a > 0 else 1 + 100 / abs(a)
    em_ = lambda a: 100 if -110 <= round(a) <= -101 else a
    H, A = g["home"].get("short") or g["home"]["name"], g["away"].get("short") or g["away"]["name"]
    mu = -e["fair_sp"]; out = []
    if b.get("sp") is not None and b.get("sp_h") and b.get("sp_a"):
        x = b["sp"]
        for lab, p_, pr in ((f"{H} {_sp(x)}", 1 - ncdf((-x - mu) / sg), b["sp_h"]), (f"{A} {_sp(-x)}", ncdf((-x - mu) / sg), b["sp_a"])):
            out.append((p_ * dec_(em_(pr)) - 1, lab, pr))
    if e.get("fair_tot") is not None and b.get("tot") is not None and b.get("o") and b.get("u"):
        po = 1 - ncdf((b["tot"] - e["fair_tot"]) / ts)
        out.append((po * dec_(em_(b["o"])) - 1, f"Over {b['tot']:g}", b["o"]))
        out.append(((1 - po) * dec_(em_(b["u"])) - 1, f"Under {b['tot']:g}", b["u"]))
    return [(round(ev * 100, 1), lab, pr) for ev, lab, pr in out if 0.04 <= ev <= 0.15]

def alerts_and_recap(board, plays, closes, now, et):
    st = load("alerts.json", None)
    first = st is None
    st = st or {"sent": {}}
    sent = st.setdefault("sent", {})
    games = [(lg["key"], g) for lg in board.get("leagues", []) for g in lg["games"]]
    mybets = (load("mybets.json", {}) or {}).get("bets", [])
    open_gids = {b.get("gid") for b in mybets if not b.get("res")}
    watch = load("watch.json", [])
    out = []
    day_ok = 6 <= et.hour or et.hour < 2
    for key, g in games:
        if g.get("state") != "pre":
            continue
        try:
            stt = dt.datetime.fromisoformat(g["start"].replace("Z", "+00:00"))
        except Exception:
            continue
        hrs = (stt - now).total_seconds() / 3600
        if hrs < 0 or hrs > 36:
            continue
        nm = f"{g['away'].get('short') or g['away']['name']} @ {g['home'].get('short') or g['home']['name']}"
        when = stt.astimezone(ET).strftime("%a %-I:%M %p")
        e = g.get("edge") or {}
        pk = e.get("pick") or {}
        # 1) new STRONG plays
        if e.get("tier") == "STRONG" and pk and not e.get("flag"):
            k = f"strong|{g['id']}|{pk.get('label')}"
            if k not in sent:
                out.append((k, "STRONG play", f"{pk.get('label')} ({pk.get('listed'):+g}) · {nm} · {when} · +{pk.get('ev')}% EV", "star"))
        for t in e.get("tt") or []:
            tp = t.get("pick")
            if tp and tp.get("tier") == "STRONG":
                k = f"strongtt|{g['id']}|{tp['label']}"
                if k not in sent:
                    out.append((k, "STRONG team total", f"{tp['label']} · {nm} · {when} · +{tp['ev']}% EV", "star"))
        # 2) lagging books: Pinnacle moved 1+ in 24h and books still on the old number
        h = [x for x in (g.get("hist") or []) if x.get("t") and x["t"] != "open"]
        try:
            h = [x for x in h if (now - dt.datetime.fromisoformat(x["t"].replace("Z", "+00:00"))).total_seconds() <= 86400]
        except Exception:
            h = []
        ps = [x.get("psp") for x in h if x.get("psp") is not None]
        if len(ps) >= 2 and h and abs(ps[-1] - ps[0]) >= 1:
            last = h[-1]
            b_, p_ = last.get("bsp"), last.get("psp")
            if b_ is not None and p_ is not None and abs(b_ - p_) >= 1 and (b_ - p_) * (ps[-1] - ps[0]) < 0:
                hn, an = g["home"].get("short") or g["home"]["name"], g["away"].get("short") or g["away"]["name"]
                grab = f"{hn} {_sp(b_)}" if b_ > p_ else f"{an} {_sp(-b_)}"
                k = f"lag|{g['id']}|{b_}"
                if k not in sent:
                    out.append((k, "Books lagging", f"Grab {grab} · {nm} · books {_sp(b_)}, Pinnacle {_sp(p_)} · {when}", "turtle"))
        # 3) key injuries (worth 1.5+ points) on games inside 36h
        for a in e.get("adj") or []:
            for part in re.split(r";\s*", a.split(": ", 1)[-1]) if ": " in a else []:
                m = re.match(r"(.+?) (Out|Doubtful)\s*[−-]([\d.]+)", part)
                if m and (float(m.group(3)) >= 2.5 or (float(m.group(3)) >= 1.5 and g["id"] in open_gids)):
                    k = f"inj|{g['id']}|{m.group(1)}|{m.group(2)}"
                    if k not in sent:
                        mine = " · YOU HAVE A BET ON THIS GAME" if g["id"] in open_gids else ""
                        out.append((k, "Key injury", f"{m.group(1)} {m.group(2)} (worth ~{m.group(3)} pts) · {nm} · {when}{mine}", "ambulance"))
        # 3b) his placed bets: tell him when the sharp line moves 1.5+ for or against his number
        pin_ = g.get("pin") or {}
        for b in mybets:
            if b.get("gid") != g["id"] or b.get("res") or b.get("line") is None or b.get("mk") not in ("spread", "total"):
                continue
            if b["mk"] == "spread" and pin_.get("sp") is not None:
                now_l = pin_["sp"] if b.get("side") == "home" else -pin_["sp"]
                diff = b["line"] - now_l          # + = he has more points than the market now
            elif b["mk"] == "total" and pin_.get("tot") is not None:
                now_l = pin_["tot"]
                diff = (now_l - b["line"]) if b.get("side") == "over" else (b["line"] - now_l)
            else:
                continue
            if abs(diff) >= 1.5:
                k = f"mv|{b.get('at')}|{'up' if diff > 0 else 'dn'}"
                if k not in sent:
                    good = diff > 0
                    out.append((k, "Your bet: line moved" if good else "Your bet: line moved against you",
                                f"{b.get('label')} · sharp line now {now_l:+g} · you're {abs(diff):g} pts {'better' if good else 'worse'} than the market · {nm}",
                                "chart_with_upwards_trend" if good else "chart_with_downwards_trend"))
        # 4) watch targets Coach asked Claude to track (data/watch.json)
        o = g.get("odds") or {}
        for w in watch:
            if w.get("gid") != g["id"]:
                continue
            mk, L = w.get("mk"), w.get("line")
            cur = o.get("sp") if mk == "sp_h" else (-o["sp"] if mk == "sp_a" and o.get("sp") is not None else None) if mk in ("sp_h", "sp_a") else o.get("tot")
            if cur is None or L is None:
                continue
            hit = cur >= L if mk in ("sp_h", "sp_a", "un") else cur <= L
            k = f"watch|{g['id']}|{mk}|{L}"
            if hit and k not in sent:
                out.append((k, "Target hit", f"{w.get('label')} · books now {cur:g} · {nm} · {when}", "dart"))
    rank = {"dart": 0, "star": 1, "turtle": 2, "ambulance": 3}
    out.sort(key=lambda x: rank.get(x[3], 9))
    if first:   # first run: remember what's already out there instead of blasting a pile of alerts
        for k, *_ in out:
            sent[k] = now.strftime("%Y-%m-%dT%H:%MZ")
        out = []
    if day_ok:
        for k, title, msg, tag in out[:8]:
            if ntfy(title, msg, tag, "high" if tag in ("dart", "turtle") else "default"):
                sent[k] = now.strftime("%Y-%m-%dT%H:%MZ")
        for k, *_ in out[8:]:
            sent[k] = now.strftime("%Y-%m-%dT%H:%MZ")   # don't flood; mark the rest as seen
    # 5) morning recap (once a day, 7 AM ET or later)
    today = et.date().isoformat()
    if et.hour >= 7 and st.get("recap_day") != today:
        yday = (et.date() - dt.timedelta(days=1)).isoformat()
        def eday(s):
            try:
                return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(ET).date().isoformat()
            except Exception:
                return ""
        pg = [p for p in plays.values() if eday(p.get("start", "")) == yday and p.get("status") == "open" and p.get("res")]
        w = sum(p["res"] == "W" for p in pg); l = sum(p["res"] == "L" for p in pg); pu = sum(p["res"] == "P" for p in pg)
        prof = sum(p.get("profit") or 0 for p in pg)
        clvs = [p["clv"] for p in pg if p.get("clv") is not None]
        mine = []
        for b in mybets:
            c = closes.get(b.get("gid")) or {}
            if eday(c.get("start") or "") != yday or not c.get("final"):
                continue
            r = b.get("res") or _cover(b, c)
            if r:
                mine.append((r, _profit(r, b.get("stake", 0), b.get("price", 100))))
        mw = sum(r == "W" for r, _ in mine); ml_ = sum(r == "L" for r, _ in mine); mp = sum(r == "P" for r, _ in mine)
        mprof = sum(x for _, x in mine)
        best = sorted([(g["edge"]["pick"], g) for _, g in games if g.get("state") == "pre" and (g.get("edge") or {}).get("pick")
                       and (g["edge"].get("verdict") == "PLAY") and eday(g["start"]) == today],
                      key=lambda x: -(x[0].get("ev") or 0))[:3]
        rc = dict(day=today, yday=yday,
                  page=dict(w=w, l=l, p=pu, profit=round(prof, 2), clv=round(sum(clvs) / len(clvs), 2) if clvs else None,
                            beat=round(100 * sum(c > 0 for c in clvs) / len(clvs)) if clvs else None),
                  mine=dict(w=mw, l=ml_, p=mp, profit=round(mprof, 2)),
                  best=[dict(label=p["label"], game=f"{g['away'].get('short')} @ {g['home'].get('short')}", ev=p.get("ev"), tier=g["edge"].get("tier"),
                             start=g["start"]) for p, g in best])
        save("recap.json", rc)
        msg = (f"Page plays {w}-{l}" + (f"-{pu}" if pu else "") + f", {'+' if prof >= 0 else '-'}${abs(prof):.0f}"
               + (f", CLV {rc['page']['clv']:+.1f}" if rc["page"]["clv"] is not None else "")
               + (f"\nYour bets {mw}-{ml_}" + (f"-{mp}" if mp else "") + f", {'+' if mprof >= 0 else '-'}${abs(mprof):.0f}" if mine else "")
               + ("\nToday: " + "; ".join(f"{b['label']} (+{b['ev']}%)" for b in rc["best"]) if rc["best"] else ""))
        ntfy("Sharp Side morning recap", msg, "sunrise")
        st["recap_day"] = today
    # 5b) nightly RI list: tomorrow's STRONG plays at RI, so he can bet before the numbers move by morning
    if et.hour >= 23 and st.get("ri_night") != today:
        tom = (et.date() + dt.timedelta(days=1)).isoformat()
        picks = []
        for key, g in games:
            if g.get("state") != "pre":
                continue
            try:
                gd = dt.datetime.fromisoformat(g["start"].replace("Z", "+00:00")).astimezone(ET)
            except Exception:
                continue
            if gd.date().isoformat() != tom:
                continue
            for ev, lab, pr in ri_plays(key, g):
                if ev >= 6.0:
                    picks.append((ev, f"{lab} ({pr:+g}) {gd.strftime('%-I:%M%p').lower()} +{ev}%"))
        picks.sort(reverse=True)
        if picks:
            ntfy(f"{len(picks)} STRONG at RI for tomorrow", "Bet tonight, before morning moves:\n" + "\n".join(x for _, x in picks[:8]), "dart", "high",
                 click="https://scorpsbaseballjb3.github.io/sharpside/")
        st["ri_night"] = today
    # 6) weekly report alert: week runs Sat-Fri night; ping Saturday 9 AM ET+
    if et.weekday() == 5 and et.hour >= 9 and st.get("weekly_day") != today:
        ntfy("Sharp Side weekly report", "Your week (Sat-Fri) is ready. Tap to open the Report tab, then 'Weekly report' to make the PDF.",
             "page_facing_up", click="https://scorpsbaseballjb3.github.io/sharpside/?report=week")
        st["weekly_day"] = today
    cut = (now - dt.timedelta(days=4)).strftime("%Y-%m-%d")
    st["sent"] = {k: v for k, v in sent.items() if v[:10] >= cut}
    save("alerts.json", st)

LEGAL_BOOKS = {"Caesars", "FanDuel", "DraftKings", "bet365", "BetRivers", "Fanatics", "BetMGM", "Bally Bet", "ESPN BET"}
def _book_odd(books, b, m):
    def get(x):
        if m == "sp": return (x["sp"], x.get("sp_h"), x.get("sp_a")) if x.get("sp") is not None and x.get("sp_h") and x.get("sp_a") else None
        if m == "tot": return (x["tot"], x.get("o"), x.get("u")) if x.get("tot") is not None and x.get("o") and x.get("u") else None
        return (0, x.get("ml_h"), x.get("ml_a")) if x.get("ml_h") and x.get("ml_a") else None
    nv = lambda h, a: (1 / dec(h)) / (1 / dec(h) + 1 / dec(a))
    me = get(b)
    if not me: return True
    if m != "ml":   # alt lines / junk: line far from the other books, or a silly price for a main line
        lines = sorted(v[0] for v in (get(x) for x in books) if v)
        med = lines[len(lines) // 2]
        if abs(me[0] - med) > (1.5 if m == "sp" else 3.0) or not all(-250 <= p <= 250 for p in (me[1], me[2])): return True
    ps = sorted(nv(v[1], v[2]) for v in (get(x) for x in books if x is not b) if v and v[0] == me[0])
    return bool(ps) and abs(nv(me[1], me[2]) - ps[len(ps) // 2]) > 0.08
def recent_offers(board, prev):
    """Group tracker (Dec 18): g["rb"] = best price per side+line offered at a LEGAL book in the last 15 min.
    [[side, line, price, book, unix_ts], ...]  side: sp_h sp_a o u ml_h ml_a (line from that side's view; ml line 0)"""
    now = int(time.time()); keep = now - 15 * 60
    old = {}
    for L in (prev or {}).get("leagues", []):
        for g in L.get("games", []):
            old[str(g.get("id"))] = [r for r in (g.get("rb") or []) if r[4] >= keep]
    for L in board.get("leagues", []):
        for g in L.get("games", []):
            books = [b for b in (g.get("books") or []) if b.get("book") in LEGAL_BOOKS]
            best = {}
            def put(k, line, price, book, ts):
                if price is None or line is None: return
                key = (k, float(line)); cur = best.get(key)
                if cur is None or dec(price) > dec(cur[2]) or (dec(price) == dec(cur[2]) and ts > cur[4]):
                    best[key] = [k, float(line), float(price), book, ts]
            for r in old.get(str(g.get("id")), []): put(*r)
            for b in books:
                bk = b["book"]
                if not _book_odd(books, b, "sp"):
                    put("sp_h", b["sp"], b["sp_h"], bk, now); put("sp_a", -b["sp"], b["sp_a"], bk, now)
                if not _book_odd(books, b, "tot"):
                    put("o", b["tot"], b["o"], bk, now); put("u", b["tot"], b["u"], bk, now)
                if not _book_odd(books, b, "ml"):
                    put("ml_h", 0, b["ml_h"], bk, now); put("ml_a", 0, b["ml_a"], bk, now)
            g["rb"] = sorted(best.values())
def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "auto"
    only = sys.argv[2].split(",") if len(sys.argv) > 2 else None
    now = dt.datetime.now(UTC)
    et = now.astimezone(ET)
    board = load("games.json", None)
    if mode == "auto":
        mode = "full" if (board is None or (et.hour == 7) or
                          board.get("day") != et.date().isoformat()) else "lines"  # Dec 10: every round refreshes all lines (pregame-only left lines stale all afternoon)
    keys = list(LEAGUES)
    if only:
        keys = [k for k in keys if k in only]
    if mode == "lines":
        pass  # refresh every league's lines/injuries/plays, keep ratings as-is (fast)
    if mode == "pregame":
        due = set()
        for lg in (board or {}).get("leagues", []):
            for g in lg["games"]:
                if g.get("state") == "in":
                    due.add(lg["key"]); continue
                if g.get("state") != "pre":
                    continue
                try:
                    st = dt.datetime.fromisoformat(g["start"].replace("Z", "+00:00"))
                except Exception:
                    continue
                mins = (st - now).total_seconds() / 60
                if 55 <= mins <= 125:
                    due.add(lg["key"])
            # live games: keep scores, closing lines and grading moving
            for g in lg["games"]:
                if g.get("state") == "in" or (g.get("state") == "pre" and g.get("start", "") <= now.strftime("%Y-%m-%dT%H:%MZ")):
                    due.add(lg["key"])
        keys = [k for k in keys if k in due]
        if not keys:
            log("pregame: nothing starting in the next 1-2 hours")
            try:
                update_props()
            except Exception as e:
                log(f"props failed {e}")
            return
    log(f"mode={mode} leagues={keys} at {et:%Y-%m-%d %H:%M} ET")
    TEAMS.update(load("teams.json", {}))
    TUNE.update(load("tune.json", {})); apply_tune()
    PREDLOG.update(load("predlog.json", {}))
    GEO.update(load("geo.json", {}))
    hist = load("history.json", {})
    closes = load("closes.json", {})
    CLOSES.update(closes)
    plays = load("plays.json", {})
    old = {lg["key"]: lg for lg in (board or {}).get("leagues", [])}
    for k in keys:
        try:
            old[k] = refresh_league(k, LEAGUES[k], now, mode == "full", hist, closes, plays)
        except Exception as e:
            import traceback; traceback.print_exc()
            log(f"  {k} failed: {e}")
    closes.update({k: v for k, v in CLOSES.items() if k in closes and v.get("final") and not closes[k].get("final")})
    grade_plays(plays, closes)
    try:
        update_props()
    except Exception as e:
        log(f"props failed {e}")
    live_ids = {g["id"] for lg in old.values() for g in lg["games"]}
    hist = {k: v for k, v in hist.items() if k in live_ids}
    cutoff = (now - dt.timedelta(days=200)).isoformat()[:10]
    closes = {k: v for k, v in closes.items() if (v.get("start") or "") >= cutoff}
    plays = {k: v for k, v in plays.items() if (v.get("start") or "") >= cutoff}
    order = [k for k in LEAGUES if k in old]
    try:
        stamp_line_age([old[k] for k in order], board, now.strftime("%Y-%m-%dT%H:%M:%SZ"))
    except Exception as e:
        log(f"line age failed {e}")
    board = dict(even=EVEN_MONEY, day=et.date().isoformat(), updated=now.strftime("%Y-%m-%dT%H:%M:%SZ"), mode=mode,
                 leagues=[old[k] for k in order], log=LOG[-80:])
    try:
        recent_offers(board, load("games.json", None))
    except Exception as e:
        log(f"recent offers failed {e}")
    save("games.json", board)
    save("history.json", hist)
    save("closes.json", closes)
    save("plays.json", plays)
    save("teams.json", TEAMS)
    save("tune.json", TUNE)
    cut2 = (now - dt.timedelta(days=60)).isoformat()[:10]
    save("predlog.json", {k: v for k, v in PREDLOG.items() if (v.get("start") or "") >= cut2})
    save("geo.json", GEO)
    try:
        alerts_and_recap(board, plays, closes, now, et)
    except Exception as e:
        log(f"alerts failed {e}")
    log("saved")

if __name__ == "__main__":
    main()
