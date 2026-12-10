# temporary: checks which free prop-line sources answer from GitHub's servers (no keys)
import json, urllib.request, datetime
AN={"User-Agent":"Mozilla/5.0","Accept":"application/json","Origin":"https://www.actionnetwork.com","Referer":"https://www.actionnetwork.com/"}
UA={"User-Agent":"Mozilla/5.0","Accept":"application/json"}
def get(u,h):
    try:
        r=urllib.request.urlopen(urllib.request.Request(u,headers=h),timeout=20); return r.status,r.read()
    except Exception as e: return str(e)[:120],b""
d=datetime.date.today()
st,b=get(f"https://api.actionnetwork.com/web/v1/scoreboard/nba?period=game&bookIds=68,69&date={d:%Y%m%d}",AN)
gid=None
try: gid=json.loads(b)["games"][0]["id"]
except Exception: pass
print("scoreboard",st,"gid",gid)
for u in [f"https://api.actionnetwork.com/web/v1/games/{gid}/props",
          f"https://api.actionnetwork.com/web/v2/games/{gid}/props",
          f"https://api.actionnetwork.com/web/v2/markets/event/{gid}/props?bookIds=68,69",
          f"https://api.actionnetwork.com/web/v2/markets/event/{gid}?bookIds=68,69",
          f"https://api.actionnetwork.com/web/v1/leagues/4/props/core_bet_type_27_points?bookIds=68,69&date={d:%Y%m%d}",
          "https://sportsbook-nash.draftkings.com/api/sportscontent/dkusnj/v1/leagues/42648",
          "https://sbapi.nj.sportsbook.fanduel.com/api/content-managed-page?page=CUSTOM&customPageId=nba&_ak=FhMFpcPWXMeyZxOx&timezone=America%2FNew_York"]:
    st,b=get(u,AN if "actionnetwork" in u else UA)
    keys=""
    try: j=json.loads(b); keys=list(j)[:12] if isinstance(j,dict) else type(j).__name__
    except Exception: pass
    print("\n==",u,"\n  ",st,len(b),keys,"\n  ",b[:400].decode("utf8","replace"))
