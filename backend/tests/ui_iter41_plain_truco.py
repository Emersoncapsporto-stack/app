# Iter41 helper: plain 4p truco room (tokens 1-4), keeps all seats seen for N secs. Writes /tmp/iter41_plain.json
import sys, time, json, requests
B = open("/app/frontend/.env").read().split("EXPO_PUBLIC_BACKEND_URL=")[1].split()[0].rstrip("/") + "/api"
H = lambda t: {"Authorization": f"Bearer {t}"}
toks = ["test_token_1", "test_token_2", "test_token_3", "test_token_4"]
for t in toks:
    for r in requests.get(f"{B}/rooms/mine", headers=H(t), timeout=10).json() or []:
        requests.post(f"{B}/rooms/{r['code']}/leave", headers=H(t), timeout=10)
code = requests.post(f"{B}/rooms", headers=H(toks[0]), json={"game": "truco", "variant": "paulista", "stake": 1, "players": 4}, timeout=15).json()["code"]
for t in toks[1:]:
    requests.post(f"{B}/rooms/{code}/join", headers=H(t), json={}, timeout=15)
requests.post(f"{B}/rooms/{code}/start", headers=H(toks[0]), timeout=15)
json.dump({"code": code}, open("/tmp/iter41_plain.json", "w"))
print("CODE", code, flush=True)
end = time.time() + (int(sys.argv[1]) if len(sys.argv) > 1 else 200)
while time.time() < end:
    for t in toks:
        try:
            requests.get(f"{B}/rooms/{code}", headers=H(t), timeout=5)
        except Exception:
            pass
    time.sleep(2)
