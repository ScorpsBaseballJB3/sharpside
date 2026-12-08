import urllib.request, json, os
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"
H = {"User-Agent": UA, "Origin": "https://www.actionnetwork.com", "Referer": "https://www.actionnetwork.com/"}
out = []
for sfx in ("", "&state=RI", "&stateCode=RI", "&state_code=RI"):
    for sport in ("nba", "ncaab"):
        u = f"https://api.actionnetwork.com/web/v2/scoreboard/{sport}?period=game&bookIds=2426,3324,68&date=20261208{sfx}" + ("&division=D1" if sport == "ncaab" else "")
        try:
            js = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=20).read())
            cnt = {}
            for g in js.get("games", []):
                for bid in (g.get("markets") or {}):
                    cnt[bid] = cnt.get(bid, 0) + 1
            out.append(f"{sport} {sfx or '(none)'}: games {len(js.get('games',[]))} books {cnt}")
        except Exception as e:
            out.append(f"{sport} {sfx} ERR {str(e)[:100]}")
os.makedirs("data/probe", exist_ok=True)
open("data/probe/out.txt", "w").write("\n".join(out))
