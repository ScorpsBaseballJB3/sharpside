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
    "cfb": dict(name="College Football", path="football/college-football", pin=880, sigma=16.0,
                tsigma=13.0, hfa=2.5, cap=28, half=70, start="2026-08-22", groups="80",
                thresh=6.0, days=8, injuries=False),
    "nba": dict(name="NBA", path="basketball/nba", pin=487, sigma=12.0, tsigma=17.0, hfa=2.0,
                cap=25, half=35, start="2026-10-18", groups=None, thresh=5.0, days=2, injuries=True),
    "cbb": dict(name="College Basketball", path="basketball/mens-college-basketball", pin=493,
                sigma=11.0, tsigma=15.0, hfa=3.0, cap=30, half=35, start="2026-11-01", groups="50",
                thresh=5.0, days=2, injuries=False),
}

ESPN = "https://site.api.espn.com/apis/site/v2/sports"
PIN = "https://guest.api.arcadia.pinnacle.com/0.1"
PIN_KEY = "CmX2KcMrXuFmNg6YFbmTxE0y9CIrOi0R"  # the key Pinnacle's own public website sends
EVEN_MONEY = True  # Coach gets +100 on every exact -110 bet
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
                logo=t.get("logo"), color=t.get("color"), record=rec,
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

# ---------------------------------------------------------------- Pinnacle
def norm(s):
    s = (s or "").lower().replace("&", "and").replace("st.", "state").replace("'", "")
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    return " ".join(s.split())

def pinnacle(L):
    h = {"X-API-Key": PIN_KEY, "Referer": "https://www.pinnacle.com/", "Origin": "https://www.pinnacle.com"}
    mu = get_json(f"{PIN}/leagues/{L['pin']}/matchups", h)
    mk = get_json(f"{PIN}/leagues/{L['pin']}/markets/straight", h)
    games = {}
    for m in mu:
        if m.get("type") != "matchup" or m.get("parent") or m.get("parentId"):
            continue
        parts = {p.get("alignment"): p.get("name") for p in m.get("participants", [])}
        if "home" not in parts or "away" not in parts:
            continue
        games[m["id"]] = dict(home=parts["home"], away=parts["away"], start=m.get("startTime"))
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
    return [g for g in games.values() if "sp" in g or "ml_h" in g or "tot" in g]

def aliases(t):
    out = {norm(t.get(k)) for k in ("name", "short", "loc") if t.get(k)}
    if t.get("loc") and t.get("nick"):
        out.add(norm(f"{t['loc']} {t['nick']}"))
    extra = set()
    for a in out:
        extra.add(a.replace(" state", " st"))
        extra.add(a.replace("saint ", "st "))
    return {a for a in out | extra if a}

def name_match(pname, al):
    p = norm(pname)
    if p in al:
        return True
    for a in al:
        if len(a) >= 5 and (p.startswith(a + " ") or a.startswith(p + " ")) and len(p) >= 5:
            return True
    return False

def attach_pin(games, pgames):
    hit = 0
    for g in games:
        try:
            gt = dt.datetime.fromisoformat(g["start"].replace("Z", "+00:00"))
        except Exception:
            continue
        ha, aa = aliases(g["home"]), aliases(g["away"])
        for p in pgames:
            try:
                pt = dt.datetime.fromisoformat(p["start"].replace("Z", "+00:00"))
            except Exception:
                continue
            if abs((pt - gt).total_seconds()) > 4 * 3600:
                continue
            if name_match(p["home"], ha) and name_match(p["away"], aa):
                g["pin"] = {k: p.get(k) for k in ("sp", "sp_h", "sp_a", "tot", "o", "u", "ml_h", "ml_a")}
                hit += 1
                break
            if name_match(p["home"], aa) and name_match(p["away"], ha):  # flipped (neutral site)
                g["pin"] = dict(sp=-p["sp"] if p.get("sp") is not None else None, sp_h=p.get("sp_a"),
                                sp_a=p.get("sp_h"), tot=p.get("tot"), o=p.get("o"), u=p.get("u"),
                                ml_h=p.get("ml_a"), ml_a=p.get("ml_h"))
                hit += 1
                break
    return hit

