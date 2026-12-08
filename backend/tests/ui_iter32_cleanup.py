# Iter32 cleanup: leave rooms created by ui_iter32_* helpers (pass room codes as args)
import sys, requests
B = open("/app/frontend/.env").read().split("EXPO_PUBLIC_BACKEND_URL=")[1].split()[0].rstrip("/") + "/api"
toks = [f"test_token_{i}" for i in range(1, 12)]
for code in sys.argv[1:]:
    for t in toks:
        r = requests.post(f"{B}/rooms/{code}/leave", headers={"Authorization": f"Bearer {t}"}, timeout=10)
        if r.status_code != 200:
            print(code, t, r.status_code, r.text[:80])
    print("left", code)
