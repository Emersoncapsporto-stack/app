# Iter40: offline sim of slot.spin_outcome — stacked WILD frequency, grid correctness, RTP near target
import sys
sys.path.insert(0, "/app/backend")
import slot  # noqa

N = 60000
for gid in ("tiger", "dragon", "carnaval"):
    g = slot.game(gid)
    c = {"rtp": 95, "respin_chance": 3, "win_freq": 100, "prize_size": 100}
    try:
        c = {**c, **slot.game_cfg(gid)}
    except Exception as e:
        print("cfg err", e)
    stacks = bad = feats = 0
    total = 0.0
    kinds = {}
    for _ in range(N):
        grid, wins, mult, full, feat = slot.spin_outcome(c, g, gid)
        total += mult
        if feat:
            kinds[feat["type"]] = kinds.get(feat["type"], 0) + 1
            if feat["type"] == "stack":
                stacks += 1
                col = feat["col"]
                if not all(grid[r * 3 + col] == g["wild"] for r in range(3)):
                    bad += 1
    # raw stack frequency (pre-gate)
    import random
    rng = random.Random(1)
    raw = sum(1 for _ in range(N) if (slot.feature_roll(g, rng, c["respin_chance"])[2] or {}).get("type") == "stack")
    print(f"{gid}: cfg rtp={c['rtp']} wf={c.get('win_freq')} ps={c.get('prize_size')} | raw stack%={raw/N*100:.2f} "
          f"post-gate stack%={stacks/N*100:.2f} bad_cols={bad} kinds={kinds} realized RTP={total/N*100:.1f}% "
          f"estimate={slot.estimate(gid)} base={slot.base_rtp(float(c['respin_chance']), gid, slot.pay_key(g)):.3f}")