# ---------------------------------------------------------------- results + ratings
def update_results(key, L, today):
    res = load(f"results/{key}.json", {"through": None, "games": []})
    start = dt.date.fromisoformat(L["start"])
    if res["through"]:
        start = max(start, dt.date.fromisoformat(res["through"]) - dt.timedelta(days=1))
    end = today - dt.timedelta(days=1)
    if start > end:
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
    save(f"results/{key}.json", res)
    log(f"  results +{n} (total {len(res['games'])})")
    return res

def fit_ratings(key, L, res, today):
    games = res["games"]
    teams = set()
    for g in games:
        teams.add(g["h"]); teams.add(g["a"])
    if not games:
        return None
    hfa, cap, half = L["hfa"], L["cap"], L["half"]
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
    R = {t: (0.7 * M[t] + 0.3 * R[t]) if priced[t] >= 3 else R[t] for t in teams}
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
        out["teams"][t] = dict(pg=priced[t], r=round(R[t], 2), o=round(O[t], 2), d=round(D[t], 2), rk=rank[t], gp=len(lst),
                               last=lst[-1][0] if lst else None,
                               form="".join("W" if x[1] > 0 else "L" for x in last5),
                               l5=round(sum(x[1] for x in last5) / len(last5), 1) if last5 else None,
                               ats=f"{aw}-{al}" if ats else None, ou=f"{ov}-{un}" if ous else None,
                               road=road,
                               g7=sum(1 for x in lst if (today - dt.date.fromisoformat(x[0])).days <= 7))
    out["count"] = len(teams)
    save(f"ratings/{key}.json", out)
    return out

# ---------------------------------------------------------------- edges
def mu_from_spread(home_sp, p_home_cover, sigma):
    # home covers when margin > -home_sp
    return -home_sp + sigma * ninv(p_home_cover)

def mu_from_total(t, p_over, sigma):
    return t + sigma * ninv(p_over)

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

