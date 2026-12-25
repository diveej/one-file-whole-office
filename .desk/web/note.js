/* Draws the one-page note. DKNote.draw(canvas, world, ui) */
(function (root) {
  'use strict';
  const N = '#17324d', M = '#2f8f78', H = 'DKHead', T = 'DKText';
  function lines(c, text, width) {
    const out = [];
    for (const para of String(text).split('\n')) {
      let l = '';
      for (const w of para.split(/\s+/)) {
        const t = l ? l + ' ' + w : w;
        if (c.measureText(t).width > width && l) { out.push(l); l = w; } else l = t;
      }
      out.push(l);
    }
    return out;
  }
  function rr(c, x, y, w, h, r, fill, stroke, lw) {
    c.beginPath(); c.roundRect(x, y, w, h, r);
    if (fill) { c.fillStyle = fill; c.fill(); }
    if (stroke) { c.strokeStyle = stroke; c.lineWidth = lw || 4; c.stroke(); }
  }
  function house(c, o, x, y, w) {
    const D = root.DK, h = 270;
    rr(c, x, y + 34, w, h, 14, '#fff', N, 5);
    c.font = `800 27px ${H}`; let s = o.sign || o.key;
    const sw = Math.min(w - 30, c.measureText(s).width + 44);
    rr(c, x + (w - sw) / 2, y + 6, sw, 54, 11, M, N, 5);
    c.fillStyle = '#fff'; c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillText(s, x + w / 2, y + 34, sw - 20);
    const doors = [['Booking', o.booking_door, 443, x + 26], ['Files', o.files_door, 445, x + w - 106]];
    for (const [name, d, port, dx] of doors) {
      const [, who, say] = D.whoText(o, d, port);
      rr(c, dx, y + 96, 80, 112, 6, N); rr(c, dx + 7, y + 103, 66, 105, 3, who === 'all' ? '#fff6d8' : M);
      if (who === 'desk') { c.strokeStyle = N; c.lineWidth = 5; c.beginPath(); c.arc(dx + 40, y + 155, 9, Math.PI, 0); c.lineTo(dx + 49, y + 164); c.moveTo(dx + 31, y + 155); c.lineTo(dx + 31, y + 164); c.stroke(); rr(c, dx + 24, y + 163, 32, 25, 4, '#f3c65b', N, 3); }
      if (who === 'all') { c.fillStyle = M; c.beginPath(); c.moveTo(dx + 7, y + 103); c.lineTo(dx + 42, y + 116); c.lineTo(dx + 42, y + 208); c.lineTo(dx + 7, y + 208); c.fill(); }
      c.fillStyle = N; c.font = `700 19px ${T}`; c.fillText(name, dx + 40, y + 226);
      c.font = `500 17px ${T}`; c.fillText(say, dx + 40, y + 250);
    }
    const n = o.files || 0, bx = x + 126, bw = w - 252;
    for (let i = 0; i < Math.min(12, Math.ceil(n / 100)); i++) { c.fillStyle = ['#fff', '#fdf3d0', '#e4f1fb'][i % 3]; c.strokeStyle = N; c.lineWidth = 2; c.beginPath(); c.roundRect(bx + 12 + i * (bw - 40) / 12, y + 108 - (i % 3) * 6, 26, 44, 4); c.fill(); c.stroke(); }
    rr(c, bx, y + 132, bw, 62, 9, '#d9aa57', '#8a6526', 3);
    if ((o.locks || []).includes('patient_drive')) { const lx = bx + bw - 44; c.strokeStyle = N; c.lineWidth = 5; c.beginPath(); c.arc(lx + 16, y + 154, 9, Math.PI, 0); c.lineTo(lx + 25, y + 162); c.moveTo(lx + 7, y + 154); c.lineTo(lx + 7, y + 162); c.stroke(); rr(c, lx, y + 161, 32, 25, 4, '#fffaf0', N, 3); }
    c.fillStyle = n ? N : '#c9283f'; c.font = `850 42px ${H}`; c.fillText(D.num(n), x + w / 2, y + 222);
    c.fillStyle = N; c.font = `500 18px ${T}`; c.fillText((o.locks || []).includes('patient_drive') ? 'files, locked' : 'patient files', x + w / 2, y + 252);
    c.font = `600 19px ${T}`; c.fillText('Files: ' + String(D.PLACE[o.place] || o.place) + '   Copies: ' + String(D.PLACE[o.copies_place] || o.copies_place || 'none'), x + w / 2, y + 282, w - 24);
  }
  function draw(cv, w, ui) {
    const c = cv.getContext('2d'), W = 1240, HH = 1600;
    c.setTransform(1, 0, 0, 1, 0, 0); c.fillStyle = '#fff'; c.fillRect(0, 0, W, HH);
    c.fillStyle = M; c.fillRect(0, 0, W, 22);
    c.textAlign = 'left'; c.textBaseline = 'middle'; c.fillStyle = N; c.font = `800 46px ${H}`; c.fillText('Teacup Dental', 90, 92);
    const name = [ui.first, ui.last].filter(Boolean).join(' ');
    c.font = `600 24px ${T}`; c.textAlign = 'right'; c.fillText(name || 'Your name', W - 90, 80); c.font = `500 21px ${T}`; c.fillText('Cloud engineer', W - 90, 110);
    c.fillStyle = '#cfe2d8'; c.fillRect(90, 142, W - 180, 3);
    const list = (w.offices || []).slice(0, 2), bw = list.length > 1 ? 515 : 640;
    list.forEach((o, i) => house(c, o, list.length > 1 ? 90 + i * 545 : 300, 180, bw));
    if (list.length > 1 && list.every(o => (o.locks || []).includes('patient_drive'))) { c.textAlign = 'center'; c.fillStyle = M; c.font = `800 35px ${H}`; c.fillText('Try to delete one of these offices, and the file says no.', W / 2, 518, W - 180); }
    const second = list.find(o => o.key !== 'duluth'), lost = second && (second.events || []).filter(e => e.kind === 'lost' && e.files).pop();
    if (second) { const n = second.files, all = lost ? lost.files : n; c.textAlign = 'center'; c.fillStyle = N; c.font = `600 25px ${T}`; c.fillText(n === all ? `All ${n} patient files in the new office are safe` : `${n} of ${all} patient files in the new office are back`, W / 2, 562, W - 180); }
    c.textAlign = 'left'; c.textBaseline = 'alphabetic'; c.fillStyle = N;
    let size = 31, ls; const text = ui.note || 'Dear Dr. Tate,';
    do { c.font = `450 ${size}px ${T}`; ls = lines(c, text, W - 180); size -= 1; } while (ls.length * size * 1.5 > HH - 717 && size > 18);
    let y = 632; for (const l of ls) { c.fillText(l, 90, y); y += (size + 1) * 1.46; }
    c.fillStyle = M; c.fillRect(0, HH - 22, W, 22);
  }
  root.DKNote = { draw };
})(window);
