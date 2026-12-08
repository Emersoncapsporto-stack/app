# helper: finish any stake-1 truco room of test1/test2 that is still playing and print settlement
import sys
sys.path.insert(0, "/app/backend/tests")
import requests
from pymongo import MongoClient
from dotenv import dotenv_values
from test_iter37_brt_truco_stake1 import B, H, play_until_done, bal

env = dotenv_values("/app/backend/.env")
db = MongoClient(env["MONGO_URL"])[env["DB_NAME"]]
for r in db.rooms.find({"game": "truco", "stake": 1, "status": "playing", "seats.user_id": "user_test1"}, {"code": 1}):
    print("room", r["code"])
    b0 = {i: bal(i) for i in (1, 2)}
    v = play_until_done(r["code"], timeout=250)
    st = v["state"]
    print("status", v["status"], "scores", st.get("scores"), "winner", st.get("winner_team"), "gross", st.get("gross"),
          "net", st.get("net"), "rake", st.get("rake"))
    print("deltas during finish", {i: bal(i) - b0[i] for i in (1, 2)})
    tx = list(db.transactions.find({"room": r["code"]}, {"_id": 0, "user_id": 1, "amount": 1, "kind": 1}))
    print("tx", tx)