def evaluate(key, L, g, rt, inj):
    """Builds g['edge'] with model numbers, fair prices and Play/Pass verdict."""
    hm, aw = g["home"], g["away"]
    o, p = g.get("odds") or {}, g.get("pin")
    sig, tsig = L["sigma"], L["tsigma"]
    e = dict(src="pin" if p else ("espn" if o else None))
    # model
    th = (rt or {}).get("teams", {}).get(hm["id"]); ta = (rt or {}).get("teams", {}).get(aw["id"])
    mu_m = tot_m = None
    if th and ta and th["gp"] >= 3 and ta["gp"] >= 3:
        hfa = 0 if g["neutral"] else L["hfa"]
        mu_m = th["r"] - ta["r"] + hfa
        avg = rt["avg"]
        hh = 0 if g["neutral"] else L["hfa"] / 2
        tot_m = (avg + th["o"] + ta["d"] + hh) + (avg + ta["o"] + th["d"] - hh)
    model_ok = bool(th and ta and th.get("pg", 0) >= 5 and ta.get("pg", 0) >= 5)
    e["model_ok"] = model_ok
    e["model_sp"] = round(-mu_m, 1) if mu_m is not None else None
    e["model_tot"] = round(tot_m, 1) if tot_m is not None else None
    # pinnacle fair
    mu_p = tot_p = None
    pml = None
    if p:
        if p.get("sp") is not None and p.get("sp_h") and p.get("sp_a"):
            mu_p = mu_from_spread(p["sp"], devig(p["sp_h"], p["sp_a"]), sig)
            e["fair_sp"] = round(-mu_p, 1)
        if p.get("tot") is not None and p.get("o") and p.get("u"):
            tot_p = mu_from_total(p["tot"], devig(p["o"], p["u"]), tsig)
            e["fair_tot"] = round(tot_p, 1)
        if p.get("ml_h") and p.get("ml_a"):
            pml = devig(p["ml_h"], p["ml_a"])
            e["fair_ml_h"] = round(pml, 3)
    # candidate bets at the ESPN-listed book (what you can actually bet)
    cands = []
    bk = o.get("book") or "Book"
    if o.get("sp") is not None:
        L_h = o["sp"]
        for side, team, line, price, sgn in (("home", hm, L_h, o.get("sp_h_price") or -110, 1),
                                             ("away", aw, -L_h, o.get("sp_a_price") or -110, -1)):
            pp = None if mu_p is None else (1 - ncdf((-L_h - mu_p) / sig)) if sgn == 1 else ncdf((-L_h - mu_p) / sig)
            pm = None if mu_m is None else (1 - ncdf((-L_h - mu_m) / sig)) if sgn == 1 else ncdf((-L_h - mu_m) / sig)
            pts = None if mu_m is None else sgn * (mu_m + L_h)
            cands.append(dict(mk="spread", side=side, label=f"{team['short'] or team['name']} {fmt_sp(line)}",
                              price=price, p_pin=pp, p_mod=pm, pts=pts, team=team))
    if o.get("tot") is not None:
        T = o["tot"]
        for side, price, sgn in (("over", o.get("o_price") or -110, 1), ("under", o.get("u_price") or -110, -1)):
            pp = None if tot_p is None else (1 - ncdf((T - tot_p) / tsig)) if sgn == 1 else ncdf((T - tot_p) / tsig)
            pm = None if tot_m is None else (1 - ncdf((T - tot_m) / tsig)) if sgn == 1 else ncdf((T - tot_m) / tsig)
            pts = None if tot_m is None else sgn * (tot_m - T)
            cands.append(dict(mk="total", side=side, label=f"{'Over' if sgn == 1 else 'Under'} {T:g}",
                              price=price, p_pin=pp, p_mod=pm, pts=pts, team=None))
    if o.get("ml_h") and o.get("ml_a"):
        pmh = None if mu_m is None else 1 - ncdf(-mu_m / sig)
        for side, team, price, pp, pm in (("home", hm, o["ml_h"], pml, pmh),
                                          ("away", aw, o["ml_a"], None if pml is None else 1 - pml,
                                           None if pmh is None else 1 - pmh)):
            cands.append(dict(mk="ml", side=side, label=f"{team['short'] or team['name']} ML",
                              price=price, p_pin=pp, p_mod=pm, pts=None, team=team))
    for c in cands:
        c["listed"] = c["price"]
        if EVEN_MONEY and c["price"] is not None and round(c["price"]) == -110:
            c["price"] = 100.0
        d = dec(c["price"])
        c["ev_pin"] = None if c["p_pin"] is None else c["p_pin"] * d - 1
        c["ev_mod"] = None if c["p_mod"] is None else c["p_mod"] * d - 1

    flag = rule_flag(key, hm, aw)
    verdict, stake, pick, why, tier = "PASS", 0, None, [], None

    def injured_out(team):
        lst = inj.get(team["id"]) or inj.get(team["name"]) or []
        outs = [i for i in lst if (i["s"] or "").lower() in ("out", "doubtful")]
        qb = [i for i in outs if i.get("pos") == "QB"]
        return outs, qb

    if not cands:
        why.append("No line posted yet.")
    elif p:
        best = max((c for c in cands if c["ev_pin"] is not None), key=lambda c: c["ev_pin"], default=None)
        if best and best["ev_pin"] >= 0.02 and (not model_ok or best["p_mod"] is None or best["p_mod"] >= 0.47):
            pick, verdict = best, "PLAY"
            strong = best["ev_pin"] >= 0.04 and (not model_ok or (best["p_mod"] is not None and best["p_mod"] >= 0.52))
            stake, tier = (15, "STRONG") if strong else (10, "PLAY")
            got = f"{fmt_am(best['listed'])} (you get +100)" if best["listed"] != best["price"] else fmt_am(best["price"])
            why.append(f"{bk} has {best['label']} {got}. Pinnacle's no-vig price says it hits "
                       f"{best['p_pin']*100:.1f}% → {best['ev_pin']*100:+.1f}% expected value.")
            if best["p_mod"] is not None and model_ok:
                why.append(f"My ratings give it {best['p_mod']*100:.0f}% ({'agrees' if best['p_mod'] >= 0.5 else 'neutral'}).")
            elif not model_ok:
                why.append("My ratings are still learning these teams' market prices, so this rides on Pinnacle alone.")
        else:
            why.append("Book price is not better than Pinnacle's fair price on any side — no real edge.")
            if best:
                why.append(f"Closest: {best['label']} {fmt_am(best['price'])} at {best['ev_pin']*100:+.1f}% EV.")
                why.append("Needs the fair price to have this side at 51%+ to beat even money.")
                pick = best
    else:
        best = max((c for c in cands if c["mk"] != "ml" and c["pts"] is not None and c["ev_mod"] is not None),
                   key=lambda c: c["pts"], default=None)
        if not model_ok:
            why.append("No Pinnacle line yet, and my ratings haven't seen enough closing lines for these teams to trust alone — pass.")
            best = None
        if best and best["pts"] >= L["thresh"] and best["ev_mod"] >= 0.04:
            pick, verdict, stake, tier = best, "LEAN", 10, "LEAN"
            why.append(f"Model-only lean: my ratings are {best['pts']:.1f} pts off the {bk} line on {best['label']}. "
                       "No Pinnacle line to confirm — weaker signal.")
            if best["team"]:
                outs, qb = injured_out(best["team"])
                if qb or (key == "nba" and len(outs) >= 2):
                    verdict, stake, tier = "PASS", 0, None
                    why.append("Passed: that team has key players out, and my ratings don't know that — the line probably does.")
        elif model_ok:
            why.append("No Pinnacle line yet, and my ratings aren't far enough off the book to bet.")
            if best:
                pick = best
    if flag:
        verdict, stake, tier = "NO BET", 0, None
        why.insert(0, flag)
    e.update(verdict=verdict, stake=stake, tier=tier, why=why, flag=flag)
    if pick:
        e["pick"] = dict(mk=pick["mk"], side=pick["side"], label=pick["label"], price=pick["price"], listed=pick["listed"],
                         p_pin=None if pick["p_pin"] is None else round(pick["p_pin"], 3),
                         p_mod=None if pick["p_mod"] is None else round(pick["p_mod"], 3),
                         ev=round((pick["ev_pin"] if pick["ev_pin"] is not None else pick["ev_mod"] or 0) * 100, 1),
                         pts=None if pick["pts"] is None else round(pick["pts"], 1))
    e["cands"] = [dict(label=c["label"], mk=c["mk"], price=c["price"], listed=c["listed"],
                       evp=None if c["ev_pin"] is None else round(c["ev_pin"] * 100, 1),
                       evm=None if c["ev_mod"] is None else round(c["ev_mod"] * 100, 1)) for c in cands]
    g["edge"] = e
    g["teamstats"] = {"home": th, "away": ta}
    g["inj"] = {"home": inj.get(hm["id"]) or inj.get(hm["name"]) or [],
                "away": inj.get(aw["id"]) or inj.get(aw["name"]) or []}

