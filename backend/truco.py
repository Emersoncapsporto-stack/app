"""Server-authoritative Truco engine (Paulista & Mineiro). Cards like '4C', 'AS', 'QH'."""
import secrets
import time

RANKS = ['4', '5', '6', '7', 'Q', 'J', 'K', 'A', '2', '3']
SUITS = ['D', 'S', 'H', 'C']  # ouros < espadas < copas < paus
LADDER = {"paulista": [1, 3, 6, 9, 12], "mineiro": [2, 4, 6, 10, 12]}
MINEIRO_MANILHAS = {'4C': 103, '7H': 102, 'AS': 101, '7D': 100}
TURN_SECONDS = 40
_rng = secrets.SystemRandom()


def new_deck():
    deck = [r + s for r in RANKS for s in SUITS]
    _rng.shuffle(deck)
    return deck


def card_power(card, variant, vira):
    r, s = card[:-1], card[-1]
    if variant == "mineiro":
        if card in MINEIRO_MANILHAS:
            return MINEIRO_MANILHAS[card]
        return RANKS.index(r)
    manilha = RANKS[(RANKS.index(vira[:-1]) + 1) % len(RANKS)]
    if r == manilha:
        return 100 + SUITS.index(s)
    return RANKS.index(r)


def manilha_rank(g):
    if g["variant"] == "mineiro" or not g.get("vira"):
        return None
    return RANKS[(RANKS.index(g["vira"][:-1]) + 1) % len(RANKS)]


def _locked_value(g):
    """Mão de onze (Paulista: 11 pts) / mão de dez (Mineiro: 10 pts) — no truco, fixed value."""
    lock_at = 11 if g["variant"] == "paulista" else 10
    if any(s == lock_at for s in g["scores"]):
        return 3 if g["variant"] == "paulista" else 4
    return None


def start_game(g, n):
    g.update({"n": n, "scores": [0, 0], "dealer": _rng.randrange(n), "hand_no": 0, "winner_team": None})
    deal_hand(g)


def deal_hand(g):
    n = g["n"]
    deck = new_deck()
    g["hand_no"] += 1
    g["hands"] = {str(i): deck[i * 3:(i + 1) * 3] for i in range(n)}
    g["vira"] = deck[n * 3] if g["variant"] == "paulista" else None
    g["turn"] = (g["dealer"] + 1) % n
    g["played"] = []
    g["last_trick"] = []
    g["tricks"] = []
    locked = _locked_value(g)
    g["locked"] = locked is not None
    g["value"] = locked or LADDER[g["variant"]][0]
    g["pending"] = None
    g["last_raise_team"] = None
    g["phase"] = "playing"
    g["last_result"] = None
    g["deadline"] = time.time() + TURN_SECONDS


def _next_value(g, v):
    ladder = LADDER[g["variant"]]
    idx = ladder.index(v) if v in ladder else 0
    return ladder[min(idx + 1, len(ladder) - 1)]


def _hand_winner(tricks):
    w = [t for t in tricks]
    for team in (0, 1):
        if w.count(team) >= 2:
            return team
    if len(w) >= 2:
        if w[0] == -1 and w[1] != -1:
            return w[1]
        if w[0] != -1 and w[1] == -1:
            return w[0]
    if len(w) == 3:
        if w[2] != -1 and w[0] == -1 and w[1] == -1:
            return w[2]
        if w[2] == -1:
            return w[0] if w[0] != -1 else -1
        return w[2]
    return None


def end_hand(g, team, reason):
    pts = g["value"]
    if team >= 0:
        g["scores"][team] = min(12, g["scores"][team] + pts)
    g["last_result"] = {"winner_team": team, "points": pts if team >= 0 else 0, "reason": reason,
                        "hands": None}
    g["pending"] = None
    g["ended_at"] = time.time()
    if team >= 0 and g["scores"][team] >= 12:
        g["phase"] = "game_over"
        g["winner_team"] = team
    else:
        g["phase"] = "hand_over"


