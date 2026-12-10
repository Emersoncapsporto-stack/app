"""Server-authoritative Truco engine (Paulista & Mineiro). Cards like '4C', 'AS', 'QH'."""
import secrets
import time

RANKS = ['4', '5', '6', '7', 'Q', 'J', 'K', 'A', '2', '3']
SUITS = ['D', 'S', 'H', 'C']  # ouros < espadas < copas < paus
LADDER = {"paulista": [1, 3, 6, 9, 12], "mineiro": [2, 4, 6, 10, 12]}
MINEIRO_MANILHAS = {'4C': 103, '7H': 102, 'AS': 101, '7D': 100}
TURN_SECONDS = 15
BOT_DELAY = 1.6  # a bot-controlled seat plays this many seconds after its turn starts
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


def _lock_at(g):
    return 11 if g["variant"] == "paulista" else 10


def _locked_value(g):
    """Mão de onze (Paulista: 11 pts) / mão de dez (Mineiro: 10 pts) — no truco, fixed value."""
    if any(s == _lock_at(g) for s in g["scores"]):
        return 3 if g["variant"] == "paulista" else 4
    return None


def _onze_team(g):
    """The single team sitting at 11 must decide to play (worth 3) or run (rivals score 1). Both at 11 = mão de ferro."""
    at = [t for t in (0, 1) if g["scores"][t] == _lock_at(g)]
    return at[0] if len(at) == 1 else None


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
    ot = _onze_team(g)
    g["onze"] = {"team": ot} if ot is not None else None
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


def act(g, seat, action, card=None, covered=False):
    n = g["n"]
    team = seat % 2
    if g["phase"] != "playing":
        raise ValueError("A mão não está em andamento")
    p = g["pending"]
    onze = g.get("onze")
    if action in ("onze_play", "onze_run"):
        if not onze or onze["team"] != team:
            raise ValueError("Nada para decidir")
        g["onze"] = None
        if action == "onze_run":
            g["value"] = LADDER[g["variant"]][0]
            end_hand(g, 1 - team, "correu_onze")
            return
        g["deadline"] = time.time() + TURN_SECONDS
        return
    if onze:
        raise ValueError("Aguardando a decisão da mão de onze")
    if action == "play":
        if p:
            raise ValueError("Responda ao pedido de truco primeiro")
        if g["turn"] != seat:
            raise ValueError("Não é sua vez")
        hand = g["hands"][str(seat)]
        if card not in hand:
            raise ValueError("Carta inválida")
        if covered and not g["tricks"]:
            raise ValueError("Carta coberta só a partir da segunda rodada")
        hand.remove(card)
        g["played"].append({"seat": seat, "card": card, "covered": bool(covered)})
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
        g["answer"] = {"seat": seat, "action": action, "value": p["value"], "hand_no": g.get("hand_no")}  # who answered (voice)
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
    powers = [(-1 if x.get("covered") else card_power(x["card"], g["variant"], g["vira"]), x["seat"])
              for x in g["played"]]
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


def actor(g):
    """Seat whose decision the table is waiting for (onze decision, truco response or card play)."""
    if g.get("phase") != "playing":
        return None
    n = g["n"]
    if g.get("onze"):
        return next(s for s in range(n) if s % 2 == g["onze"]["team"])
    if g.get("pending"):
        return (g["pending"]["by_seat"] + 1) % n
    return g["turn"]


def _strength(g, cards):
    """0..1 rough hand strength from card powers (manilhas count big)."""
    if not cards:
        return 0.0
    pw = [card_power(c, g["variant"], g.get("vira")) for c in cards]
    score = sum(1.0 if p >= 100 else p / 9 * 0.75 for p in pw)
    return min(1.0, score / max(1, len(cards)) + 0.08 * sum(1 for p in pw if p >= 100))


