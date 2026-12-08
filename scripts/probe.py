import json, urllib.request, os
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"
H = {"User-Agent": UA, "X-API-Key": "CmX2KcMrXuFmNg6YFbmTxE0y9CIrOi0R", "Referer": "https://www.pinnacle.com/", "Origin": "https://www.pinnacle.com"}
def get(u): return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=25).read())
out = []
for lg, lid in (("nfl", 889), ("nba", 487)):
    try:
        mu = get(f"https://guest.api.arcadia.pinnacle.com/0.1/leagues/{lid}/matchups")
        sp = [m for m in mu if m.get("type") == "special"]
        cats = {}
        for m in sp: cats[(m.get("special") or {}).get("category")] = cats.get((m.get("special") or {}).get("category"), 0) + 1
        out.append(f"{lg}: matchups {len(mu)} specials {len(sp)} cats {cats}")
        pp = [m for m in sp if (m.get("special") or {}).get("category") == "Player Props"][:2]
        for m in pp: out.append(json.dumps(m)[:900])
        if pp:
            mk = get(f"https://guest.api.arcadia.pinnacle.com/0.1/leagues/{lid}/markets/straight")
            ids = {m["id"] for m in pp}
            for k in mk:
                if k.get("matchupId") in ids: out.append("MK " + json.dumps(k)[:500])
    except Exception as e:
        out.append(f"{lg} err {e}")
os.makedirs("data/probe", exist_ok=True)
open("data/probe/out.txt", "w").write("\n".join(out))
