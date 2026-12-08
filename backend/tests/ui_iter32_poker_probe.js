// Iter32: returns overlap info between poker board and other table elements (used inside page.evaluate)
() => {
  const r = (el) => { const b = el.getBoundingClientRect(); return { x: b.x, y: b.y, w: b.width, h: b.height }; };
  const inter = (a, b) => Math.max(0, Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x)) * Math.max(0, Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y));
  const board = document.querySelector('[data-testid="poker-board"]');
  if (!board) return { board: null };
  const bb = r(board);
  const out = { board: bb, vw: innerWidth, vh: innerHeight, overlaps: [], items: {} };
  const sel = '[data-testid^="poker-seat-"],[data-testid^="poker-bet-"],[data-testid="poker-hero-box"],[data-testid="poker-my-hole"],[data-testid="poker-my-hand"],[data-testid="poker-turn-indicator"],[data-testid="poker-seat-notice"],[data-testid="poker-turn-timer"],[data-testid="poker-chat-fab"],[data-testid="poker-side-rail"],[data-testid="poker-quick-bar"],[data-testid="poker-fold-button"],[data-testid="poker-call-button"],[data-testid="poker-check-button"],[data-testid="poker-raise-button"],[data-testid="poker-hand-result"],[data-testid="poker-blind-badge"]';
  document.querySelectorAll(sel).forEach((el) => {
    if (board.contains(el) || el.contains(board)) return;
    const b = r(el);
    if (b.w === 0 || b.h === 0) return;
    const id = el.getAttribute('data-testid');
    out.items[id] = [Math.round(b.x), Math.round(b.y), Math.round(b.w), Math.round(b.h)];
    const a = inter(bb, b);
    if (a > 4) out.overlaps.push({ id, area: Math.round(a) });
  });
  // offscreen check for board
  out.boardOffscreen = bb.x < 0 || bb.y < 0 || bb.x + bb.w > innerWidth || bb.y + bb.h > innerHeight;
  out.boardText = board.innerText.replace(/\n/g, ' ').slice(0, 80);
  out.boardImgs = board.querySelectorAll('img, [data-testid^="card"]').length;
  return out;
}