def bot_decide(g, seat):
    """Legal Paulista/Mineiro move for a bot-controlled seat: (action, card)."""
    team = seat % 2
    hand = g["hands"][str(seat)]
    won = g["tricks"].count(team)
    lost = len([t for t in g["tricks"] if t not in (team, -1)])
    if g.get("onze"):
        return ("onze_play" if _strength(g, hand) >= 0.45 or won else "onze_run"), None
    p = g.get("pending")
    if p:
        st = _strength(g, hand) + 0.25 * won - 0.25 * lost - 0.04 * (p["value"] // 3)
        if st >= 0.85 and p["value"] < 12:
            return "raise", None
        return ("accept" if st >= 0.45 else "run"), None
    pw = lambda c: card_power(c, g["variant"], g.get("vira"))
    ordered = sorted(hand, key=pw)
    played = [x for x in g["played"]]
    if not played:  # leading the trick: strongest card first (closes the hand faster)
        return "play", ordered[-1]
    best = max(played, key=lambda x: -1 if x.get("covered") else pw(x["card"]))
    best_pw = -1 if best.get("covered") else pw(best["card"])
    if best["seat"] % 2 == team:  # partner is winning: throw the weakest card
        return "play", ordered[0]
    beat = [c for c in ordered if pw(c) > best_pw]
    return "play", (beat[0] if beat else ordered[0])


def bot_act(g, seat):
    action, card = bot_decide(g, seat)
    act(g, seat, action, card)


def tick(g):
    """Auto dealer: next hand after a pause; bots play their seats; a 15s timeout hands the seat to the bot."""
    now = time.time()
    changed = False
    if g.get("phase") == "hand_over" and now - g.get("ended_at", now) > 3:
        g["dealer"] = (g["dealer"] + 1) % g["n"]
        deal_hand(g)
        changed = True
    elif g.get("phase") == "playing":
        a = actor(g)
        bots = g.setdefault("bots", [])
        if a in bots and now > g.get("deadline", now) - TURN_SECONDS + BOT_DELAY:
            bot_act(g, a)
            changed = True
        elif now > g.get("deadline", now + 1):
            # a missed turn is auto-played once; only 2 consecutive missed turns hand the seat to the bot
            misses = g.setdefault("misses", {})
            k = str(a)
            misses[k] = misses.get(k, 0) + 1
            if misses[k] >= 2 and a not in bots:
                bots.append(a)  # Bot Assumiu: plays until the player taps "Reassumir" or acts
            bot_act(g, a)
            changed = True
    return changed


def view(g, seat):
    if not g:
        return None
    out = {k: g.get(k) for k in ("variant", "scores", "dealer", "hand_no", "vira", "turn", "played", "last_trick",
                                 "tricks", "value", "pending", "last_raise_team", "phase", "last_result", "locked",
                                 "winner_team", "deadline", "bots", "answer")}
    out["bots"] = out["bots"] or []
    out["manilha"] = manilha_rank(g)
    out["turn_seconds"] = TURN_SECONDS
    out["onze"] = g.get("onze")
    hide = lambda xs: [dict(x, card=None) if x.get("covered") and x["seat"] != seat else x for x in xs or []]
    out["played"], out["last_trick"] = hide(g.get("played")), hide(g.get("last_trick"))
    n = g["n"]
    mine = seat is not None and g.get("onze") and seat % 2 == g["onze"]["team"] and n == 4
    out["partner_hand"] = g["hands"].get(str((seat + 2) % n), []) if mine else None
    out["my_hand"] = g["hands"].get(str(seat), []) if seat is not None else []
    # dupla signals: only the partner's own signal is ever sent to this seat (rivals never receive it)
    if seat is not None and n == 4:
        sig = (g.get("signals") or {}).get(str((seat + 2) % n))
        out["partner_signal"] = sig if sig and time.time() - sig["at"] < 8 else None
    out["hand_counts"] = {k: len(v) for k, v in g["hands"].items()}
    nv = None
    if g.get("phase") == "playing" and not g.get("locked") and g["value"] < 12:
        nv = _next_value(g, g["pending"]["value"] if g.get("pending") else g["value"])
    out["next_value"] = nv
    return out
