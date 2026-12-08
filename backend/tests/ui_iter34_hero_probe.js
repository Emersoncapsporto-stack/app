// Iter34: hero box / hole cards placement vs board, table wrap and opponent seats (used inside page.evaluate)
() => {
  const r = (el) => { const b = el.getBoundingClientRect(); return { x: Math.round(b.x), y: Math.round(b.y), w: Math.round(b.width), h: Math.round(b.height) }; };
  const inter = (a, b) => Math.max(0, Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x)) * Math.max(0, Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y));
  const q = (id) => document.querySelector(`[data-testid="${id}"]`);
  const board = q('poker-board');
  const out = { vw: innerWidth, vh: innerHeight, street: q('poker-street')?.innerText, overlaps: [] };
  if (!board) return out;
  out.board = r(board);
  const dealer = q('table-dealer');
  const wrap = dealer ? dealer.parentElement : null;
  if (wrap) out.tableWrap = r(wrap);
  const ids = ['poker-seat-me', 'poker-my-hole', 'poker-hero-box', 'poker-my-hand', 'poker-hand-result', 'poker-refill-button', 'poker-fold-button', 'poker-call-button', 'poker-check-button', 'poker-raise-button', 'poker-turn-indicator', 'poker-pot', 'poker-you-win'];
  ids.forEach((id) => { const e = q(id); if (e) { const b = r(e); if (b.w && b.h) out[id] = b; } });
  // opponent seats (only the top-level seat views poker-seat-N)
  out.seats = {};
  document.querySelectorAll('[data-testid^="poker-seat-"]').forEach((e) => {
    const id = e.getAttribute('data-testid');
    if (!/^poker-seat-\d+$/.test(id)) return;
    const b = r(e); if (b.w && b.h) out.seats[id] = b;
  });
  out.bets = {};
  document.querySelectorAll('[data-testid^="poker-bet-"]').forEach((e) => { out.bets[e.getAttribute('data-testid')] = r(e); });
  const chk = (aId, a, bId, b) => { if (!a || !b) return; const v = inter(a, b); if (v > 4) out.overlaps.push(`${aId} x ${bId}: ${v}`); };
  ['poker-seat-me', 'poker-my-hole', 'poker-hand-result', 'poker-my-hand'].forEach((id) => chk(id, out[id], 'board', out.board));
  ['poker-seat-me', 'poker-my-hole'].forEach((id) => Object.entries(out.seats).forEach(([s, b]) => chk(id, out[id], s, b)));
  chk('poker-hand-result', out['poker-hand-result'], 'poker-seat-me', out['poker-seat-me']);
  chk('poker-hand-result', out['poker-hand-result'], 'poker-my-hole', out['poker-my-hole']);
  Object.entries(out.bets).forEach(([k, b]) => { chk(k, b, 'board', out.board); chk(k, b, 'poker-my-hole', out['poker-my-hole']); chk(k, b, 'poker-seat-me', out['poker-seat-me']); });
  const me = out['poker-seat-me'];
  if (me && out.tableWrap) {
    const tw = out.tableWrap;
    out.heroCenterOffset = Math.round(me.x + me.w / 2 - (tw.x + tw.w / 2));
    out.heroBottomVsTable = (me.y + me.h) - (tw.y + tw.h);
    out.heroBelowBoard = me.y >= out.board.y + out.board.h;
    out.heroOffscreen = me.y + me.h > innerHeight || me.y < 0;
  }
  // hit test the centre of each action button
  out.hit = {};
  ['poker-fold-button', 'poker-call-button', 'poker-check-button', 'poker-raise-button', 'poker-refill-button'].forEach((id) => {
    const b = out[id]; if (!b) return;
    const el = document.elementFromPoint(b.x + b.w / 2, b.y + b.h / 2);
    out.hit[id] = el ? (el.closest('[data-testid]')?.getAttribute('data-testid')) : null;
  });
  return out;
}
