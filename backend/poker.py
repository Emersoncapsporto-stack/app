"""Server-authoritative poker engine: Texas Hold'em (no-limit) and Omaha (pot-limit)."""
import secrets
import time
from collections import Counter
from itertools import combinations

RANKS = '23456789TJQKA'
SUITS = 'cdhs'
TURN_SECONDS = 30
HAND_NAMES = ["Carta alta", "Par", "Dois pares", "Trinca", "Sequência", "Flush", "Full house", "Quadra",
              "Straight flush"]
_rng = secrets.SystemRandom()


def new_deck():
    deck = [r + s for r in RANKS for s in SUITS]
    _rng.shuffle(deck)
    return deck


def eval5(cards):
    vals = sorted((RANKS.index(c[0]) for c in cards), reverse=True)
    flush = len({c[1] for c in cards}) == 1
    uniq = sorted(set(vals), reverse=True)
    straight_hi = None
    if len(uniq) == 5:
        if uniq[0] - uniq[4] == 4:
            straight_hi = uniq[0]
        elif uniq == [12, 3, 2, 1, 0]:
            straight_hi = 3
    cnt = Counter(vals)
    groups = sorted(cnt.items(), key=lambda kv: (kv[1], kv[0]), reverse=True)
    shape = [g[1] for g in groups]
    ordered = [g[0] for g in groups]
    if straight_hi is not None and flush:
        return (8, straight_hi)
    if shape[0] == 4:
        return (7, *ordered)
    if shape[:2] == [3, 2]:
        return (6, *ordered)
    if flush:
        return (5, *vals)
    if straight_hi is not None:
        return (4, straight_hi)
    if shape[0] == 3:
        return (3, *ordered)
    if shape[:2] == [2, 2]:
        return (2, *ordered)
    if shape[0] == 2:
        return (1, *ordered)
    return (0, *vals)


def best_hand(hole, board, omaha):
    if omaha:
        combos = (list(h) + list(b) for h in combinations(hole, 2) for b in combinations(board, 3))
    else:
        combos = combinations(hole + board, 5)
    return max(eval5(c) for c in combos)


_EQ_CACHE = {}


def equity(hole, board, opponents, omaha, iters=None):
    """Monte-Carlo win % (ties split) vs `opponents` random hands."""
    if opponents <= 0:
        return 100
    iters = iters or (160 if omaha else 300)
    known = set(hole) | set(board)
    rest = [c for c in (r + s for r in RANKS for s in SUITS) if c not in known]
    need_board = 5 - len(board)
    k = 4 if omaha else 2
    score = 0.0
    for _ in range(iters):
        draw = _rng.sample(rest, need_board + k * opponents)
        b = board + draw[:need_board]
        mine = best_hand(hole, b, omaha)
        best_opp = max(best_hand(draw[need_board + i * k: need_board + (i + 1) * k], b, omaha) for i in range(opponents))
        if mine > best_opp:
            score += 1
        elif mine == best_opp:
            score += 0.5
    return round(100 * score / iters)


def cached_equity(key, hole, board, opponents, omaha):
    if key not in _EQ_CACHE:
        if len(_EQ_CACHE) > 2000:
            _EQ_CACHE.clear()
        _EQ_CACHE[key] = equity(hole, board, opponents, omaha)
    return _EQ_CACHE[key]


def _order_from(seats_in, start):
    """Seats (sorted) starting after `start` cyclically."""
    after = [s for s in seats_in if s > start]
    before = [s for s in seats_in if s <= start]
    return after + before