# ---------------------------------------------------------------- per league
def refresh_league(key, L, now, full, hist, closes):
    log(f"== {L['name']}")
    today = now.astimezone(ET).date()
    if full:
        res = update_results(key, L, today)
        rt = fit_ratings(key, L, res, today)
    else:
        rt = load(f"ratings/{key}.json", None)
    games = []
    for i in range(L["days"]):
        games += espn_day(L, today + dt.timedelta(days=i))
    seen = set(); uniq = []
    for g in games:
        if g["id"] not in seen:
            seen.add(g["id"]); uniq.append(g)
    games = uniq
    log(f"  games {len(games)}")
    pin_ok = False
    try:
        pg = pinnacle(L)
        hit = attach_pin(games, pg)
        pin_ok = True
        log(f"  pinnacle OK: {len(pg)} games, matched {hit}")
    except Exception as e:
        log(f"  pinnacle blocked/failed -> ESPN fallback ({str(e)[:120]})")
    inj = espn_injuries(L)
    ts = now.strftime("%Y-%m-%dT%H:%MZ")
    for g in games:
        # line history
        if g["state"] == "pre":
            o, p = g.get("odds") or {}, g.get("pin") or {}
            snap = dict(t=ts, bsp=o.get("sp"), btot=o.get("tot"), psp=p.get("sp"), ptot=p.get("tot"),
                        bmh=o.get("ml_h"), pmh=p.get("ml_h"))
            h = hist.setdefault(g["id"], [])
            if not h and (o.get("sp_open") is not None or o.get("tot_open") is not None):
                h.append(dict(t="open", bsp=o.get("sp_open"), btot=o.get("tot_open")))
            if not h or any(h[-1].get(k) != snap[k] for k in ("bsp", "btot", "psp", "ptot", "bmh", "pmh")):
                h.append(snap)
            hist[g["id"]] = h[:1] + h[-39:] if len(h) > 40 else h
        g["hist"] = hist.get(g["id"], [])
        evaluate(key, L, g, rt, inj)
        # closing line + finals for bet grading / CLV
        if g["state"] in ("in", "post"):
            c = closes.setdefault(g["id"], dict(lg=key, start=g["start"], home=g["home"]["short"], away=g["away"]["short"]))
            if "bsp" not in c and g["hist"]:
                last = g["hist"][-1]
                c.update(bsp=last.get("bsp"), btot=last.get("btot"), psp=last.get("psp"), ptot=last.get("ptot"))
            if g["completed"]:
                c.update(hs=g["hs"], as_=g["as_"], final=True)
    return dict(key=key, name=L["name"], pin=pin_ok, updated=ts, games=games,
                rated=(rt or {}).get("count", 0), results=(rt or {}).get("n", 0))

