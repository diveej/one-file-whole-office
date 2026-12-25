(function () {
  'use strict';
  const app = document.getElementById('app');
  let keep = {}; try { keep = JSON.parse(localStorage.getItem('desk') || '{}'); } catch (e) { }
  const ui = { tab: 'street', note: keep.note || '', first: keep.first || '', last: keep.last || '', read: keep.read || 0, hints: keep.hints || {} };
  let world = { state: 'starting', offices: [], messages: [] }, last = '', missed = 0, sureTimer;
  const store = () => { try { localStorage.setItem('desk', JSON.stringify({ note: ui.note, first: ui.first, last: ui.last, read: ui.read, hints: ui.hints })); } catch (e) { } };
  function paintNote() { const c = document.getElementById('dk-canvas'); if (c) DKNote.draw(c, world, ui); }
  function draw(force) {
    const busy = document.activeElement && /TEXTAREA|INPUT/.test(document.activeElement.tagName);
    if (busy && !force) return paintNote();
    const html = DK.view(world, ui);
    if (html !== last || force) { const y = scrollY; app.innerHTML = last = html; scrollTo(0, y); }
    paintNote();
  }
  async function look() {
    try { world = await (await fetch('api/world', { cache: 'no-store' })).json(); missed = 0; } catch (e) { if (++missed > 5) world = Object.assign({}, world, { state: 'away' }); }
    if ((world.messages || []).length === 0) ui.read = 0;
    draw();
  }
  const post = p => fetch('api/' + p, { method: 'POST' }).then(look, look);
  app.addEventListener('click', async e => {
    const b = e.target.closest('[data-act]'); if (!b) return;
    const a = b.dataset.act;
    if (a !== 'rebuild') ui.sure = false;
    if (a === 'tab') { ui.tab = b.dataset.tab; if (ui.tab === 'messages' && world.messages.length) { ui.read = world.messages.length; store(); } }
    if (a === 'paper') ui.paper = b.dataset.paper;
    if (a === 'hint') { ui.hints = Object.assign({}, ui.hints, { [b.dataset.hint]: (ui.hints[b.dataset.hint] || 0) + 1 }); store(); }
    if (a === 'try') ui.tried = b.dataset.office;
    if (a === 'back') { await post('bring-back/' + encodeURIComponent(b.dataset.office)); }
    if (a === 'answer') { const t = (ui.reply || '').trim(); if (t) { ui.reply = ''; await fetch('api/answer', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text: t }) }).then(look, look); } }
    if (a === 'tuesday') { ui.tried = null; await post('tuesday'); }
    if (a === 'rebuild') {
      if (!ui.sure) { ui.sure = true; clearTimeout(sureTimer); sureTimer = setTimeout(() => { ui.sure = false; draw(true); }, 5000); }
      else { ui.sure = false; await post('rebuild'); }
    }
    if (a === 'save') {
      const p = DK.noteFile(ui);
      if (p.missing) ui.saved = p.missing;
      else {
        const name = p.name, c = document.getElementById('dk-canvas');
        DKNote.draw(c, world, ui);
        c.toBlob(bl => { const l = document.createElement('a'); l.href = URL.createObjectURL(bl); l.download = name; document.body.append(l); l.click(); l.remove(); }, 'image/png');
        ui.saved = 'Saved as ' + name + '. Open it, and check your two offices and the number of files.';
      }
    }
    draw(true);
  });
  app.addEventListener('input', e => {
    const id = e.target.id;
    if (id === 'dk-text') { ui.note = e.target.value; const bad = DK.jargon(ui.note), w = document.getElementById('dk-words'); w.innerHTML = bad.length ? `Dr. Tate won't know ${bad.length > 1 ? 'these words' : 'this word'}: <b>${bad.join(', ')}</b>` : `${900 - ui.note.length} letters left on the page.`; }
    if (id === 'dk-reply') { ui.reply = e.target.value; return; }
    if (id === 'dk-first') ui.first = e.target.value;
    if (id === 'dk-last') ui.last = e.target.value;
    store(); paintNote();
  });
  app.addEventListener('keydown', e => { if (e.target.id === 'dk-reply' && e.key === 'Enter') app.querySelector('[data-act=answer]').click(); });
  (document.fonts ? Promise.all(['800 20px DKHead', '500 20px DKText', '600 20px DKMono'].map(f => document.fonts.load(f))) : Promise.resolve()).then(() => { draw(true); look(); setInterval(look, 1500); });
})();