def start_hand(room):
    g = room["game"]
    seats = room["seats"]
    eligible = [i for i, s in enumerate(seats) if s and s["stack"] > 0]
    if len(eligible) < 2:
        g["phase"] = "waiting"
        return False
    omaha = room["variant"] == "omaha"
    dealer = _order_from(eligible, g.get("dealer", -1))[0]
    deck = new_deck()
    players = {}
    for i in eligible:
        players[str(i)] = {"hole": [deck.pop() for _ in range(4 if omaha else 2)], "bet": 0, "total": 0,
                           "folded": False, "allin": False, "acted": False}
    order = _order_from(eligible, dealer)
    if len(eligible) == 2:
        sb_seat, bb_seat = dealer, order[0]
    else:
        sb_seat, bb_seat = order[0], order[1]
    g.update({"dealer": dealer, "deck": deck, "board": [], "players": players, "street": "preflop",
              "current_bet": 0, "min_raise": g["bb"], "phase": "playing", "results": None, "rake": 0,
              "hand_no": g.get("hand_no", 0) + 1, "sb_seat": sb_seat, "bb_seat": bb_seat, "last_action": None,
              "runout": False, "runout_at": None})
    _put(room, sb_seat, min(g["sb"], seats[sb_seat]["stack"]))
    _put(room, bb_seat, min(g["bb"], seats[bb_seat]["stack"]))
    g["current_bet"] = g["bb"]
    g["turn"] = bb_seat
    _next_turn(room, bb_seat)
    if g["phase"] == "playing" and g.get("turn") is None:
        _advance(room)
    return True


def _put(room, seat, amt):
    g = room["game"]
    p = g["players"][str(seat)]
    st = room["seats"][seat]
    amt = min(amt, st["stack"])
    st["stack"] -= amt
    p["bet"] += amt
    p["total"] += amt
    if st["stack"] == 0:
        p["allin"] = True


def _can_act(g):
    return [int(s) for s, p in g["players"].items() if not p["folded"] and not p["allin"]]


def _next_turn(room, from_seat):
    g = room["game"]
    cands = [s for s in _can_act(g) if not g["players"][str(s)]["acted"] or
             g["players"][str(s)]["bet"] < g["current_bet"]]
    if not cands:
        g["turn"] = None
        return
    g["turn"] = _order_from(sorted(cands), from_seat)[0]
    g["deadline"] = time.time() + TURN_SECONDS


def pot_total(g):
    return sum(p["total"] for p in g["players"].values())


def act(room, seat, action, amount=0):
    g = room["game"]
    if g.get("phase") != "playing" or g.get("turn") != seat:
        raise ValueError("Não é sua vez")
    p = g["players"][str(seat)]
    stack = room["seats"][seat]["stack"]
    to_call = g["current_bet"] - p["bet"]
    if action == "fold":
        p["folded"] = True
    elif action == "check":
        if to_call > 0:
            raise ValueError("Não é possível passar, há aposta")
    elif action == "call":
        if to_call <= 0:
            raise ValueError("Nada para pagar")
        _put(room, seat, to_call)
    elif action in ("raise", "allin"):
        max_to = p["bet"] + stack
        if room["variant"] == "omaha":
            max_to = min(max_to, g["current_bet"] + pot_total(g) + to_call)
        raise_to = max_to if action == "allin" else int(amount)
        if raise_to > max_to:
            raise ValueError(f"Aposta máxima: {max_to}")
        if raise_to <= g["current_bet"]:
            if action == "allin":
                _put(room, seat, raise_to - p["bet"])
            else:
                raise ValueError("Aumento deve ser maior que a aposta atual")
        else:
            inc = raise_to - g["current_bet"]
            if inc < g["min_raise"] and raise_to < p["bet"] + stack:
                raise ValueError(f"Aumento mínimo para {g['current_bet'] + g['min_raise']}")
            full = inc >= g["min_raise"]
            if full:
                g["min_raise"] = inc
            g["current_bet"] = raise_to
            _put(room, seat, raise_to - p["bet"])
            for s, op in g["players"].items():
                # an incomplete all-in raise doesn't reopen action for players who already acted
                if int(s) != seat and (full or not op["acted"]):
                    op["acted"] = False
    else:
        raise ValueError("Ação inválida")
    p["acted"] = True
    g["last_action"] = {"seat": seat, "action": action, "amount": p["bet"]}
    _next_turn(room, seat)
    if g["turn"] is None or len([x for x in g["players"].values() if not x["folded"]]) == 1:
        _advance(room)


