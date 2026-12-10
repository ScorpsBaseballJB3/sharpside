# temporary: maps FanDuel's (free) prop data and retries Action Network. Coach runs it from the Actions tab.
import json, urllib.request, datetime, collections
from zoneinfo import ZoneInfo
AN={"User-Agent":"Mozilla/5.0","Accept":"application/json","Origin":"https://www.actionnetwork.com","Referer":"https://www.actionnetwork.com/"}
UA={"User-Agent":"Mozilla/5.0","Accept":"application/json"}
AK="FhMFpcPWXMeyZxOx"
def get(u,h=UA):
    try:
        r=urllib.request.urlopen(urllib.request.Request(u,headers=h),timeout=25); return r.status,r.read()
    except Exception as e: return str(e)[:100],b""
def odds(r):
    try: return r["winRunnerOdds"]["americanDisplayOdds"]["americanOdds"]
    except Exception: return None
for sport in ("nfl","nba"):
    st,b=get(f"https://sbapi.nj.sportsbook.fanduel.com/api/content-managed-page?page=CUSTOM&customPageId={sport}&_ak={AK}&timezone=America%2FNew_York")
    print(f"\n### FD {sport} page status {st} bytes {len(b)}")
    try: j=json.loads(b)
    except Exception: continue
    att=j.get("attachments",{}); ev=att.get("events",{}); mk=att.get("markets",{})
    print("FDKEYS", list(att.keys())[:12], "events", len(ev), "markets", len(mk))
    c=collections.Counter(m.get("marketType") for m in mk.values()); print("FDTYPES", c.most_common(25))
    e0=next(iter(ev.values()),{}); print("FDEVENT", json.dumps({k:e0.get(k) for k in ("eventId","name","openDate","competitionId")}))
    for m in list(mk.values())[:2]:
        print("FDMARKET", json.dumps({k:m.get(k) for k in ("marketId","eventId","marketType","marketName")}), [(r.get("runnerName"),r.get("handicap"),odds(r)) for r in m.get("runners",[])][:3])
    eid=next((m.get("eventId") for m in mk.values() if m.get("marketType")=="MATCH_HANDICAP_(2-WAY)"),None)
    print("FDGAME", eid, (ev.get(str(eid)) or {}).get("name"))
    for tab in ([None,"passing-props","receiving-props","rushing-props","player-props"] if sport=="nfl" else [None,"player-points","player-rebounds","player-assists","player-props"]):
        u=f"https://sbapi.nj.sportsbook.fanduel.com/api/event-page?_ak={AK}&eventId={eid}" + (f"&tab={tab}" if tab else "")
        st2,b2=get(u)
        try: j2=json.loads(b2)
        except Exception: print("FDTAB",tab,st2); continue
        mk2=j2.get("attachments",{}).get("markets",{})
        lt=j2.get("layout",{}).get("tabs")
        tabs=[(t.get("title"),t.get("id") or t.get("tabId")) for t in (lt.values() if isinstance(lt,dict) else lt or [])] if lt else None
        c2=collections.Counter(m.get("marketType") for m in mk2.values())
        print(f"FDTAB {tab} status {st2} markets {len(mk2)} tabs {tabs[:20] if tabs else None}")
        print("FDTAB_TYPES", c2.most_common(30))
        for m in [m for m in mk2.values() if any(k in (m.get("marketType") or "") for k in ("PLAYER","RECEIV","RUSH","PASS","POINTS","REBOUND","ASSIST"))][:6]:
            print("FDPROP", json.dumps({k:m.get(k) for k in ("marketType","marketName")}), [(r.get("runnerName"),r.get("handicap"),odds(r)) for r in m.get("runners",[])][:4])
# Action Network retry with a real game
d=datetime.datetime.now(ZoneInfo("America/New_York")).date()
for sp in ("nba","ncaab","nfl"):
    st,b=get(f"https://api.actionnetwork.com/web/v2/scoreboard/{sp}?period=game&bookIds=68,69&date={d:%Y%m%d}",AN)
    try: gid=json.loads(b)["games"][0]["id"]
    except Exception: print("AN",sp,"no game",st); continue
    print("AN game",sp,gid)
    for name,u in [("v1 props",f"https://api.actionnetwork.com/web/v1/games/{gid}/props"),("v2 props",f"https://api.actionnetwork.com/web/v2/games/{gid}/props"),
                   ("markets",f"https://api.actionnetwork.com/web/v2/markets/event/{gid}?bookIds=68,69"),("v1 game",f"https://api.actionnetwork.com/web/v1/games/{gid}?bookIds=68,69")]:
        st2,b2=get(u,AN); print("ANRESULT",name,st2,len(b2),b2[:200].decode("utf8","replace"))
    break
