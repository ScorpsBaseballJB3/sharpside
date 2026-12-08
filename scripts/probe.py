import urllib.request, re, os, json
UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1"
out = []
for u in ("https://www.sportsbookri.com/", "https://sportsbookri.com/", "https://ri.ballybet.com/sports", "https://www.ballybet.com/"):
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA}), timeout=20)
        body = r.read(400000).decode("utf-8", "ignore")
        urls = sorted(set(re.findall(r"https?://[a-zA-Z0-9.\-]+(?:/[a-zA-Z0-9_\-./]*)?", body)))
        api = [x for x in urls if any(k in x.lower() for k in ("api", "odds", "sportsbook", "kambi", "igt", "offering", "feed", "graphql"))]
        out.append(f"{u} -> {r.status} {r.geturl()} len={len(body)}")
        out += ["   " + x for x in api[:25]]
    except Exception as e:
        out.append(f"{u} ERR {str(e)[:150]}")
# Action Network book list: does it know Sportsbook RI?
try:
    js = json.loads(urllib.request.urlopen(urllib.request.Request("https://api.actionnetwork.com/web/v1/books", headers={"User-Agent": UA, "Origin": "https://www.actionnetwork.com"}), timeout=20).read())
    bl = js.get("books", js) if isinstance(js, dict) else js
    hits = [f"{b.get('id')} {b.get('display_name')} {b.get('meta',{}).get('states') if isinstance(b.get('meta'),dict) else ''}" for b in bl if any(k in json.dumps(b).lower() for k in ('rhode', 'sportsbook ri', 'ri"', 'bally'))]
    out.append("AN books matching RI/Bally: " + "; ".join(hits[:10]))
except Exception as e:
    out.append(f"AN books ERR {str(e)[:150]}")
os.makedirs("data/probe", exist_ok=True)
open("data/probe/out.txt", "w").write("\n".join(out))