def fold_seat(room, seat):
    """Player left the table: fold them out of the current hand."""
    g = room["game"]
    p = (g.get("players") or {}).get(str(seat))
    if not p or g.get("phase") != "playing" or p["folded"]:
        return
    if g.get("turn") == seat:
        act(room, seat, "fold")
    else:
        p["folded"] = True
        if len([x for x in g["players"].values() if not x["folded"]]) == 1:
            _advance(room)


def _advance(room):
    g = room["game"]
    live = [int(s) for s, p in g["players"].items() if not p["folded"]]
    if len(live) == 1:
        winner = live[0]
        _return_uncalled(room)
        pot = pot_total(g)
        pot -= _take_rake(room, pot)
        room["seats"][winner]["stack"] += pot
        g["results"] = [{"seat": winner, "amount": pot, "hand": "Todos desistiram"}]
        _finish(g)
        return
    while True:
        for p in g["players"].values():
            p["bet"] = 0
            p["acted"] = False
        g["current_bet"] = 0
        g["min_raise"] = g["bb"]
        street = g["street"]
        if street == "preflop":
            g["board"] += [g["deck"].pop() for _ in range(3)]
            g["street"] = "flop"
        elif street == "flop":
            g["board"].append(g["deck"].pop())
            g["street"] = "turn"
        elif street == "turn":
            g["board"].append(g["deck"].pop())
            g["street"] = "river"
        else:
            _showdown(room)
            return
        if len(_can_act(g)) >= 2:
            _next_turn(room, g["dealer"])
            return
        # all-in: nobody can bet any more -> hole cards go face up and the board is dealt one street at a time
        g["runout"] = True
        g["turn"] = None
        g["runout_at"] = time.time() + (RUNOUT_RIVER_DELAY if g["street"] == "turn" else RUNOUT_DELAY)
        return


def _return_uncalled(room):
    """Chips nobody matched go straight back to their owner (never part of the pot, never raked)."""
    g = room["game"]
    ranked = sorted(g["players"].items(), key=lambda kv: kv[1]["total"], reverse=True)
    if len(ranked) < 2:
        return
    (top_seat, top), (_, second) = ranked[0], ranked[1]
    if top["folded"]:
        return  # a folded player's chips are dead money in the pot
    extra = top["total"] - second["total"]
    if extra > 0:
        top["total"] -= extra
        top["bet"] = max(0, top["bet"] - extra)
        if room["seats"][int(top_seat)]:
            room["seats"][int(top_seat)]["stack"] += extra


def _showdown(room):
    g = room["game"]
    _return_uncalled(room)
    omaha = room["variant"] == "omaha"
    scores = {s: best_hand(p["hole"], g["board"], omaha) for s, p in g["players"].items() if not p["folded"]}
    contrib = {s: p["total"] for s, p in g["players"].items()}
    levels = sorted({v for v in contrib.values() if v > 0})
    won = Counter()
    prev = 0
    rake_left = _take_rake(room, sum(contrib.values()))
    for lvl in levels:
        pot = sum(min(v, lvl) - min(v, prev) for v in contrib.values())
        r = min(rake_left, pot)  # house fee comes out of the main pot first
        pot -= r
        rake_left -= r
        elig = [s for s in scores if contrib[s] >= lvl]
        prev = lvl
        if not elig or pot <= 0:
            continue
        best = max(scores[s] for s in elig)
        winners = sorted(s for s in elig if scores[s] == best)
        share, rem = divmod(pot, len(winners))
        for i, s in enumerate(winners):
            won[s] += share + (1 if i < rem else 0)
    for s, amt in won.items():
        if room["seats"][int(s)]:
            room["seats"][int(s)]["stack"] += amt
    g["results"] = [{"seat": int(s), "amount": won.get(s, 0), "hand": HAND_NAMES[scores[s][0]],
                     "hole": g["players"][s]["hole"]} for s in scores]
    g["street"] = "showdown"
    _finish(g)


