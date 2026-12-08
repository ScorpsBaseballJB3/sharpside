import json, urllib.request
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"
def get(u, h=None):
    hh = {"User-Agent": UA}; hh.update(h or {})
    return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=hh), timeout=20).read())
AN = {"Origin": "https://www.actionnetwork.com", "Referer": "https://www.actionnetwork.com/"}
out = []
try:
    d = get("https://api.actionnetwork.com/web/v2/scoreboard/ncaab?period=game&bookIds=15,68&date=20261205&division=D1", AN)
    g = d.get("games", []); out.append(f"AN ncaab past: {len(g)} games")
    for x in g[:2]:
        out.append(f"{x.get('status')} {x.get('start_time')} {[t.get('full_name') for t in x.get('teams',[])]}")
        out.append(json.dumps(x.get("markets"))[:900])
except Exception as e: out.append(f"AN past err {e}")
try:
    d = get("https://api.actionnetwork.com/web/v2/scoreboard/nfl?period=game&bookIds=15,68&date=20261129", AN)
    g = d.get("games", []); out.append(f"AN nfl date: {len(g)} {[(x.get('start_time'), [t.get('abbr') for t in x.get('teams',[])]) for x in g[:5]]}")
except Exception as e: out.append(f"AN nfl err {e}")
try:
    d = get("https://site.web.api.espn.com/apis/common/v3/sports/basketball/nba/statistics/byathlete?region=us&lang=en&contentorigin=espn&isqualified=false&page=1&limit=2&sort=offensive.avgPoints%3Adesc")
    out.append("cats " + json.dumps(d.get("categories"))[:1000])
    a = d["athletes"][0]
    out.append("ath " + json.dumps({k: a[k] for k in a if k != "athlete"})[:1200])
    out.append(f"{a['athlete'].get('displayName')} team={a['athlete'].get('teamId')} {a['athlete'].get('teamShortName')}")
except Exception as e: out.append(f"byath err {e}")
import os; os.makedirs("data/probe", exist_ok=True)
open("data/probe/out.txt", "w").write("\n".join(out))
print("\n".join(out))
