"""Append-only bet ledger. Usage: python scripts/ledger.py '<json list of bets>'
Only ever ADDS entries. An id that is already in the ledger is ignored, never changed."""
import json, sys, os, datetime
P = "data/ledger.json"
KEEP = ("id", "t", "ref", "placed", "gid", "lg", "game", "start", "day", "label", "mk", "side", "line",
        "listed", "price", "book", "stake", "player", "stat", "res", "why", "src", "legs")

def main():
    new = json.loads(sys.argv[1] if len(sys.argv) > 1 else "[]")
    led = json.load(open(P)) if os.path.exists(P) else {"v": 1, "entries": []}
    have = {str(e["id"]) for e in led["entries"]}
    now = datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
    added = 0
    for b in new if isinstance(new, list) else []:
        e = {k: b[k] for k in KEEP if k in b and b[k] is not None}
        if "id" not in e or str(e["id"]) in have:
            continue
        e["id"] = str(e["id"]); e.setdefault("t", "bet"); e["saved"] = now
        if "legs" in e:   # parlay legs: keep only plain fields
            LK = ("gid", "lg", "game", "start", "mk", "side", "line", "listed", "book", "label")
            e["legs"] = [{k: l[k] for k in LK if isinstance(l, dict) and l.get(k) is not None} for l in (e["legs"] if isinstance(e["legs"], list) else [])][:12]
        try:
            e["stake"] = float(e.get("stake", 0))
        except Exception:
            continue
        st = e.get("start")
        if st and e.get("src") != "recovered":   # no bets once the game has started (GitHub's clock, not the phone's)
            try:
                t = datetime.datetime.fromisoformat(st.replace("Z", "+00:00")).replace(tzinfo=None)
                if datetime.datetime.utcnow() >= t:
                    print(f"refused (game started): {e.get('label')}"); continue
            except Exception:
                pass
        led["entries"].append(e); have.add(e["id"]); added += 1
    json.dump(led, open(P, "w"), indent=1)
    print(f"added {added}")
    open(os.environ.get("GITHUB_OUTPUT", os.devnull), "a").write(f"added={added}\n")

main()