def _take_rake(room, pot):
    """House fee (cash tables only): rake_pct % of the pot, rounded down. Server credits it to the promoter."""
    g = room["game"]
    rake = int(pot * room.get("rake_pct", 0) // 100)
    if room.get("rake_cap"):
        rake = min(rake, room["rake_cap"])
    if room.get("nfnd") and not g.get("board"):
        rake = 0  # no flop, no drop
    g["rake"] = rake
    g["rake_pending"] = g.get("rake_pending", 0) + rake
    return rake


def _finish(g):
    g["runout"] = False
    g["phase"] = "hand_over"
    g["turn"] = None
    g["ended_at"] = time.time()


RUNOUT_DELAY = 2.0  # seconds between flop -> turn and river -> showdown on an all-in
RUNOUT_RIVER_DELAY = 3.0  # a longer breath before the river


def tick(room):
    g = room.get("game") or {}
    now = time.time()
    if g.get("phase") == "playing" and g.get("runout") and now >= (g.get("runout_at") or 0):
        _advance(room)
        return True
    if g.get("phase") == "hand_over" and now - g.get("ended_at", now) > 5:
        start_hand(room)
        return True
    if g.get("phase") == "playing" and g.get("turn") is not None and now > g.get("deadline", now + 1):
        seat = g["turn"]
        p = g["players"][str(seat)]
        act(room, seat, "check" if p["bet"] >= g["current_bet"] else "fold")
        return True
    return False


def view(room, seat):
    g = room.get("game") or {}
    if not g.get("players"):
        return {"phase": g.get("phase", "waiting"), "sb": g.get("sb"), "bb": g.get("bb")}
    reveal = g.get("street") == "showdown" or bool(g.get("runout"))
    players = {}
    for s, p in g["players"].items():
        show = int(s) == seat or (reveal and not p["folded"]) or p.get("shown", False)
        players[s] = {"bet": p["bet"], "total": p["total"], "folded": p["folded"], "allin": p["allin"],
                      "hole": p["hole"] if show else None, "cards": len(p["hole"]), "shown": p.get("shown", False)}
    out = {k: g.get(k) for k in ("phase", "sb", "bb", "dealer", "board", "street", "current_bet", "min_raise",
                                 "turn", "results", "hand_no", "deadline", "last_action", "sb_seat", "bb_seat", "rake",
                                 "runout", "runout_at")}
    out["players"] = players
    out["pot"] = pot_total(g)
    mine = g["players"].get(str(seat)) if seat is not None else None
    omaha = room.get("variant") == "omaha"
    if mine and not mine["folded"] and len(g.get("board") or []) >= 3:
        rank = best_hand(mine["hole"], g["board"], omaha)[0]
        out["my_hand_name"] = HAND_NAMES[rank]
        out["my_hand_rank"] = rank
    elif mine and not mine["folded"]:
        out["my_hand_rank"] = 1 if len({c[0] for c in mine["hole"]}) < len(mine["hole"]) else 0
    if mine and not mine["folded"] and g.get("phase") == "playing" and len(g.get("board") or []) < 5:
        opp = sum(1 for k, p in g["players"].items() if k != str(seat) and not p["folded"])
        key = (room.get("code"), g.get("hand_no"), len(g["board"]), seat, opp)
        out["equity"] = cached_equity(key, mine["hole"], list(g["board"]), opp, omaha)
    me = g["players"].get(str(seat)) if seat is not None else None
    if me and room["seats"][seat]:
        stack = room["seats"][seat]["stack"]
        to_call = g["current_bet"] - me["bet"]
        max_to = me["bet"] + stack
        if room["variant"] == "omaha":
            max_to = min(max_to, g["current_bet"] + out["pot"] + to_call)
        out["me"] = {"to_call": max(0, to_call), "min_raise_to": min(g["current_bet"] + g["min_raise"], me["bet"] + stack),
                     "max_raise_to": max_to}
    return out
