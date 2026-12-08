# Iter30 helper: check slot config (free spin availability, balance) for test tokens
import os, sys, requests
BASE = os.environ.get("EXPO_BACKEND_URL") or open("/app/frontend/.env").read().split("EXPO_PUBLIC_BACKEND_URL=")[1].split()[0].strip('"')
for i in range(1, 13):
    t = f"test_token_{i}"
    for g in ("tiger", "dragon"):
        r = requests.get(f"{BASE}/api/slot/config?game_id={g}", headers={"Authorization": f"Bearer {t}"}, timeout=20)
        if r.status_code != 200:
            print(t, g, r.status_code, r.text[:100]); continue
        d = r.json()
        print(t, g, "bal", d.get("balance"), "free", d.get("free_spin"), "daily_left", d.get("daily_left"), "enabled", d.get("enabled"), "bets", d.get("bets")[:4])
        break
