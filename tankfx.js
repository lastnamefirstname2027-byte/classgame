// Tank Arena client effects. Gameplay decisions stay on the server.
PU.push(
  ["Dragon Breath", "#ff702e", "F"],
  ["Lightning", "#ffe359", "Z"],
  ["Magnet", "#fc6090", "U"],
  ["Ghost", "#b79af7", "G"],
  ["Missiles", "#ed422c", "M"],
  ["Gravity", "#b863ff", "V"],
  ["Repair Drone", "#38d982", "+"],
  ["Mirror", "#54c2f9", "II"],
  ["Devastator", "#ff365b", "!"],
  ["Cryo", "#84eafa", "*"],
);
const shots = new Map(),
  marks = [],
  sparks = [],
  numbers = [];
let localAim = 0,
  shake = 0,
  marker = 0,
  warning = 0,
  audio,
  lastTone = 0;
for (const id of ["mute", "lite", "vol"]) {
  const input = $(id),
    key = "tank." + id;
  if (id === "vol") input.value = localStorage[key] ?? 32;
  else input.checked = localStorage[key] === "true";
  input.oninput = () => (localStorage[key] = id === "vol" ? input.value : input.checked);
  input.onchange = () => input.blur();
}
function soundStart() {
  if (!window.AudioContext) return;
  audio ??= new AudioContext();
  audio.resume();
}
function tone(start, end, length = 0.15, wave = "triangle") {
  if (!audio || $("mute").checked || !+$("vol").value) return;
  const t = audio.currentTime;
  if (t - lastTone < 0.04 && length < 0.2) return;
  lastTone = t;
  const o = audio.createOscillator(),
    g = audio.createGain();
  o.type = wave;
  o.frequency.value = start;
  o.frequency.exponentialRampToValueAtTime(end, t + length);
  g.gain.value = +$("vol").value * 0.002;
  g.gain.exponentialRampToValueAtTime(0.00001, t + length);
  o.connect(g).connect(audio.destination);
  o.start();
  o.stop(t + length);
}
function burst(x, y, c, t, n = 8) {
  if ($("lite").checked) return;
  for (let i = 0; i < n && sparks.length < 180; i++) {
    let a = i * 2.4,
      s = 50 + Math.random() * 160;
    sparks.push({
      x,
      y,
      c: i % 3 ? c : "#fff4b8",
      t,
      dx: Math.cos(a) * s,
      dy: Math.sin(a) * s,
      big: n > 12,
    });
  }
}
function combatFrame(m, now) {
  const self = m.me;
  progression(m);
  if (prev) {
    for (const a of m.k) {
      const old = prev.K.get(a[0]);
      if (!old) continue;
      if (a[17] !== old[17]) {
        shots.set(a[0], now);
        if (a[0] === self?.id) tone(130 + 20 * a[5], 36, 0.14, a[5] % 2 ? "square" : "triangle");
      }
      if (a[6] < old[6])
        numbers.push([a[1], a[2], Math.max(1, Math.round(((old[6] - a[6]) * a[18]) / 100)), now]);
      if (!$("lite").checked && m.tick % 5 === 0 && Math.hypot(a[1] - old[1], a[2] - old[2]) > 2)
        marks.push([a[1], a[2], now, Math.atan2(a[2] - old[2], a[1] - old[1])]);
    }
    for (const a of prev.b)
      if (!m.Bm.has(a[0]) && inView(m.v, a[1], a[2])) burst(a[1], a[2], "#ff974e", now, 4);
    for (const a of prev.k)
      if (!m.K.has(a[0]) && m.ev?.some((e) => e[1] === a[7])) {
        burst(a[1], a[2], [colOf(a[10])[0], "#ff6738", "#ac66ff", "#ffd22f"][a[20][2]], now, 30);
        marks.push([a[1], a[2], now, null]);
        tone(155, 18, 0.45, "sawtooth");
      }
    if (me?.alive && self) {
      if (self.cd > me.cd) tone(175, 900, 0.3);
      if (self.hp < me.hp) {
        warning = now + 450;
        shake = now + 85;
        tone(95, 28);
      }
      if (self.confirm > me.confirm) marker = now + 160;
      if (self.nt.length) tone(440, 990, 0.27);
      if (self.lv > me.lv) tone(580, 1420, 0.35);
      if (self.cls !== me.cls) tone(270, 1180, 0.5, "sine");
      if (self.streak > me.streak) tone(820, 1660, 0.28);
    }
  }
  if (m.ann?.some((a) => a[1] === "boss")) tone(68, 184, 0.8, "sawtooth");
  for (const map of [shots, flash]) for (const [id, t] of map) if (now - t > 900) map.delete(id);
  if (marks.length > 210) marks.splice(0, marks.length - 210);
  if (numbers.length > 45) numbers.splice(0, numbers.length - 45);
}
function drawMarks(now) {
  while (marks.length && now - marks[0][2] > 4500) marks.shift();
  for (const [x, y, t, a] of marks) {
    ctx.save();
    ctx.translate(x, y);
    ctx.globalAlpha = 0.6 * (1 - (now - t) / 4500);
    ctx.fillStyle = "#060418";
    if (a === null) {
      ctx.beginPath();
      ctx.arc(0, 0, 38, 0, 7);
      ctx.fill();
    } else {
      ctx.rotate(a);
      for (let d of [-17, 12]) ctx.fillRect(-12, d, 24, 6);
    }
    ctx.restore();
  }
}
function trail(b, p, f, c) {
  const color =
    ["", "#ff9847", "#ae87ff", "#62ff9a"][b[7]] ||
    {
      flame: "#ff7529",
      cryo: "#55faff",
      missile: "#ff4f2d",
      chain: "#ffee70",
      pierce: "#b77bff",
      destroyer: "#ffbc57",
    }[b[6]];
  if (color) {
    c = [color];
    ctx.strokeStyle = color;
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.arc(b[1], b[2], b[3] + 4, 0, 7);
    ctx.stroke();
  }
  const x = lerp(p[1], b[1], f),
    y = lerp(p[2], b[2], f);
  ctx.save();
  ctx.translate(x, y);
  ctx.rotate(Math.atan2(b[2] - p[2], b[1] - p[1]));
  if (b[6] === "missile" || b[6] === "pierce") {
    ctx.fillStyle = b[6] === "pierce" ? "#bc97fc" : "#ff8447";
    ctx.beginPath();
    ctx.moveTo(23, 0);
    ctx.lineTo(-16, -11);
    ctx.lineTo(-8, 0);
    ctx.lineTo(-16, 11);
    ctx.fill();
  }
  if (b[6] === "flame") {
    ctx.fillStyle = "#ff6e2688";
    ctx.beginPath();
    ctx.arc(0, 0, b[3] * 1.6, 0, 7);
    ctx.fill();
  }
  ctx.fillStyle = c[0];
  ctx.globalAlpha = 0.28;
  if (!$("lite").checked) {
    ctx.shadowColor = c[0];
    ctx.shadowBlur = 9;
  }
  ctx.beginPath();
  ctx.moveTo(-b[3] * 5, 0);
  ctx.lineTo(0, -b[3]);
  ctx.lineTo(0, b[3]);
  ctx.fill();
  ctx.restore();
}
function drawImpacts(now) {
  for (let i = sparks.length - 1; i >= 0; i--) {
    let s = sparks[i],
      t = (now - s.t) / 1000;
    if (t > 0.55) {
      sparks.splice(i, 1);
      continue;
    }
    ctx.save();
    ctx.translate(s.x + s.dx * t, s.y + s.dy * t);
    ctx.rotate(t * 12);
    ctx.globalAlpha = 1 - t / 0.55;
    ctx.fillStyle = s.c;
    ctx.fillRect(-3, -2, s.big ? 13 : 7, s.big ? 7 : 3);
    ctx.restore();
  }
  while (numbers.length && now - numbers[0][3] > 620) numbers.shift();
  for (let [x, y, n, t] of numbers)
    text("-" + n, x + 28, y - 32 - (now - t) / 12, 16, "#ffbe69", "left");
  for (let a of cur.k)
    if (a[6] < 28 && !$("lite").checked) {
      ctx.fillStyle = "#88869666";
      for (let i = 0; i < 3; i++) {
        const u = (now / 24 + i * 20) % 60;
        ctx.beginPath();
        ctx.arc(a[1] + Math.sin(u / 10) * 7, a[2] - u, 5 + u / 7, 0, 7);
        ctx.fill();
      }
    }
}
function hull(g, r, ci, col) {
  const size = cfg.spec[ci][2],
    s = Math.min(1.17, size);
  g.save();
  g.scale(r, r);
  for (const d of [-1, 1]) {
    g.fillStyle = "#151627";
    g.fillRect(-1.04, d * s - 0.23, 2, 0.46);
    g.fillStyle = col[1];
    for (let j = -0.95; j < 1; j += 0.34) g.fillRect(j, d * s - 0.17, 0.19, 0.34);
  }
  g.fillStyle = col[1];
  g.beginPath();
  const sides = ci === 0 ? 8 : 4 + (ci % 5);
  for (let i = 0; i < sides; i++) {
    const a = (i * 2 * Math.PI) / sides;
    g.lineTo(Math.cos(a) * 1.42, Math.sin(a) * 1.22);
  }
  g.fill();
  g.fillStyle = "#ffe685";
  g.fillRect(-1.14, -0.35, 0.16, 0.7);
  g.restore();
}
function zones(now) {
  for (const [k, x, y] of cur.haz) {
    if (k === "crown") {
      drawCrown(x, y);
      continue;
    }
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(now / 380);
    ctx.strokeStyle = k === "gold" ? "#ffda53" : k === "portal" ? "#7ff4ff" : "#fa614c";
    ctx.lineWidth = 5;
    ctx.beginPath();
    ctx.arc(0, 0, k === "portal" ? 44 : 18, 0, 5.5);
    ctx.stroke();
    if (k === "gold") text("XP", 0, 0, 16, "#ffda53");
    else {
      ctx.fillStyle = ctx.strokeStyle;
      for (let i = 0; i < 4; i++) {
        ctx.rotate(Math.PI / 2);
        ctx.fillRect(8, -4, 16, 8);
      }
    }
    ctx.restore();
  }
  for (const [k, x, y, r, left, id, a] of cur.zones) {
    ctx.save();
    ctx.translate(x, y);
    const c = k === "wall" ? "#3df5ea" : k === "impact" ? "#ffcb68" : "#ff536e";
    ctx.strokeStyle = c;
    ctx.fillStyle = c + "33";
    ctx.lineWidth = 4;
    if (k === "crate") {
      const offset = Math.min(340, Math.max(0, left) * 60);
      ctx.fillStyle = "#fcd26133";
      ctx.fillRect(-28, -28, 56, 56);
      ctx.translate(0, -offset);
      ctx.strokeStyle = "#f9cb62";
      ctx.beginPath();
      ctx.arc(0, -44, 44, Math.PI, Math.PI * 2);
      ctx.lineTo(0, 0);
      ctx.lineTo(-44, -44);
      ctx.stroke();
      ctx.fillStyle = "#f6a936";
      ctx.fillRect(-20, -16, 40, 32);
      text("+", 0, 0, 22, "white");
    } else if (k === "meteor" || k === "devastator") {
      ctx.beginPath();
      ctx.arc(0, 0, r, 0, 7);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = "#ffb339";
      ctx.beginPath();
      ctx.arc(-left * 72, -left * 175, 23, 0, 7);
      ctx.fill();
      text("IMPACT " + left.toFixed(1), 0, 0, 16, "#ffe380");
    } else if (k === "decoy") {
      const owner = cur.K.get(id);
      if (owner) drawTank(ctx, 0, 0, owner[4], a, owner[5], colOf(owner[10]), false, owner[11]);
    } else if (k === "arc") {
      ctx.rotate(a);
      ctx.strokeStyle = "#fff576";
      ctx.beginPath();
      for (let i = 0; i <= 8; i++) ctx.lineTo((r * i) / 8, Math.sin(i * 7) * 10);
      ctx.stroke();
    } else if (k === "wreck") {
      ctx.rotate(0.55);
      ctx.fillStyle = "#242033";
      ctx.fillRect(-r, -r, 2 * r, 2 * r);
      ctx.fillStyle = "#554758";
      ctx.fillRect(-8, -7, 2 * r, 14);
    } else if (k === "rail" || k === "beam") {
      ctx.rotate(a);
      ctx.fillRect(0, -12, r, 24);
      ctx.setLineDash([18, 7]);
      ctx.strokeRect(0, -12, r, 24);
    } else {
      ctx.beginPath();
      ctx.arc(0, 0, k === "impact" ? r * Math.max(0, 1 - left / 0.3) : r, 0, 7);
      ctx.fill();
      ctx.stroke();
      if (!["wall", "impact"].includes(k)) text(k.toUpperCase() + " " + left.toFixed(1), 0, 0, 14, c);
    }
    ctx.restore();
  }
}
function drawCover(now) {
  for (let [k, x, y, r, hp, left] of cur.cover) {
    ctx.save();
    ctx.translate(x, y);
    if (!hp) {
      ctx.fillStyle = "#08091d88";
      for (let i = 0; i < 7; i++) ctx.fillRect(Math.cos(i * 6.9) * r, Math.sin(i * 4) * r, 12, 9);
    } else {
      const c = {
        mud: "#725646",
        repair: "#29da9d",
        bush: "#2a916d",
        barrel: "#ed5348",
        brick: "#ab574a",
        metal: "#636687",
        mirror: "#50b8e3",
      }[k];
      ctx.fillStyle = c;
      ctx.strokeStyle = "#0d0b25";
      ctx.lineWidth = 5;
      if (k === "mud" || k === "bush" || k === "repair") ctx.globalAlpha = 0.48;
      ctx.beginPath();
      ctx.arc(0, 0, r, 0, 7);
      ctx.fill();
      ctx.stroke();
      ctx.save();
      ctx.clip();
      ctx.fillStyle = "#ffffff40";
      if (k === "brick") {
        for (let j = -2; j <= 2; j++)
          for (let i = -2; i <= 2; i++) ctx.fillRect(i * 34 + (j % 2) * 17, j * 17, 30, 14);
        if (hp < 75) {
          ctx.beginPath();
          ctx.moveTo(-r, -r);
          ctx.lineTo(6, 4);
          ctx.lineTo(-10, 14);
          ctx.lineTo(10, r);
          ctx.stroke();
        }
        if (hp < 38) ctx.fillRect(-r, -r, 2 * r, r);
      } else if (k === "bush" || k === "mud") {
        for (let j = 0; j < 15; j++) {
          ctx.beginPath();
          ctx.arc(Math.sin(j * 4) * r * 0.7, Math.cos(j * 3) * r * 0.7, r * 0.29, 0, 7);
          ctx.fill();
        }
      } else if (k === "barrel") {
        ctx.fillRect(-r, -14, 2 * r, 6);
        ctx.fillRect(-r, 9, 2 * r, 6);
        text("!", 0, 0, 17, "white");
      } else if (k === "repair") text(left ? left + "s" : "+", 0, 0, 28, "white");
      else {
        ctx.rotate(-0.7);
        for (let j = -1; j <= 1; j++) ctx.fillRect(j * 18, -r, 9, 2 * r);
        if (k === "mirror") text("R", 0, 0, 18, "white");
      }
      ctx.restore();
    }
    ctx.restore();
  }
}
function weather(now) {
  const [event, wait] = cur.event;
  if (wait > 0 || !["Sandstorm", "Blackout", "Ice Age"].includes(event)) return;
  ctx.save();
  ctx.fillStyle = event === "Blackout" ? "#06031c99" : event === "Ice Age" ? "#99efff20" : "#e9aa5844";
  ctx.fillRect(0, 0, cfg.world, cfg.world);
  if (event === "Blackout") {
    ctx.globalCompositeOperation = "lighter";
    for (const [, x, y, a] of cur.k) {
      ctx.save();
      ctx.translate(x, y);
      ctx.rotate(a);
      ctx.fillStyle = "#ffe28724";
      ctx.beginPath();
      ctx.moveTo(0, 0);
      ctx.arc(0, 0, 300, -0.42, 0.42);
      ctx.fill();
      ctx.restore();
    }
    for (const [, x, y, r] of cur.b) {
      ctx.fillStyle = "#ffeb8f99";
      ctx.beginPath();
      ctx.arc(x, y, r + 5, 0, 7);
      ctx.fill();
    }
  }
  if (event === "Sandstorm" && !$("lite").checked)
    for (let i = 0; i < 140; i++) {
      ctx.fillStyle = "#fed49935";
      ctx.fillRect(((i * 275 + now * 0.36) % 4000) - 400, (i * 171) % 3600, 320, 38);
    }
  ctx.restore();
}
const titles = [
  "Rookie",
  "Certified Menace",
  "Final Boss",
  "Plot Armour",
  "Revenge Arc",
  "Main Character",
  "Boss Hunter",
  "Demolition Expert",
  "Comeback King",
  "King of the Lab",
  "Juggernaut",
  "Untouchable",
];
const career = JSON.parse(localStorage.tankCareer || "null") || {
  peak: 0,
  kills: 0,
  boss: 0,
  revenge: 0,
  high: 0,
  rivals: {},
  classes: {},
  earned: [],
  bosses: 0,
  barrels: 0,
};
const look = JSON.parse(localStorage.tankStyle || "[0,0,0,0,0]");
const options = [
  ["Skin", "Classic", "Camo", "Arctic", "Carbon", "Tiger"],
  ["Trail", "Standard", "Solar", "Ion", "Mint"],
  ["Blast", "Steel", "Ember", "Plasma", "Gold"],
  ["Title", ...titles],
  ["Flag", "None", "Racing", "Sunset", "Ocean"],
];
function careerMenu() {
  const fav = (obj) => Object.entries(obj).sort((a, b) => b[1] - a[1])[0]?.[0] || "None";
  $("record").replaceChildren();
  for (const [key,value] of [
    ["Best streak",career.peak],["Eliminations",career.kills],["Favourite tank",fav(career.classes)],
    ["Boss damage",career.boss],["Revenge",career.revenge],["Best score",career.high],
    ["Top rival",fav(career.rivals)],["Bosses defeated",career.bosses],["Barrels",career.barrels],
    ["Titles",career.earned.length+"/11"]
  ]) {
    const row=document.createElement("div"),number=document.createElement("b");
    number.textContent=value;
    row.append(key,number);
    $("record").append(row);
  }
  $("titles").replaceChildren();
  for (const title of titles.slice(1)){
    const entry=document.createElement("span");
    entry.textContent=title;
    if(career.earned.includes(title))entry.className="earned";
    $("titles").append(entry);
  }
  $("loadout").replaceChildren();
  options.forEach(([label, ...values], i) => {
    const el = document.createElement("label"),
      s = document.createElement("select");
    el.className = "lab";
    el.textContent = label;
    el.append(s);
    $("loadout").append(el);
    values.forEach((name, j) => {
      const op = new Option(name, j);
      op.disabled = i === 3 && j > 0 && !career.earned.includes(name);
      s.add(op);
    });
    s.value = look[i];
    s.onchange = () => {
      look[i] = +s.value;
      localStorage.tankStyle = JSON.stringify(look);
      s.blur();
    };
  });
}
careerMenu();
let totals = null;
function progression(m) {
  if (m.board) {
    const body = $("scores");
    body.replaceChildren();
    for (let row of m.board) {
      const tr = body.insertRow();
      if (row[9] === m.me?.id) tr.className = "self";
      row.slice(0, 9).forEach((v, i) => (tr.insertCell().textContent = i === 1 ? cfg.cls[v][0] : v));
    }
  }
  if (!m.me) return;
  const unlock = (n) => {
    if (career.earned.includes(n)) return;
    career.earned.push(n);
    toast("Title unlocked / " + n, "#ffda62");
    tone(625, 1800, 0.62);
  };
  for (const n of m.me.unlocks) unlock(n);
  if (!m.career) return;
  const [peak, kills, boss, revenge, rivals, bosses, barrels] = m.career;
  career.high = Math.max(career.high, m.me.xp);
  career.peak = Math.max(peak, career.peak);
  if (totals?.id !== m.me.id) totals = { id: m.me.id };
  for (const [k, v] of Object.entries({ kills, boss, revenge, bosses, barrels })) {
    career[k] += Math.max(0, v - (totals[k] || 0));
    totals[k] = v;
  }
  for (const [k, v] of Object.entries(rivals))
    career.rivals[k] = (career.rivals[k] || 0) + v - (totals.rivals?.[k] || 0);
  totals.rivals = rivals;
  if (m.me.alive) {
    const cls = cfg.cls[m.me.cls][0];
    career.classes[cls] = (career.classes[cls] || 0) + 1;
  }
  if (career.bosses >= 5) unlock("Boss Hunter");
  if (career.barrels >= 50) unlock("Demolition Expert");
  localStorage.tankCareer = JSON.stringify(career);
}
function wheel() {
  ["GG", "Help", "Attack", "Retreat", "Nice shot", "Thanks"].forEach((s, i) => {
    const a = (i * Math.PI) / 3 - Math.PI / 2,
      x = W / 2 + 130 * Math.cos(a),
      y = H / 2 + 110 * Math.sin(a);
    ctx.fillStyle = "#121028ee";
    ctx.strokeStyle = "#80dfdd";
    ctx.beginPath();
    ctx.roundRect(x - 45, y - 18, 90, 36, 6);
    ctx.fill();
    ctx.stroke();
    text(s, x, y, 15, "white");
    hud.unshift({ x: x - 45, y: y - 18, w: 90, h: 36, fn: () => send({ t: "quick", i }) });
  });
}
function paint(g, r, skin) {
  if (!skin) return;
  g.save();
  g.beginPath();
  g.arc(0, 0, r * 0.93, 0, 7);
  g.clip();
  g.fillStyle = ["", "#2435259e", "#efffff88", "#070710a0", "#ff9f2788"][skin];
  if (skin < 3) {
    for (let i = 0; i < 13; i++) {
      g.rotate(2.4);
      g.fillRect(Math.sin(i) * r, -r * 0.45, r * 0.54, r * 0.38);
    }
  } else {
    g.rotate(0.7);
    for (let i = -5; i <= 5; i++) g.fillRect(i * r * 0.4, -r, r * 0.18, r * 2);
  }
  g.restore();
}
function decorations(t, x, y, r, now) {
  if (t[22]) {
    for (const sign of [-1, 1]) {
      ctx.fillStyle = "#ffda66";
      ctx.beginPath();
      ctx.arc(x - sign * Math.sin(t[3]) * r, y + sign * Math.cos(t[3]) * r, 13, 0, 7);
      ctx.fill();
    }
  }
  if (t[6] < 50) {
    ctx.strokeStyle = "#181327aa";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(x - r, y);
    ctx.lineTo(x - 3, y + 3);
    ctx.lineTo(x - 7, y + 11);
    ctx.lineTo(x + r * 0.4, y + r * 0.68);
    ctx.stroke();
  }
  const [skin, trail, blast, title, flag] = t[20];
  if (flag) {
    ctx.fillStyle = ["", "#fff", "#ff8859", "#42eaf5"][flag];
    ctx.fillRect(x - r - 9, y - r, 2, r);
    ctx.fillRect(x - r - 24, y - r, 16, 10);
    ctx.fillStyle = "#111325";
    ctx.fillRect(x - r - 22, y - r + 3, 10, 3);
  }
  if (title) text(titles[title], x, y + r + 30, 13, "hsl(" + ((now / 24) % 360) + " 85% 74%)");
  if (t[19] >= 3 || t[26]) {
    ctx.save();
    ctx.strokeStyle = t[26] ? "#ff68cf" : "#ffc463";
    ctx.lineWidth = 3;
    ctx.setLineDash([10, 8]);
    ctx.lineDashOffset = now / 28;
    ctx.beginPath();
    ctx.arc(x, y, r + 16, 0, 7);
    ctx.stroke();
    ctx.restore();
  }
  if (t[25]) text("+", x + Math.cos(now / 300) * 55, y + Math.sin(now / 300) * 55, 20, "#6bff9e");
  if (me?.nemesis === t[0]) text("NEMESIS", x, y + r + 46, 13, "#ff5a75");
  if (cur.event[3] === t[0]) drawCrown(x, y - r - 62);
}
function bossBody(t, x, y, r, now) {
  const name = t[7];
  ctx.save();
  ctx.translate(x, y);
  ctx.rotate(t[3]);
  ctx.strokeStyle = "#fdab4e";
  ctx.lineWidth = 9;
  if (name === "Mothership") {
    ctx.rotate(now / 400);
    ctx.setLineDash([38, 14]);
    ctx.strokeStyle = "#70ebfc";
    ctx.beginPath();
    ctx.arc(0, 0, r + 30, 0, 7);
    ctx.stroke();
  } else if (name === "Sand Scorpion" || name === "Spider Queen") {
    for (let j of [-1, 1])
      for (let i = -2; i < 2; i++) {
        ctx.beginPath();
        ctx.moveTo(i * 27, 0);
        ctx.lineTo(i * 42, j * r);
        ctx.lineTo(i * 51 + Math.sin(now / 150) * 15, j * (r + 28));
        ctx.stroke();
      }
    if (name === "Sand Scorpion") {
      ctx.beginPath();
      ctx.arc(-r, 0, 58, 1.55, 4.9);
      ctx.stroke();
    }
  } else if (name === "Reaper") {
    ctx.strokeStyle = "#e27eff";
    for (let j of [-1, 1]) {
      ctx.beginPath();
      ctx.arc(12, 0, 110, j > 0 ? 0.1 : 3.3, j > 0 ? 3 : 6.2);
      ctx.stroke();
    }
  } else {
    ctx.strokeRect(-r, -r, r * 2, r * 2);
  }
  ctx.restore();
}
function combatHUD(now) {
  if (!playing || !me?.alive) return;
  const [event, wait, left, carrier, joined] = cur.event;
  if (event === "Juggernaut Hunt" && wait > 0)
    text(joined ? "Volunteered / J to withdraw" : "J to volunteer", W / 2, 39, 14, "#81ffce");
  if (event && !bossInfo)
    text(
      event + "  " + (wait > 0 ? "in " + wait : left) + "s" + (carrier === me.id ? " / CROWN" : ""),
      W / 2,
      20,
      18,
      "#ffdf66",
    );
  const spec = cfg.spec[me.cls];
  if (["Artillery", "Destroyer"].includes(cfg.cls[me.cls][0]) && !me.cd) {
    ctx.beginPath();
    ctx.arc(mouse.x, mouse.y, 22, 0, 7);
    ctx.strokeStyle = "#ffb05e";
    ctx.lineWidth = 2;
    ctx.stroke();
  }
  if (me.active.length) text(me.active.join(" / ").toUpperCase(), W / 2, H - 220, 13, "#ffda74");
  instrument(W / 2 - 140, H - 151, 280, 29);
  bar(W / 2 - 131, H - 128, 262, 3, Math.max(0,1 - me.cd / spec[6]), me.cd ? "#ff7848" : "#69ddb3");
  text(
    "Q   " +
      spec[0] +
      "   " +
      (me.cd ? me.cd.toFixed(1) + "s" : "READY") +
      (me.heat ? "   " + (me.jam ? "JAMMED" : "Heat " + me.heat + "%") : ""),
    W / 2,
    H - 139,
    13,
    "#fff",
  );
  if (marker > now) text("+", mouse.x, mouse.y, 26, "#fff2b3");
  if (warning > now) {
    ctx.save();
    ctx.translate(W / 2, H / 2);
    ctx.rotate(me.incoming);
    ctx.fillStyle = "#ff5c55";
    ctx.beginPath();
    ctx.moveTo(88, 0);
    ctx.lineTo(69, -12);
    ctx.lineTo(69, 12);
    ctx.fill();
    ctx.restore();
  }
}
