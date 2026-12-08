"""UI helper: create a TEST 2p truco room, start it, then (after a delay) force game_over for user_test1's team
so the sweeper settles it with the 1% fee. Prints the room code immediately."""
import sys
import time

import requests
from dotenv import dotenv_values
from pymongo import MongoClient

env = dotenv_values("/app/backend/.env")
B = "http://localhost:8001/api"
H = {i: {"Authorization": f"Bearer test_token_{i}"} for i in (1, 2)}
delay = int(sys.argv[1]) if len(sys.argv) > 1 else 25

code = requests.post(B + "/rooms", headers=H[1], json={"game": "truco", "variant": "paulista", "stake": 100, "players": 2}).json()["code"]
requests.post(B + f"/rooms/{code}/join", headers=H[2], json={})
requests.post(B + f"/rooms/{code}/start", headers=H[1])
print(code, flush=True)
time.sleep(delay)
db = MongoClient(env["MONGO_URL"])[env["DB_NAME"]]
room = db.rooms.find_one({"code": code})
team = next(i for i, s in enumerate(room["seats"]) if s and s["user_id"] == "user_test1") % 2
db.rooms.update_one({"code": code, "status": "playing"},
                    {"$set": {"state.phase": "game_over", "state.winner_team": team, f"state.scores.{team}": 12}})
print("forced game_over team", team, flush=True)
