/* The Desk. DK.view(world, ui) returns the page as HTML and changes nothing,
   so the same world always draws the same picture. */
(function (root) {
  'use strict';
  const PLACE = {
    'us-east-2': 'Ohio, USA', 'us-west-2': 'Oregon, USA', 'us-east-1': 'Virginia, USA', 'us-west-1': 'California, USA',
    'ca-central-1': 'Montreal, Canada', 'ca-west-1': 'Calgary, Canada'
  };
  // Where the three test visitors come from.
  const LINE = { duluth: '198.51.100.24' }, NEW_LINE = '203.0.113.57', AWAY = '192.0.2.77', DESKS = [LINE.duluth, NEW_LINE];
  const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const num = n => Number(n || 0).toLocaleString('en-US');
  const ip = s => s.split('.').reduce((a, b) => a * 256 + Number(b), 0);
  function inside(addr, range) {
    if (String(range).includes(':')) return false;
    const [base, bits] = String(range).split('/'), size = Math.pow(2, 32 - Number(bits == null ? 32 : bits));
    return Math.floor(ip(addr) / size) === Math.floor(ip(base) / size);
  }
  const lets = (door, port, addr) => (door || []).some(r => r.from <= port && port <= r.to && inside(addr, r.who));
  /* One visitor can't stand for everybody, so this adds up every address a door lets in. */
  function everyone(door, port) {
    let next = 0;
    (door || []).filter(r => r.from <= port && port <= r.to && !String(r.who).includes(':')).map(r => {
      const [a, bits] = String(r.who).split('/'), size = Math.pow(2, 32 - Number(bits == null ? 32 : bits)), lo = Math.floor(ip(a) / size) * size;
      return [lo, lo + size];
    }).sort((x, y) => x[0] - y[0]).forEach(([lo, hi]) => { if (lo <= next) next = Math.max(next, hi); });
    return next >= Math.pow(2, 32);
  }
  const only = (range, addr) => { const [a, bits] = String(range).split('/'); return a === addr && (bits == null || bits === '32'); };
  const some = (door, port) => !everyone(door, port) && (door || []).some(r => r.from <= port && port <= r.to && !DESKS.some(a => only(r.who, a)));
  // The files are behind number 445. A booking door that also opens 445 lets people reach them too.
  const filesDoor = o => (o.files_door || []).concat((o.booking_door || []).filter(r => r.from <= 445 && 445 <= r.to));
  const line = o => LINE[o.key] || NEW_LINE;
  /* Who a door lets in: [the words under it, how it's drawn, one word for the note]. "Front desk only" means one address and no others. */
  function whoText(o, door, port) {
    if (everyone(door, port)) return ['Open to everyone', 'all', 'everyone'];
    if (port === 443 && some(door, port)) return ['Open to only some people', 'desk', 'some people'];
    const list = door || [], more = list.some(r => !only(r.who, line(o)));
    if (lets(door, port, line(o))) return more ? ['Open to the front desk and others', 'all', 'too many'] : ['Open to the front desk only', 'desk', 'front desk'];
    return list.length ? ['Open to the wrong address', 'none', 'wrong address'] : ['Closed to everyone', 'none', 'closed'];
  }
  /* A stranger gets in if the files door lets in any address that isn't one of our front desks. */
  const stranger = door => (door || []).some(r => !DESKS.some(a => only(r.who, a)));
  function tryDoors(o) {
    return [
      { who: 'A patient', wants: 'books a visit', in: everyone(o.booking_door, 443), some: some(o.booking_door, 443), should: true },
      { who: 'The front desk', wants: 'opens patient files', in: lets(filesDoor(o), 445, line(o)), should: true },
      { who: 'A stranger', wants: 'tries the patient files', in: stranger(filesDoor(o)), should: false }
    ];
  }

  const person = (kind) => {
    const c = { patient: ['#e7a15b', '#3c7fb8'], desk: ['#a86b43', '#2f8f78'], stranger: ['#8a93a0', '#4b5360'] }[kind];
    return `<svg class="dk-person" viewBox="0 0 60 84" aria-hidden="true"><path d="M10 82c0-22 8-34 20-34s20 12 20 34z" fill="${c[1]}"/><circle cx="30" cy="28" r="15" fill="${c[0]}"/>${kind === 'stranger' ? '<path d="M12 34c-2-20 8-28 18-28s20 8 18 28c-4-10-10-13-18-13s-14 3-18 13z" fill="#333a45"/>' : kind === 'desk' ? '<path d="M14 26c0-12 7-17 16-17s16 5 16 17c-6-5-10-7-16-7s-10 2-16 7z" fill="#3a2418"/><path d="M22 52l8 10 8-10" fill="none" stroke="#e9f5ef" stroke-width="3"/>' : '<path d="M14 24c2-10 8-15 16-15s14 5 16 15c-8-3-24-3-32 0z" fill="#7b3f1d"/><rect x="40" y="52" width="10" height="20" rx="4" fill="#d1344b"/>'}</svg>`;
  };

  // kind: 'all' (wide open), 'desk' (closed, with a lock that knows one address) or 'none' (shut)
  function doorSvg(kind, label) {
    const open = '<path d="M13 13l34 12v95l-34 0z" fill="#2f8f78"/><circle cx="41" cy="72" r="3.4" fill="#f3d27a"/>';
    const shut = '<rect x="13" y="13" width="64" height="107" fill="#2f8f78"/><rect x="22" y="23" width="46" height="26" rx="3" fill="#bfe3d3"/>';
    const lock = '<path d="M36 74v-8a9 9 0 0 1 18 0v8" fill="none" stroke="#17324d" stroke-width="5"/><rect x="29" y="73" width="32" height="25" rx="4" fill="#f3c65b" stroke="#17324d" stroke-width="3"/><circle cx="45" cy="83" r="3.4" fill="#17324d"/><path d="M45 84v7" stroke="#17324d" stroke-width="3"/>';
    const cross = '<path d="M30 68l30 30M60 68l-30 30" stroke="#17324d" stroke-width="6"/>';
    return `<svg class="dk-doorpic" viewBox="0 0 90 120" role="img" aria-label="${label}"><rect x="6" y="6" width="78" height="114" rx="6" fill="#17324d"/><rect x="13" y="13" width="64" height="107" fill="#fff6d8"/>${kind === 'all' ? open : shut + (kind === 'desk' ? lock : cross)}</svg>`;
  }

  function drawer(o) {
    const n = o.files || 0, tabs = Math.min(18, Math.ceil(n / 70)), lost = (o.events || []).filter(e => e.kind === 'lost').pop();
    let t = '';
    for (let i = 0; i < tabs; i++) t += `<path d="M${16 + i * 11.6} ${44 - (i % 3) * 5}h9l2 4v34h-11z" fill="${['#fff', '#fdf3d0', '#e4f1fb'][i % 3]}" stroke="#17324d" stroke-width="1.4"/>`;
    const lock = (o.locks || []).includes('patient_drive') ? '<g transform="translate(182 72)"><path d="M10 18v-7a9 9 0 0 1 18 0v7" fill="none" stroke="#17324d" stroke-width="5"/><rect x="3" y="17" width="32" height="25" rx="4" fill="#fffaf0" stroke="#17324d" stroke-width="3"/><circle cx="19" cy="27" r="3.4" fill="#17324d"/><path d="M19 28v7" stroke="#17324d" stroke-width="3"/></g>' : '';
    return `<div class="dk-drive ${n ? '' : 'dk-empty'}">
      <svg viewBox="0 0 240 124" aria-hidden="true"><rect x="4" y="60" width="232" height="60" rx="7" fill="#b98b3e"/>${t}<rect x="4" y="68" width="232" height="52" rx="7" fill="#d9aa57"/><rect x="92" y="84" width="56" height="20" rx="4" fill="#fffaf0" stroke="#8a6526"/><circle cx="120" cy="113" r="3" fill="#8a6526"/>${lock}</svg>
      <b class="dk-count">${num(n)}</b><span>patient files on ${lock ? 'a locked drive' : 'the drive'}</span>
      ${o.cable == null ? '' : `<span class="dk-cable${o.cable ? '' : ' dk-out'}">${o.cable ? 'Plugged into the server' : 'Not plugged into a server'}</span>`}
      ${!n && lost && lost.files ? `<em class="dk-bad">This is a new, empty drive. The old one had ${num(lost.files)} files.</em>` : ''}
    </div>`;
  }

  function office(o, ui) {
    const b = whoText(o, o.booking_door, 443), f = whoText(o, filesDoor(o), 445), tried = ui.tried === o.key;
    const copy = o.copy || {}, canBack = copy.files && o.files < copy.files;
    const staff = (o.staff || []).map(s => `<li>${esc(s)}</li>`).join('') || '<li class="dk-none">nobody</li>';
    return `<article class="dk-office" data-office="${esc(o.key)}">
      <header class="dk-sign"><span>${esc(o.sign || o.key)}</span></header>
      <div class="dk-roof"></div>
      <div class="dk-rooms">
        <section class="dk-door dk-${b[1]}">${doorSvg(b[1], b[0])}<h4>Booking door</h4><p>${b[0]}</p></section>
        <section class="dk-server"><h4>Server</h4>${o.server ? `<div class="dk-rack"><i></i><i></i><i></i></div><p>Can open the files:</p><ul>${staff}</ul>` : '<p class="dk-none">No server yet</p>'}</section>
        ${o.drive ? drawer(o) : '<div class="dk-drive dk-empty"><b class="dk-count">0</b><span>no drive yet</span></div>'}
        <section class="dk-door dk-${f[1]}">${doorSvg(f[1], f[0])}<h4>Files door</h4><p>${f[0]}</p></section>
      </div>
      <footer class="dk-foot">
        <div><small>Server and patient files</small><b>${esc(PLACE[o.place] || o.place)}</b></div>
        <div><small>Night copies</small><b>${o.copies_place ? esc(PLACE[o.copies_place] || o.copies_place) : 'none'}</b>${copy.files ? `<span>${num(copy.files)} files, ${esc(copy.when)}</span>` : ''}</div>
        <div><small>Private network</small><b class="dk-mono">${esc(o.network || 'none')}</b></div>
      </footer>
      <div class="dk-acts">
        <button data-act="try" data-office="${esc(o.key)}">Try the doors</button>
        ${canBack ? `<button class="dk-hot" data-act="back" data-office="${esc(o.key)}">Bring back ${esc(copy.when === 'last night' ? 'last night' : 'Monday night')}'s copy</button>` : ''}
      </div>
      ${tried ? `<ol class="dk-tries">${tryDoors(o).map((t, i) => `<li class="${t.in === t.should ? 'dk-good' : 'dk-wrong'}">${person(['patient', 'desk', 'stranger'][i])}<div><b>${t.who}</b><span>${t.wants}</span></div><strong>${t.in ? 'Got in' : t.some ? 'Only some get in' : 'Kept out'}</strong></li>`).join('')}</ol>` : ''}
    </article>`;
  }

  const TULIP = ['#d1344b', '#e79b1f', '#c45ba0', '#f0c93d', '#e8775d', '#8a5cc2'];
  function tulip(i) {
    const c = TULIP[(i * 5 + (i >> 2)) % 6];
    return `<svg viewBox="0 0 40 48" aria-hidden="true"><rect width="40" height="48" rx="3" fill="${['#e4f1fb', '#eaf6ee', '#fff4dc'][i % 3]}"/><path d="M20 26v18M20 40c-6-1-9-5-9-10 5 1 9 4 9 10zM20 38c5-1 8-4 8-9-5 1-8 4-8 9z" stroke="#2f8f5b" stroke-width="2" fill="#5fb37f"/><path d="M11 10c3 1 4 3 5 5 0-4 2-7 4-9 2 2 4 5 4 9 1-2 2-4 5-5 1 9-2 17-9 17s-10-8-9-17z" fill="${c}"/></svg>`;
  }
  function shop(s) {
    if (!s) return '';
    const open = lets(s.door, 443, AWAY), n = s.photos;
    return `<article class="dk-office dk-shop">
      <header class="dk-sign dk-pink"><span>${esc(s.sign || 'Two Tulips')}</span></header><div class="dk-awning"></div>
      <div class="dk-shopin"><section class="dk-door dk-${open ? 'all' : 'none'}">${doorSvg(open ? 'all' : 'none', 'Website door')}<h4>Website door</h4><p>${open ? 'Open to everyone' : 'Closed to everyone'}</p></section>
      <section class="dk-photos"><h4>${n == null ? 'No photo storage yet' : `${n} flower photos`}</h4><div>${n ? Array.from({ length: n }, (_, i) => tulip(i)).join('') : '<p class="dk-bad">The photo wall is empty.</p>'}</div><small class="dk-mono">${esc(s.bucket || '')}</small></section></div>
    </article>`;
  }

  /* ---------- papers ---------- */
  const PAPERS = {
    promise: ['Our promise', `<p class="dk-lead">Printed on the form every new Canadian patient signs:</p><blockquote>Your files, and every copy of them, stay in Canada.</blockquote><p>Two rules for every office, in any country:</p><ul><li>The night copies live in a different city than the files. A flood in one city can't reach both.</li><li>No two offices use the same private network numbers, because next year the offices' computers will talk to each other.</li></ul>`],
    form: ['New office form', `<p class="dk-lead">Filled in by Dr. Tate. The office opens in one week.</p><dl><dt>City</dt><dd>Winnipeg, Canada</dd><dt>Sign</dt><dd>Teacup Dental Winnipeg</dd><dt>The office's internet address</dt><dd class="dk-mono">203.0.113.57</dd><dt>Staff who open patient files</dt><dd>mika, sol</dd><dt>Private network</dt><dd>You choose. It looks like <span class="dk-mono">10.x.0.0/16</span>, and x can be any number from 0 to 255</dd><dt>Where the files live</dt><dd>You choose</dd><dt>Where the night copies live</dt><dd>You choose</dd></dl>`],
    prices: ['Places and prices', `<p class="dk-lead">Amazon's prices in US dollars, checked December 24, 2026. Prices change, so use these numbers for this job. One office uses all three lines.</p><table><thead><tr><th></th><th>Ohio, USA<small class="dk-mono">us-east-2</small></th><th>Montreal, Canada<small class="dk-mono">ca-central-1</small></th><th>Calgary, Canada<small class="dk-mono">ca-west-1</small></th></tr></thead><tbody><tr><td>Server, all month</td><td>$30.37</td><td>$33.87</td><td>$33.87</td></tr><tr><td>Drive, 500 GB</td><td>$40.00</td><td>$44.00</td><td>$44.00</td></tr><tr><td>Night copies, 500 GB</td><td>$11.50</td><td>$12.50</td><td>$12.50</td></tr><tr><td>Distance to the Winnipeg office</td><td>1,500 km</td><td>1,820 km</td><td>1,200 km</td></tr></tbody></table><p>The distances are close, not exact. A place that's closer may open an X-ray a little faster.</p>`]
  };

  /* ---------- hints ---------- */
  /* Each job has a few hints, and the student opens them one at a time. The last one is the start of a line with the answer left out. */
  const HINTS = [
    { id: 'words', title: 'The terminal says something odd', when: () => true, button: 'Show what it means', steps: [
      '<dl><dt>8 to add, when the video says 3</dt><dd>You\'re in the main folder. Type <code>cd flower-shop</code>, and run the plan again. The words before the dollar sign always tell you which folder you\'re in. To get back out, type <code>cd ..</code></dd><dt>No such file or directory</dt><dd>You\'re already in that folder, or a letter is different. Check the words before the dollar sign.</dd><dt>A red box that says Error</dt><dd>It names a file and a line. Go to that line, and look at the line above it too. If there are a few red boxes, start with the first one. Most of the time, a quote, a comma or a bracket is missing.</dd><dt>Apply cancelled</dt><dd>Terraform only takes the whole word yes. Nothing changed. Run <code>terraform apply</code> again.</dd><dt>A line that only shows &gt;</dt><dd>You opened a quote and didn\'t close it. Hold Control, press C, and type the command again.</dd><dt>A branch named … already exists</dt><dd>You made it already. Go to it with <code>git switch</code> and its name, and leave out the -c.</dd><dt>Nothing to commit, working tree clean</dt><dd>Git sees no new edits. If you already committed this change, go on to <code>git push</code>. If you didn\'t, check that you\'re on the right branch. Its name is in the brackets before the dollar sign.</dd><dt>No changes added to commit</dt><dd>Git sees your edit, but it isn\'t added yet. Type this mission\'s whole <code>git add</code> line, and then commit again.</dd><dt>Your local changes would be overwritten</dt><dd>Git is keeping your edits safe. Add and commit them first, and then switch.</dd><dt>Already up to date</dt><dd>If you just merged, look at your pull request. It should say Merged. Then type <code>git pull</code> again.</dd></dl>'] },
    { id: 'door', title: 'The open door', when: w => (w.offices || []).some(o => o.key === 'duluth'), steps: [
      'Each door has a line called <code>description</code>. It says who uses that door. Which of those people come from anywhere, and which ones sit in one office?',
      'Look at the line called <code>tags</code> in the same block. It takes the sign from the list in part 1. The office\'s own internet address is in that list too. What is it called there?',
      'The start of the line. The blank is one word from the list in part 1, with no quotes:<pre>cidr_blocks = [each.value.__________]</pre>'] },
    { id: 'office', title: 'The new office', when: w => firstMessages(w).length > 1, steps: [
      'Copy from the word <code>duluth</code> down to the curly bracket that closes it. Paste the copy right under that bracket. The last two brackets of the list stay below it.',
      'Take the price list one place at a time. Does the promise allow it? Then read the rule about floods, and see what that says about your second place.',
      'Two values trip people up. The address needs the same ending as Duluth\'s. And the network needs a number that no other office has.',
      'The start of your three lines for Kofi:<pre>Monthly cost: $____ (server + drive + night copies)\nTurned down: ____\nWhy: we ____, so ____</pre>'] },
    { id: 'drive', title: 'The drive\'s line', when: w => lastJob(w), steps: [
      'Read the drive\'s line out loud: my zone is whatever the server\'s zone is. While the server gets replaced, nobody knows that yet. So the drive has to ask something that isn\'t being replaced.',
      'Search office.tf for <code>availability_zone</code>. The drive isn\'t the only block that has one.',
      'The start of the line. Fill it in like the <code>vpc_id</code> line: the kind of block, a dot, its name:<pre>availability_zone = __________.__________[each.key].availability_zone</pre>'] },
    { id: 'lock', title: 'The lock and the list', when: w => lastJob(w), steps: [
      'Take one part at a time, and say it\'s gone. Could Terraform build the same thing again from the file? For which part is something missing that the file doesn\'t have?',
      'The three lines go inside that part\'s block, before its last curly bracket, the same way you did it at the flower shop.',
      'For the list, copy the two names in quotes at the start of the block. Leave out the quotes, and put a dot between them, like the example in the file.'] }
  ];
  const hints = w => HINTS.filter(h => h.when(w));
  function hintPage(w, ui) {
    const open = ui.hints || {};
    return `<div class="dk-hints"><p class="dk-lead">Open one, try it, and come back if you want the next one. Nobody sees how many you open.</p>${hints(w).reverse().map(h => {
      const n = Math.min(open[h.id] || 0, h.steps.length);
      return `<article class="dk-hint"><h2>${h.title}</h2>${n ? (h.button ? h.steps[0] : `<ol>${h.steps.slice(0, n).map(t => `<li>${t}</li>`).join('')}</ol>`) : ''}${n < h.steps.length ? `<button data-act="hint" data-hint="${h.id}">${h.button || `${n ? 'Show the next hint' : 'Show a hint'} (${n + 1} of ${h.steps.length})`}</button>` : ''}</article>`;
    }).join('')}</div>`;
  }

  /* ---------- note ---------- */
  const JARGON = ['terraform', 'user_data', 'user data', 'availability zone', 'prevent_destroy', 'instance', 'bucket', 'ebs', 'pull request', 'repo', 'repository', 'github', 'aws', 'moto', 'codespace', 'cidr', 'subnet', 'vpc', 'git', 'commit', 'merge', 'provision', 'config', 'resource', 's3'];
  const jargon = t => JARGON.filter(w => new RegExp('(^|[^a-z_0-9])' + w.replace(/ /g, '\\s+') + 's?([^a-z_0-9]|$)', 'i').test(t || ''));

  /* The note comes with the last job: on its own branch, or once Theo or a lock is in the file. */
  const lastJob = w => !!w.tonight || (w.offices || []).some(o => (o.staff || []).includes('theo') || (o.locks || []).length);

  /* Can the note be saved yet, and under what name? Any alphabet is a name. The file name uses plain letters, so it opens everywhere. */
  function noteFile(ui) {
    const letters = s => (String(s || '').match(/\p{L}/gu) || []).length;
    if (letters(ui.note) < 40) return { missing: 'Write your note first. Dr. Tate needs all four things.' };
    if (!letters(ui.first) || !letters(ui.last)) return { missing: 'Type your first and last name first.' };
    const plain = s => String(s).trim().toLowerCase().normalize('NFD').replace(/[^a-z0-9]+/g, '');
    const parts = [plain(ui.first), plain(ui.last)];
    return { name: (parts.every(Boolean) ? parts.join('_') : 'my') + '_note.png' };
  }

  function tabs(w, ui) {
    const unread = (w.messages || []).length > (ui.read || 0);
    return [['street', 'Offices'], ['messages', 'Messages'], ['papers', 'Papers'], ...(hints(w).length ? [['hints', 'Hints']] : []), ...(lastJob(w) ? [['note', 'Note to Dr. Tate']] : [])]
      .map(([k, l]) => `<button role="tab" data-act="tab" data-tab="${k}" aria-selected="${ui.tab === k}">${l}${k === 'messages' && unread ? '<i class="dk-dot"></i>' : ''}</button>`).join('');
  }
  const firstMessages = w => {
    const m = [{ from: 'Kofi', role: 'senior cloud engineer', when: 'Your first day', text: 'Welcome to Teacup Dental! We\'re moving all our offices into one file, office.tf, and Duluth goes first. One part of the file is open to strangers. Find it and close it before the real patient files move in, and send me a pull request. Patients still have to be able to book.' }];
    const d = (w.offices || []).find(o => o.key === 'duluth');
    if (d && d.files_door && !lets(d.files_door, 445, AWAY)) m.push({ from: 'Dr. Tate', role: 'owns Teacup Dental', when: 'Your second day', text: 'We open in Winnipeg, Canada, in one week! The new office form is in Papers, with our promise to patients and the price list. Please add the office. You decide where its patient files live.' });
    return m;
  };
  /* The student writes back to Dr. Tate about the sign. She answers what's true at the office. */
  const BACK = { true: 'I can see it from across the street. Thank you!', false: "Okay, we'll wait. Tell me why when you can." };
  function answers(w, m, ui) {
    if (m.from !== 'Dr. Tate' || !/^Tuesday/.test(m.when)) return '';
    const sent = w.answers || [];
    return sent.map(a => `<div class="dk-talk"><p class="dk-me">${esc(a.text)}</p><p class="dk-them">${BACK[!!a.up]}</p></div>`).join('')
      + (sent.length < 6 ? `<div class="dk-answer"><input id="dk-reply" maxlength="300" placeholder="Write back to Dr. Tate" aria-label="Write back to Dr. Tate" value="${esc(ui.reply)}" autocomplete="off"><button data-act="answer">Send</button></div>` : '');
  }
  function body(w, ui) {
    if (ui.tab === 'messages') {
      const all = [...(w.messages || []).slice().reverse(), ...firstMessages(w).reverse()];
      const ready = w.day === 1 && (w.offices || []).length > 1;
      return `<div class="dk-msgs">${ready ? `<div class="dk-next"><p><b>The Winnipeg office is built.</b> A week goes by.</p><button class="dk-hot" data-act="tuesday">Start Tuesday</button></div>` : ''}${all.map(m => `<article class="dk-msg"><i class="dk-face dk-${m.from.toLowerCase().replace(/[^a-z]/g, '')}">${esc(m.from.replace('Dr. ', '')[0])}</i><div><header><b>${esc(m.from)}</b><span>${esc(m.role)}</span><time>${esc(m.when)}</time></header><p>${esc(m.text)}</p>${answers(w, m, ui)}</div></article>`).join('')}</div>`;
    }
    if (ui.tab === 'papers') {
      const p = PAPERS[ui.paper || 'promise'];
      return `<div class="dk-papers"><nav>${Object.keys(PAPERS).map(k => `<button data-act="paper" data-paper="${k}" aria-pressed="${(ui.paper || 'promise') === k}">${PAPERS[k][0]}</button>`).join('')}</nav><article class="dk-paper"><h2>${p[0]}</h2>${p[1]}</article></div>`;
    }
    if (ui.tab === 'hints' && hints(w).length) return hintPage(w, ui);
    if (ui.tab === 'note' && lastJob(w)) {
      const t = ui.note || '', bad = jargon(t);
      return `<div class="dk-note"><section><h2>Your note to Dr. Tate</h2><p>She runs the whole group and has never seen a file like yours. Tell her four things:</p><ol><li>What happened, or what almost happened. Give her two numbers: how many patient files there were that morning, and how many there are now</li><li>Why it happened</li><li>What you changed so it can't happen again</li><li>What Ruth and the other managers should do when they need something: who to message, and how soon they'll get an answer</li></ol><textarea id="dk-text" maxlength="900" placeholder="Dear Dr. Tate," spellcheck="true">${esc(t)}</textarea><p class="dk-words" id="dk-words">${bad.length ? `Dr. Tate won't know ${bad.length > 1 ? 'these words' : 'this word'}: <b>${bad.map(esc).join(', ')}</b>` : t.length ? `${900 - t.length} letters left on the page.` : ''}</p><div class="dk-name"><label>First name<input id="dk-first" value="${esc(ui.first)}" autocomplete="off"></label><label>Last name<input id="dk-last" value="${esc(ui.last)}" autocomplete="off"></label><button class="dk-hot" data-act="save">Save my note</button></div><p class="dk-saved" id="dk-saved">${esc(ui.saved || '')}</p></section><canvas id="dk-canvas" width="1240" height="1600" aria-label="Your one-page note"></canvas></div>`;
    }
    const has = (w.offices || []).length || w.shop, again = /^Rebuild/.test(w.busy || ''), stopped = w.state === 'down' || w.trouble && w.state === 'up';
    if (!has) return `<div class="dk-blank"><h2>${w.state === 'away' ? 'Your codespace is asleep' : stopped ? 'The rebuild stopped' : w.state === 'up' ? 'Nothing is built yet' : again ? 'Your practice cloud is being built again' : 'Getting the practice cloud ready'}</h2><p>${w.state === 'away' ? 'Open it again on GitHub, and this page comes back.' : stopped ? 'Click Rebuild two times. No patient files are lost.' : w.state === 'up' ? 'When you apply a file, what it builds shows up here.' : again ? 'This takes about three minutes. Your files are safe.' : 'This takes about a minute.'}</p></div>`;
    const n = (w.offices || []).length + (w.shop ? 1 : 0);
    return `<div class="dk-street${n === 1 ? ' dk-one' : ''}">${(w.offices || []).map(o => office(o, ui)).join('')}${shop(w.shop)}</div>`;
  }

  function view(w, ui) {
    ui = Object.assign({ tab: 'street' }, ui);
    const st = { up: w.trouble ? ['The rebuild stopped. Click Rebuild two times', 'off'] : ['The practice cloud is running', 'ok'], building: [w.busy || 'Building', 'busy'], down: ['The practice cloud is off. Click Rebuild two times', 'off'], away: ['Your codespace is asleep. Open it again', 'off'], starting: ['Starting', 'busy'] }[w.state] || ['', 'off'];
    return `<div class="dk"><header class="dk-top"><h1><svg viewBox="0 0 48 44" aria-hidden="true"><path d="M6 10h28v14c0 9-6 15-14 15S6 33 6 24z" fill="#fff" stroke="#17324d" stroke-width="3"/><path d="M34 14h4c5 0 5 11-1 12h-4" fill="none" stroke="#17324d" stroke-width="3"/><path d="M14 4c-2 2 2 3 0 5M22 3c-2 2 2 3 0 5" stroke="#2f8f78" stroke-width="2.4" fill="none"/></svg>Teacup Dental<small>The Desk</small></h1><nav role="tablist">${tabs(w, ui)}</nav><div class="dk-state dk-${st[1]}"><i></i><span>${w.working ? 'Terraform is working' : esc(st[0])}</span></div><button class="dk-rebuild" data-act="rebuild" ${w.state === 'building' ? 'disabled' : ''}>${ui.sure ? 'Click again to rebuild' : 'Rebuild'}</button></header><main>${body(w, ui)}</main></div>`;
  }
  root.DK = { view, lets, tryDoors, jargon, PLACE, num, whoText, lastJob, noteFile };
  if (typeof module !== 'undefined') module.exports = root.DK;
})(typeof window !== 'undefined' ? window : globalThis);
