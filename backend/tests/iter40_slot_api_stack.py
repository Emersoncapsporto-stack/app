# Iter40: live /api/slot/spin — confirm 'stack' feature appears and the column is all wild (bet 1, test_token_1)
import requests
BASE = open("/app/frontend/.env").read().split("EXPO_PUBLIC_BACKEND_URL=")[1].split()[0].strip('"')
H = {"Authorization": "Bearer test_token_1"}
WILD = {"tiger": "tiger", "dragon": "dragon", "carnaval": "arara"}
for gid in WILD:
    n = st = bad = 0; feats = {}
    for _ in range(80):
        r = requests.post(f"{BASE}/api/slot/spin", json={"bet": 1, "game": gid}, headers=H, timeout=20)
        if r.status_code != 200: print(gid, r.status_code, r.text[:120]); break
        d = r.json(); n += 1; f = d.get("feature")
        if f:
            feats[f["type"]] = feats.get(f["type"], 0) + 1
            if f["type"] == "stack":
                st += 1
                if not all(d["grid"][rr*3+f["col"]] == WILD[gid] for rr in range(3)): bad += 1
    print(gid, "spins", n, "features", feats, "bad stack cols", bad, "balance", d.get("balance"))
