import json, urllib.request, os
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"
def get(u): return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA}), timeout=25).read())
out = []
for sport, sort in (("basketball/nba", "offensive.avgPoints%3Adesc"), ("football/nfl", "passing.passingYards%3Adesc"), ("football/nfl", "receiving.receivingYards%3Adesc")):
    try:
        d = get(f"https://site.web.api.espn.com/apis/common/v3/sports/{sport}/statistics/byathlete?region=us&lang=en&contentorigin=espn&isqualified=false&page=1&limit=3&sort={sort}")
        for c in d.get("categories", []):
            out.append(f"{sport} {c.get('name')}: {c.get('names')}")
        a = d["athletes"][0]["athlete"]
        out.append(f"athlete keys: {sorted(a)} pos={a.get('position')}")
    except Exception as e:
        out.append(f"{sport} err {e}")
os.makedirs("data/probe", exist_ok=True)
open("data/probe/out.txt", "w").write("\n".join(out))