def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "auto"
    only = sys.argv[2].split(",") if len(sys.argv) > 2 else None
    now = dt.datetime.now(UTC)
    et = now.astimezone(ET)
    board = load("games.json", None)
    if mode == "auto":
        mode = "full" if (board is None or (et.hour == 7) or
                          board.get("day") != et.date().isoformat()) else "pregame"
    keys = list(LEAGUES)
    if only:
        keys = [k for k in keys if k in only]
    if mode == "pregame":
        due = set()
        for lg in (board or {}).get("leagues", []):
            for g in lg["games"]:
                if g.get("state") != "pre":
                    continue
                try:
                    st = dt.datetime.fromisoformat(g["start"].replace("Z", "+00:00"))
                except Exception:
                    continue
                mins = (st - now).total_seconds() / 60
                if 55 <= mins <= 125:
                    due.add(lg["key"])
        keys = [k for k in keys if k in due]
        if not keys:
            log("pregame: nothing starting in the next 1-2 hours")
            return
    log(f"mode={mode} leagues={keys} at {et:%Y-%m-%d %H:%M} ET")
    hist = load("history.json", {})
    closes = load("closes.json", {})
    CLOSES.update(closes)
    old = {lg["key"]: lg for lg in (board or {}).get("leagues", [])}
    for k in keys:
        try:
            old[k] = refresh_league(k, LEAGUES[k], now, mode == "full", hist, closes)
        except Exception as e:
            log(f"  {k} failed: {e}")
    # prune
    live_ids = {g["id"] for lg in old.values() for g in lg["games"]}
    hist = {k: v for k, v in hist.items() if k in live_ids}
    cutoff = (now - dt.timedelta(days=200)).isoformat()
    closes = {k: v for k, v in closes.items() if (v.get("start") or "") >= cutoff[:10]}
    order = [k for k in LEAGUES if k in old]
    board = dict(even=EVEN_MONEY, day=et.date().isoformat(), updated=now.strftime("%Y-%m-%dT%H:%M:%SZ"), mode=mode,
                 leagues=[old[k] for k in order], log=LOG[-60:])
    save("games.json", board)
    save("history.json", hist)
    save("closes.json", closes)
    log("saved")

if __name__ == "__main__":
    main()
