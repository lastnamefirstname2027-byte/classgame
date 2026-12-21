(() => {
/* Lucide icons
ISC License

Copyright (c) 2026 Lucide Icons and Contributors

Permission to use, copy, modify, and/or distribute this software for any
purpose with or without fee is hereby granted, provided that the above
copyright notice and this permission notice appear in all copies.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.

---

The following Lucide icons are derived from the Feather project:

airplay, alert-circle, alert-octagon, alert-triangle, aperture, arrow-down-circle, arrow-down-left, arrow-down-right, arrow-down, arrow-left-circle, arrow-left, arrow-right-circle, arrow-right, arrow-up-circle, arrow-up-left, arrow-up-right, arrow-up, at-sign, calendar, cast, check, chevron-down, chevron-left, chevron-right, chevron-up, chevrons-down, chevrons-left, chevrons-right, chevrons-up, circle, clipboard, clock, code, columns, command, compass, corner-down-left, corner-down-right, corner-left-down, corner-left-up, corner-right-down, corner-right-up, corner-up-left, corner-up-right, crosshair, database, divide-circle, divide-square, dollar-sign, download, external-link, feather, frown, hash, headphones, help-circle, info, italic, key, layout, life-buoy, link-2, link, loader, lock, log-in, log-out, maximize, meh, minimize, minimize-2, minus-circle, minus-square, minus, monitor, moon, more-horizontal, more-vertical, move, music, navigation-2, navigation, octagon, pause-circle, percent, plus-circle, plus-square, plus, power, radio, rss, search, server, share, shopping-bag, sidebar, smartphone, smile, square, table-2, tablet, target, terminal, trash-2, trash, triangle, tv, type, upload, x-circle, x-octagon, x-square, x, zoom-in, zoom-out

The MIT License (MIT) (for the icons listed above)

Copyright (c) 2013-present Cole Bemis

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE. */
const paths = {
  "Sun": "<circle cx=\"12\" cy=\"12\" r=\"4\"/><path d=\"M12 2v2\"/><path d=\"M12 20v2\"/><path d=\"m4.93 4.93 1.41 1.41\"/><path d=\"m17.66 17.66 1.41 1.41\"/><path d=\"M2 12h2\"/><path d=\"M20 12h2\"/><path d=\"m6.34 17.66-1.41 1.41\"/><path d=\"m19.07 4.93-1.41 1.41\"/>",
  "Moon": "<path d=\"M20.985 12.486a9 9 0 1 1-9.473-9.472c.405-.022.617.46.402.803a6 6 0 0 0 8.268 8.268c.344-.215.825-.004.803.401\"/>",
  "Gamepad2": "<line x1=\"6\" x2=\"10\" y1=\"11\" y2=\"11\"/><line x1=\"8\" x2=\"8\" y1=\"9\" y2=\"13\"/><line x1=\"15\" x2=\"15.01\" y1=\"12\" y2=\"12\"/><line x1=\"18\" x2=\"18.01\" y1=\"10\" y2=\"10\"/><path d=\"M17.32 5H6.68a4 4 0 0 0-3.978 3.59l-.017.152C2.604 9.416 2 14.456 2 16a3 3 0 0 0 3 3c1 0 1.5-.5 2-1l1.414-1.414A2 2 0 0 1 9.828 16h4.344a2 2 0 0 1 1.414.586L17 18c.5.5 1 1 2 1a3 3 0 0 0 3-3c0-1.545-.604-6.584-.685-7.258q-.01-.075-.017-.151A4 4 0 0 0 17.32 5\"/>",
  "ArrowRight": "<path d=\"M5 12h14\"/><path d=\"m12 5 7 7-7 7\"/>",
  "Menu": "<path d=\"M4 5h16\"/><path d=\"M4 12h16\"/><path d=\"M4 19h16\"/>",
  "X": "<path d=\"M18 6 6 18\"/><path d=\"m6 6 12 12\"/>",
  "Copy": "<rect width=\"14\" height=\"14\" x=\"8\" y=\"8\" rx=\"2\" ry=\"2\"/><path d=\"M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2\"/>",
  "LayoutGrid": "<rect width=\"7\" height=\"7\" x=\"3\" y=\"3\" rx=\"1\"/><rect width=\"7\" height=\"7\" x=\"14\" y=\"3\" rx=\"1\"/><rect width=\"7\" height=\"7\" x=\"14\" y=\"14\" rx=\"1\"/><rect width=\"7\" height=\"7\" x=\"3\" y=\"14\" rx=\"1\"/>",
  "Keyboard": "<path d=\"M10 8h.01\"/><path d=\"M12 12h.01\"/><path d=\"M14 8h.01\"/><path d=\"M16 12h.01\"/><path d=\"M18 8h.01\"/><path d=\"M6 8h.01\"/><path d=\"M7 16h10\"/><path d=\"M8 12h.01\"/><rect width=\"20\" height=\"16\" x=\"2\" y=\"4\" rx=\"2\"/>",
  "Check": "<path d=\"M20 6 9 17l-5-5\"/>"
};
const icon = name => '<svg aria-hidden="true" width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'+paths[name]+'</svg>';
const page = document.body.dataset.lab;
const hub = page === 'hub';
const games = {
  deathrace: ['Death Race', [['Drive','WASD / Arrows'],['Nitro','Space'],['Weapon','E'],['Ability','Q'],['Reset','R']]],
  carball: ['Car Soccer', [['Accelerate','W / ↑'],['Brake or reverse','S / ↓'],['Steer','A D / ← →'],['Boost','Space'],['Chat','Enter']]],
  rumble: ['Rooftop Rumble', [['Aim','Mouse, or ↑ ↓ / W S'],['Charge and throw','Hold and let go (mouse or Space)'],['Power-ups','1–5'],['Taunt','T']]],
  tanks: ['Tank Arena', [['Move','WASD'],['Aim','Mouse'],['Fire','Space'],['Auto-fire','E'],['Ability','Q'],['Upgrade','1–8'],['Evolution','C'],['Chat','Enter'],['Quick messages','V'],['Reactions','Shift + 1–6'],['Scoreboard','Tab'],['Volunteer','J']]]
};
const byId = id => document.getElementById(id);
const active = () => page === 'deathrace' ? !byId('world').hidden :
  page === 'carball' ? !byId('game').hidden : !hub && byId('menu').hidden;
const modal = document.createElement('dialog');
modal.id = 'lab-dialog';
modal.setAttribute('aria-labelledby','lab-title');
document.body.append(modal);
function display(title, content) {
  modal.innerHTML = '<div class="lab-title"><h2 id="lab-title">'+title+'</h2><button autofocus aria-label="Close">'+icon('X')+'</button></div>'+content;
  modal.querySelector('button').onclick = () => modal.close();
  if (active()) window.dispatchEvent(new Event('blur'));
  modal.showModal();
}
function guide(key) {
  return '<dl>'+games[key][1].concat([['Menu','Esc']]).map(([action,key])=>'<dt>'+action+'</dt><dd>'+key+'</dd>').join('')+'</dl>';
}
function openMenu() {
  if (hub) {
    display('Controls',Object.keys(games).map((key,i)=>'<details name="guides" '+(i?'':'open')+'><summary>'+games[key][0]+'</summary>'+guide(key)+'</details>').join(''));
    return;
  }
  const playing = active();
  display(games[page][0], (playing?'<p>Live play continues while this menu is open.</p>':'')+
    '<button class="lab-primary" id="lab-back">'+(playing?'Resume game':'Back')+'</button>'+
    '<details><summary>Controls</summary>'+guide(page)+'</details>'+
    (page==='deathrace'?'<button id="lab-audio">Sound &amp; settings</button>':'')+
    (page==='carball'&&byId('menu').hidden?'<button id="lab-exit">Leave '+(playing?'match':'lobby')+'</button>':'')+
    '<h3>'+(playing?'Leave game':'Switch games')+'</h3>'+
    Object.keys(games).filter(k=>k!==page).map(k=>'<a href="/'+k+'">'+games[k][0]+icon('ArrowRight')+'</a>').join('')+
    '<a href="/">All games'+icon('LayoutGrid')+'</a>');
  byId('lab-back').onclick = () => modal.close();
  if (byId('lab-exit')) byId('lab-exit').onclick = () => {modal.close();byId('leave').click()};
  if (byId('lab-audio')) byId('lab-audio').onclick = () => {modal.close();byId('settings').click()};
}
if (!hub) {
  if (page==='deathrace') byId('menu').onclick = openMenu;
  document.querySelector('.lab-slot').innerHTML = '<a href="/">'+icon('LayoutGrid')+'All games</a><button class="lab-trigger">'+icon('Menu')+'Menu</button>';
  modal.addEventListener('close',()=>{
    if (active() && document.activeElement.matches('.lab-trigger')) document.activeElement.blur();
  });
  window.addEventListener('keydown', e => {
    if (modal.open) {e.stopImmediatePropagation();return}
    if (e.key !== 'Escape' || e.target.matches('input,select,textarea') || document.querySelector('dialog[open]')) return;
    e.stopImmediatePropagation();
    e.preventDefault();
    if (!e.repeat) openMenu();
  },true);
} else {
  document.querySelectorAll('[data-icon]').forEach(el=>el.outerHTML=icon(el.dataset.icon));
  document.querySelectorAll('.btn-go').forEach(el=>el.insertAdjacentHTML('beforeend',icon('ArrowRight')));
  const theme = byId('theme'), root = document.documentElement;
  function label() {
    const light = root.dataset.theme==='dusk';
    theme.title = light?'Use dark theme':'Use light theme';
    theme.setAttribute('aria-label',theme.title);
    theme.innerHTML = icon(light?'Moon':'Sun');
  }
  theme.onclick = () => {
    root.dataset.theme = root.dataset.theme==='dusk'?'dark':'dusk';
    try {localStorage.theme = root.dataset.theme} catch {}
    label();
  };
  label();
  byId('share').onclick = async () => {
    display('Invite friends','<p>Open this link on another device on the same network, then choose the same game.</p><input aria-label="Hub link" readonly><button class="lab-primary" id="lab-copy" disabled>'+icon('Copy')+' Copy link</button><p role="status"></p>');
    const field = modal.querySelector('input'), copy = byId('lab-copy'), status = modal.querySelector('[role=status]');
    const url = new URL('/', location.href);
    if (['localhost','127.0.0.1','[::1]','0.0.0.0'].includes(url.hostname)) {
      let host;
      try {host=(await (await fetch('/api/join')).json()).host} catch {}
      if (!host || host==='127.0.0.1') {
        field.hidden = copy.hidden = true;
        status.textContent='Open the hub using this computer’s LAN address instead of localhost to share it.';
        return;
      }
      url.hostname=host;
    }
    field.value=url.href;
    copy.disabled=false;
    field.onclick=()=>field.select();
    copy.onclick=async()=>{
      field.select();
      try {await navigator.clipboard.writeText(field.value)}
      catch {
        if (!document.execCommand('copy')) {status.textContent='Press Ctrl+C to copy the selected link.';return}
      }
      copy.innerHTML=icon('Check')+' Copied';
    };
  };
}
document.querySelectorAll('.lab-trigger').forEach(button=>button.onclick=openMenu);
})();
