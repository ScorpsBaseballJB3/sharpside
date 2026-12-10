# temporary: checks which free prop-line sources answer from GitHub's servers (no keys). Coach runs it from the Actions tab.
import json, urllib.request, datetime
AN={"User-Agent":"Mozilla/5.0","Accept":"application/json","Origin":"https://www.actionnetwork.com","Referer":"https://www.actionnetwork.com/"}
UA={"User-Agent":"Mozilla/5.0","Accept":"application/json"}
def get(u,h):
    try:
        r=urllib.request.urlopen(urllib.request.Request(u,headers=h),timeout=20); return r.status,r.read()
    except Exception as e: return str(e)[:100],b""
d=datetime.date.today()
gid=None
for sp in ("nfl","nba"):
    st,b=get(f"https://api.actionnetwork.com/web/v1/scoreboard/{sp}?period=game&bookIds=68,69&date={d:%Y%m%d}",AN)
    try: gid=json.loads(b)["games"][0]["id"]; break
    except Exception: pass
print("GAME", gid)
tests=[("AN v1 game props",f"https://api.actionnetwork.com/web/v1/games/{gid}/props"),
       ("AN v2 game props",f"https://api.actionnetwork.com/web/v2/games/{gid}/props"),
       ("AN markets props",f"https://api.actionnetwork.com/web/v2/markets/event/{gid}/props?bookIds=68,69"),
       ("AN markets event",f"https://api.actionnetwork.com/web/v2/markets/event/{gid}?bookIds=68,69"),
       ("DraftKings",      "https://sportsbook-nash.draftkings.com/api/sportscontent/dkusnj/v1/leagues/88808"),
       ("FanDuel",         "https://sbapi.nj.sportsbook.fanduel.com/api/content-managed-page?page=CUSTOM&customPageId=nfl&_ak=FhMFpcPWXMeyZxOx&timezone=America%2FNew_York")]
for name,u in tests:
    st,b=get(u,AN if "actionnetwork" in u else UA)
    has = any(k in b[:200000].decode("utf8","replace").lower() for k in ("receiving","rushing","player_prop","player prop"))
    print(f"RESULT | {name} | status {st} | {len(b)} bytes | player props found: {'YES' if has else 'no'}")