def act(g, seat, action, card=None):
    n = g["n"]
    team = seat % 2
    if g["phase"] != "playing":
        raise ValueError("A mão não está em andamento")
    p = g["pending"]
    if action == "play":
        if p:
            raise ValueError("Responda ao pedido de truco primeiro")
        if g["turn"] != seat:
            raise ValueError("Não é sua vez")
        hand = g["hands"][str(seat)]
        if card not in hand:
            raise ValueError("Carta inválida")
        hand.remove(card)
        g["played"].append({"seat": seat, "card": card})
        if len(g["played"]) == n:
            _resolve_trick(g)
        else:
            g["turn"] = (seat + 1) % n
    elif action == "truco":
        if p or g["turn"] != seat:
            raise ValueError("Você só pode pedir truco na sua vez")
        if g["locked"]:
            raise ValueError("Truco bloqueado nesta mão")
        if g["last_raise_team"] == team or g["value"] >= 12:
            raise ValueError("Não é possível aumentar agora")
        g["pending"] = {"by_team": team, "by_seat": seat, "value": _next_value(g, g["value"])}
    elif action == "fold":
        # "Correr" from the hand on your own turn: the other side scores what the hand is worth now
        if p or g["turn"] != seat:
            raise ValueError("Você só pode correr na sua vez")
        end_hand(g, 1 - team, "correu")
        return
    elif action in ("accept", "run", "raise"):
        if not p or p["by_team"] == team:
            raise ValueError("Nada para responder")
        if action == "accept":
            g["value"] = p["value"]
            g["last_raise_team"] = p["by_team"]
            g["pending"] = None
        elif action == "run":
            end_hand(g, p["by_team"], "correu")
            return
        else:
            if p["value"] >= 12:
                raise ValueError("Valor máximo atingido")
            g["value"] = p["value"]
            g["last_raise_team"] = p["by_team"]
            g["pending"] = {"by_team": team, "by_seat": seat, "value": _next_value(g, p["value"])}
    else:
        raise ValueError("Ação inválida")
    g["deadline"] = time.time() + TURN_SECONDS


def _resolve_trick(g):
    powers = [(card_power(x["card"], g["variant"], g["vira"]), x["seat"]) for x in g["played"]]
    best = max(pw for pw, _ in powers)
    winners = [s for pw, s in powers if pw == best]
    teams = {s % 2 for s in winners}
    trick_team = teams.pop() if len(teams) == 1 else -1
    g["tricks"].append(trick_team)
    g["last_trick"] = g["played"]
    g["played"] = []
    g["turn"] = winners[0]
    w = _hand_winner(g["tricks"])
    if w is not None:
        end_hand(g, w, "rodadas")
    elif len(g["tricks"]) == 3:
        end_hand(g, -1, "empate")


def tick(g):
    """Auto dealer: next hand after a pause; auto-act on timeouts."""
    now = time.time()
    changed = False
    if g.get("phase") == "hand_over" and now - g.get("ended_at", now) > 3:
        g["dealer"] = (g["dealer"] + 1) % g["n"]
        deal_hand(g)
        changed = True
    elif g.get("phase") == "playing" and now > g.get("deadline", now + 1):
        p = g["pending"]
        if p:
            responder = next(s for s in range(g["n"]) if s % 2 != p["by_team"])
            act(g, responder, "accept")
        else:
            seat = g["turn"]
            act(g, seat, "play", g["hands"][str(seat)][0])
        changed = True
    return changed


def view(g, seat):
    if not g:
        return None
    out = {k: g.get(k) for k in ("variant", "scores", "dealer", "hand_no", "vira", "turn", "played", "last_trick",
                                 "tricks", "value", "pending", "last_raise_team", "phase", "last_result", "locked",
                                 "winner_team", "deadline")}
    out["manilha"] = manilha_rank(g)
    out["my_hand"] = g["hands"].get(str(seat), []) if seat is not None else []
    out["hand_counts"] = {k: len(v) for k, v in g["hands"].items()}
    nv = None
    if g.get("phase") == "playing" and not g.get("locked") and g["value"] < 12:
        nv = _next_value(g, g["pending"]["value"] if g.get("pending") else g["value"])
    out["next_value"] = nv
    return out
