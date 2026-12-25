"use strict";
const $ = (id) => document.getElementById(id),
  dialog = document.querySelector("dialog");
const cars = ["Supercar", "SUV", "Monster Truck", "Muscle Car", "Rally Car"],
  powers = ["Overdrive", "Fortress", "Rampage", "Shockwave", "Perfect Grip"],
  descs = [
    "+15% speed for 3 seconds.",
    "Block 75% of damage for 4 seconds.",
    "Ram harder and resist knockback for 3 seconds.",
    "Deal 68 damage and push nearby rivals away.",
    "Tighter turns with minimal speed loss for 5 seconds.",
  ],
  items = [
    "Homing missile",
    "Oil spill",
    "Landmine",
    "Repair kit",
    "Energy shield",
    "Mega nitro",
    "EMP",
    "Repulsor",
  ],
  tips = [
    "68 damage / ahead",
    "63 damage + slip",
    "70 damage / behind",
    "Restore 35 HP",
    "Block attacks for 4s",
    "Refill nitro",
    "64 damage + jam",
    "66 damage + push",
  ],
  colors = ["#ff6535", "#49dcff", "#fcdc42", "#ad96ff", "#86ef64", "#ff69ae", "#fff", "#23e1ad"],
  names = ["Desert Fury", "Midnight Drift", "Inferno"],
  pal = [
    ["#c97843", "#63392f", "#554949", "#ffce78", "#923f2c"],
    ["#161a39", "#080d20", "#313556", "#47fafa", "#ff429e"],
    ["#442e35", "#160f20", "#393741", "#ffb233", "#ff441f"],
  ];
let cfg,
  state,
  ws,
  selected = +localStorage.vehicle || 0,
  focus = 0,
  me,
  keys = new Set(),
  audio,
  engine,
  gain,
  lastSound = 0;
selected = Number.isInteger(selected) && cars[selected] ? selected : 0;
$("name").value = localStorage.driver || "";
for (const id of ["mute", "low"]) {
  $(id).checked = localStorage[id] == "1";
  $(id).onchange = () => (localStorage[id] = +$(id).checked);
}
$("topdown").checked = false; // every visit starts with the camera behind the car; V switches for this visit
$("volume").value = localStorage.volume || 35;
$("volume").oninput = () => (localStorage.volume = $("volume").value);
function tone(freq, len = 0.13, end = freq * 1.5, type = "triangle") {
  if (!audio || $("mute").checked || audio.currentTime - lastSound < 0.035) return;
  let o = audio.createOscillator(),
    g = audio.createGain(),
    t = (lastSound = audio.currentTime);
  o.type = type;
  o.frequency.value = freq;
  o.frequency.exponentialRampToValueAtTime(end, t + len);
  g.gain.value = $("volume").value * 0.003;
  g.gain.exponentialRampToValueAtTime(0.001, t + len);
  o.connect(g).connect(audio.destination);
  o.start();
  o.stop(t + len);
}
function unlock() {
  if (audio) {
    audio.resume();
    return;
  }
  audio = new AudioContext();
  engine = audio.createOscillator();
  gain = audio.createGain();
  engine.type = "sawtooth";
  gain.gain.value = 0;
  engine.connect(gain).connect(audio.destination);
  engine.start();
}
onpointerdown = unlock;
function send(m) {
  if (ws?.readyState === 1) ws.send(JSON.stringify(m));
}
function profile() {
  send({ name: $("name").value, car: selected });
}
$("name").oninput = () => {
  localStorage.driver = $("name").value;
  profile();
};
$("start").onclick = () => send({ ready: !me?.ready });
$("solo").onclick = () => send({ solo: true });
$("bot").onclick = () => send({ bot: !state.players.some((p) => p.bot) });
$("settings").onclick = $("menu").onclick = () => {
  clearKeys();
  dialog.showModal();
};
$("resume").onclick = () => dialog.close();
$("prev").onclick = () => (focus = (focus + state.players.length - 1) % state.players.length);
$("next").onclick = () => (focus = (focus + 1) % state.players.length);
const controls = { arrowup: "w", arrowdown: "s", arrowleft: "a", arrowright: "d", " ": "n" };
function input() {
  send({ keys: [...keys].join("") });
}
function clearKeys() {
  keys.clear();
  input();
}
onblur = clearKeys;
onkeydown = (e) => {
  if (e.repeat) return;
  unlock();
  if (dialog.open) return;
  let k = e.key.toLowerCase();
  if (k == "escape") {
    e.preventDefault();
    $("settings").click();
    return;
  }
  if (state?.phase != "race") return;
  k = controls[k] || k;
  if (["q", "r", "e"].includes(k)) send({ action: k });
  if (k === "v") {
    // V swaps between the camera behind the car (default) and the fixed top-down one
    $("topdown").checked = !$("topdown").checked;
    notice = $("topdown").checked ? "Top-down camera" : "Camera behind car";
    until = state.t + 1.3;
  }
  if (["w", "a", "s", "d", "n"].includes(k)) {
    e.preventDefault();
    keys.add(k);
    input();
  }
};
onkeyup = (e) => {
  let k = e.key.toLowerCase();
  if (keys.delete(controls[k] || k)) input();
};
setInterval(input, 3000);
function connect() {
  ws = new WebSocket((location.protocol == "https:" ? "wss://" : "ws://") + location.host + "/ws-race");
  ws.onopen = () => send({ token: sessionStorage.race || "" });
  ws.onclose = () => {
    $("status").hidden = false;
    $("status").textContent = "Reconnecting...";
    if (gain) gain.gain.value = 0;
    setTimeout(connect, 1200);
  };
  ws.onmessage = (e) => {
    let m = JSON.parse(e.data);
    if (m.paths) {
      cfg = m;
      garage();
      return;
    }
    $("status").hidden = true;
    let old = me,
      change = m.phase !== state?.phase;
    if (m.count && m.count !== state?.count) tone(480);
    state = m;
    me = m.players.find((p) => p.id === m.id);
    if (m.token) sessionStorage.race = m.token;
    if (change) {
      $("watch").hidden = true;
      clearKeys();
      document.querySelector("main").hidden = m.phase === "race";
      for (let [id, phase] of [
        ["garage", "lobby"],
        ["world", "race"],
        ["results", "results"],
      ])
        $(id).hidden = m.phase !== phase;
      if (gain) gain.gain.value = 0;
      if (m.phase === "race") {
        begin();
        tone(600, 0.5, 1650);
      }
      if (m.phase === "results") {
        results();
        tone(me?.id === m.players[0]?.id ? 560 : 330, 0.9, 1450);
      }
    }
    if (m.phase === "lobby") {
      if (me && (change || !old || old.id !== me.id)) profile();
      lobby();
    } else if (m.phase === "race") snapshot(change ? null : old);
  };
}
function rect(g, c, x, y, w, h) {
  g.fillStyle = c;
  g.fillRect(x, y, w, h);
}
function oval(g, c, x, y, w, h = w) {
  g.fillStyle = c;
  g.beginPath();
  g.ellipse(x, y, w, h, 0, 0, 7);
  g.fill();
}
function label(g, s, x, y, size = 16, c = "#fff", align = "center") {
  g.font = "bold " + size + "px Bahnschrift,Segoe UI,sans-serif";
  g.textAlign = align;
  g.fillStyle = c;
  g.fillText(s, x, y);
}
function line(g, c, w, ...pts) {
  g.strokeStyle = c;
  g.lineWidth = w;
  g.beginPath();
  for (let i = 0; i < pts.length; i += 2) g.lineTo(pts[i], pts[i + 1]);
  g.stroke();
}
function poly(g, c, ...pts) {
  g.beginPath();
  for (let i = 0; i < pts.length; i += 2) g.lineTo(pts[i], pts[i + 1]);
  g.closePath();
  g.fillStyle = c;
  g.fill();
}
// Extrude body layers vertically after rotating the footprint.
function vehicle(g, k, c, a, boost = false, brake = false, t = 0) {
  const w = [34, 31, 32, 35, 28][k],
    h = [8, 15, 19, 10, 11][k],
    r = [9, 11, 15, 10, 9][k],
    dark = "#101625";
  function layer(z, draw) {
    g.save();
    g.translate(0, -z);
    g.rotate(a);
    draw();
    g.restore();
  }
  layer(0, () => oval(g, "#080b1699", -3, 4, w + 5, 22));
  layer(3, () => {
    if (boost)
      for (let y of [-8, 8]) {
        poly(g, "#25cdff88", -w, y - 5, -w - 55 - Math.random() * 29, y, -w, y + 5);
        poly(g, "#e5fffe", -w, y - 3, -w - 25, y, -w, y + 3);
      }
    for (let x of [-19, 19])
      for (let y of [-17, 17]) {
        rect(g, "#080b12", x - r, y - r * 0.43, r * 2, r * 0.86);
        for (let j = -r; j < r - 2; j += 4) rect(g, "#333944", x + j + (t % 3), y - r * 0.4, 1, r * 0.8);
      }
  });
  for (let z = 4; z <= h; z += 2)
    layer(z, () => {
      rect(g, dark, -w, -15, 2 * w, 30);
      rect(g, c, -w + 2, -16, 2 * w - 4, 32);
      rect(g, "#080b1477", -w, -16, 2 * w, 32);
      for (let y of [-14, 7]) rect(g, brake ? "#ffacab" : "#e11b36", -w - 1, y, 3, 7);
    });
  layer(h, () => {
    poly(g, c, -w, -15, w - 7, -16, w, -11, w, 11, w - 7, 16, -w, 15);
    for (let y of [-14, 8]) {
      rect(g, "#fff8bc", w - 5, y, 4, 6);
      rect(g, "#ffffff70", -w + 2, y, 2 * w - 10, 1);
    }
    if (k === 3) {
      rect(g, dark, 15, -7, 13, 14);
      for (let y of [-9, 6]) rect(g, "#aaa", -w - 4, y, 5, 3);
    }
    if (k === 4) for (let y of [-8, -3, 3, 8]) oval(g, "#fff", w, y, 2);
    if (k === 1 || k === 2) rect(g, dark, w - 2, -15, 4, 30);
    if (k === 0 || k === 4) rect(g, dark, -w, -19, 5, 38);
  });
  let back = k === 1 ? -26 : -17;
  for (let z = 0; z <= 8; z += 2)
    layer(h + z, () => {
      rect(g, "#111d30", back, -13, 16 - back - z, 26);
      rect(g, "#47607b", 10 - z, -11, 5, 22);
    });
  layer(h + 8, () => {
    poly(g, "#6c93ae", 5, -11, 14, -10, 14, 10, 5, 11);
    poly(g, "#a0c3d2", 6, -11, 10, -11, 14, 1, 14, 7);
    for (let s of [-1, 1]) {
      rect(g, "#0d1320", 4, s * 15, 4, 3);
      rect(g, c, 5, s * 16, 4, 2);
    }
    if (k === 0) for (let y of [-9, 7]) rect(g, "#242635", 20, y, 7, 2);
  });
  layer(h + 9, () => {
    rect(g, c, back + 4, -11, 4 - back, 22);
    rect(g, "#ffffff66", back + 4, -11, 4 - back, 2);
    if (k === 4 || k === 3) rect(g, "#fff", back + 4, -3, 4 - back, 6);
    if (k === 1) for (let y of [-10, 9]) rect(g, dark, -23, y, 27, 2);
  });
}
function garage() {
  $("cars").innerHTML = cars.map((s) => "<button>" + s + "</button>").join("");
  [...$("cars").children].forEach(
    (b, i) =>
      (b.onclick = () => {
        selected = i;
        localStorage.vehicle = i;
        profile();
        select();
      }),
  );
  select();
  $("maps").innerHTML = names
    .map((s) => '<button><canvas width="300" height="330"></canvas>' + s + "<div></div></button>")
    .join("");
  [...$("maps").children].forEach((b, i) => {
    b.onclick = () => send({ vote: i });
    let g = b.firstChild.getContext("2d"),
      p = pal[i];
    rect(g, p[0], 0, 0, 300, 330);
    oval(g, p[3], 185, 78, 46);
    for (let j = 0; j < 15; j++) {
      let x = j * 23,
        y = 55 + Math.sin(j * 23) * 38;
      if (i === 1) {
        rect(g, p[1], x, y, 22, 155);
        for (let n = 0; n < 5; n++) rect(g, p[4], x + 3, y + n * 10, 10, 3);
      } else poly(g, j % 2 ? p[4] : p[1], x - 70, 190, x, y, x + 60, 190);
    }
    rect(g, p[1], 0, 160, 300, 180);
    g.save();
    g.translate(125, 188);
    g.scale(2.4, 1.7);
    vehicle(g, i, colors[i], -0.36, true);
    g.restore();
    mini(g, i, 150, 258, 138, []);
  });
}
function select() {
  [...$("cars").children].forEach((b, i) => (b.className = i === selected ? "chosen" : ""));
  $("stats").innerHTML = cfg.stats[selected]
    .map(
      (n, i) =>
        '<div><i style="--s:' +
        n * 10 +
        '%"></i>' +
        ["Speed", "Acceleration", "Handling", "Armour"][i] +
        " " +
        n +
        "</div>",
    )
    .join("");
  $("ability").textContent = "Q  /  " + powers[selected];
  $("desc").textContent = descs[selected];
}
function lobby() {
  let m = state;
  $("vote").hidden = !m.count;
  $("select").hidden = !!m.count;
  $("count").textContent = "Vote for a circuit  /  " + m.count + "s";
  [...$("maps").children].forEach((b, i) => {
    b.className = me?.vote === i ? "chosen" : "";
    b.lastChild.textContent = m.players.filter((p) => p.vote === i).length + " votes";
  });
  $("size").textContent = m.players.length + "/8";
  $("grid").innerHTML = m.players
    .map(
      (p) =>
        '<div class="row" style="color:' +
        colors[p.id] +
        '">0' +
        (p.id + 1) +
        " <span>" +
        p.name +
        (p === me ? " (you)" : "") +
        "</span>" +
        (p.ready ? "<b>Ready</b>" : "Waiting") +
        "</div>",
    )
    .join("");
  $("start").disabled = !me;
  $("solo").hidden = !me || m.players.length !== 1;
  const hasBot = m.players.some((p) => p.bot);
  $("bot").hidden = !me || m.players.length < 2 || (!hasBot && m.players.length === 8);
  $("bot").textContent = hasBot ? "Remove bot" : "Add bot";
  $("start").textContent = !me ? "Grid full" : me.ready ? "Cancel ready" : "Start";
  $("hint").textContent = !me
    ? "Waiting for a seat. You can spectate."
    : m.count
      ? "All drivers race in " + m.count + "s"
      : "Two ready drivers start the countdown";
}
function clock(t) {
  return Math.floor(t / 60) + ":" + (t % 60).toFixed(2).padStart(5, "0");
}
// The winner's prize: a Russian Granny, a babushka doll in a headscarf on a gold stand.
function granny(c) {
  const g = c.getContext("2d"),
    ink = "#1d1530",
    E = (x, y, rx, ry, f, w = 4) => {
      g.beginPath();
      g.ellipse(x, y, rx, ry, 0, 0, 7);
      if (f) (g.fillStyle = f), g.fill();
      if (w) (g.lineWidth = w), (g.strokeStyle = ink), g.stroke();
    };
  g.lineJoin = "round";
  // gold stand
  g.beginPath();
  g.roundRect(46, 200, 128, 30, 8);
  g.fillStyle = "#ffcf3f";
  g.fill();
  g.lineWidth = 4;
  g.strokeStyle = ink;
  g.stroke();
  g.fillStyle = ink;
  g.font = "bold 17px " + getComputedStyle(document.documentElement).getPropertyValue("--legend");
  g.textAlign = "center";
  g.fillText("No. 1", 110, 221);
  // body: a round doll shape in red with a flowery apron
  g.beginPath();
  g.moveTo(110, 70);
  g.bezierCurveTo(176, 70, 186, 200, 150, 202);
  g.lineTo(70, 202);
  g.bezierCurveTo(34, 200, 44, 70, 110, 70);
  g.fillStyle = "#e5383b";
  g.fill();
  g.lineWidth = 4;
  g.stroke();
  E(110, 158, 38, 40, "#fff3d6", 3);
  for (const [x, y, col] of [[96, 146, "#e5383b"], [124, 152, "#2f9e44"], [106, 176, "#f59f00"], [128, 182, "#e5383b"], [90, 172, "#2f9e44"]]) {
    for (let k = 0; k < 5; k++) E(x + Math.cos(k * 1.256) * 5, y + Math.sin(k * 1.256) * 5, 3.5, 3.5, col, 0);
    E(x, y, 2.5, 2.5, "#ffd43b", 0);
  }
  // headscarf with polka dots, knotted under the chin
  E(110, 64, 52, 50, "#ffd43b");
  for (const [x, y] of [[78, 44], [100, 26], [128, 28], [146, 50], [70, 76], [150, 80]]) E(x, y, 4, 4, "#e5383b", 0);
  g.beginPath();
  g.moveTo(98, 106);
  g.lineTo(86, 128);
  g.lineTo(108, 116);
  g.lineTo(130, 130);
  g.lineTo(122, 106);
  g.fillStyle = "#ffd43b";
  g.fill();
  g.stroke();
  // face: round cheeks, little glasses, kind smile, grey hair peeking out
  E(110, 72, 32, 31, "#ffd9b8");
  E(94, 50, 14, 7, "#d9dde4", 3);
  E(126, 50, 14, 7, "#d9dde4", 3);
  E(92, 82, 8, 5, "#ff8fa3", 0);
  E(128, 82, 8, 5, "#ff8fa3", 0);
  for (const x of [98, 122]) {
    g.beginPath();
    g.arc(x, 68, 9, 0, 7);
    g.lineWidth = 3;
    g.strokeStyle = ink;
    g.stroke();
    E(x, 68, 2.5, 2.5, ink, 0);
  }
  g.beginPath();
  g.moveTo(107, 68);
  g.lineTo(113, 68);
  g.stroke();
  g.beginPath();
  g.arc(110, 84, 9, 0.25, Math.PI - 0.25);
  g.stroke();
  // sparkles
  g.fillStyle = "#ffe066";
  for (const [x, y, r] of [[30, 60, 9], [190, 40, 11], [196, 150, 7], [24, 160, 8]]) {
    g.beginPath();
    for (let i = 0; i < 8; i++) {
      const a = (i * Math.PI) / 4, q = i % 2 ? r * 0.35 : r;
      g.lineTo(x + Math.cos(a) * q, y + Math.sin(a) * q);
    }
    g.fill();
  }
}
function results() {
  let ps = state.players,
    w = ps[0],
    awards = [];
  for (let [s, fn] of [
    ["Fastest Lap", (p) => (p.best ? 1 / p.best : 0)],
    ["Most Destructive", (p) => p.damage],
    ["Clean Driver", (p) => p.finish && !p.deaths],
    ["Comeback Racer", (p) => (p.finish ? p.worst - ps.indexOf(p) - 1 : 0)],
  ]) {
    let top = [...ps].sort((a, b) => fn(b) - fn(a))[0];
    if (fn(top)) awards.push(s + " / " + top.name);
  }
  $("results").innerHTML =
    "<h2>" +
    (w.finish ? w.name + " wins" : "Time expired") +
    "</h2>" +
    (w.finish
      ? '<div id="prize"><canvas width="220" height="240"></canvas><div><small>The prize</small><b>Russian Granny</b><span>awarded to ' +
        w.name +
        "</span></div></div>"
      : "") +
    '<div id="podium">' +
    ps
      .slice(0, 3)
      .map(
        (p, i) =>
          '<div style="order:' +
          [2, 1, 3][i] +
          ";padding-top:" +
          [25, 10, 0][i] +
          'px">#' +
          (i + 1) +
          " " +
          p.name +
          '<canvas width="350" height="110"></canvas></div>',
      )
      .join("") +
    "</div><table><tr><th>Driver</th><th>Time</th><th>Best lap</th><th>Kills</th><th>Deaths</th><th>Damage</th></tr>" +
    ps
      .map(
        (p, i) =>
          "<tr><td>" +
          (i + 1) +
          " " +
          p.name +
          "</td><td>" +
          (p.finish ? clock(p.finish) : "DNF") +
          "</td><td>" +
          (p.best ? clock(p.best) : "-") +
          "</td><td>" +
          p.kills +
          "</td><td>" +
          p.deaths +
          "</td><td>" +
          Math.round(p.damage) +
          "</td></tr>",
      )
      .join("") +
    "</table><p>" +
    awards.join("  |  ") +
    '</p><button id="play">Play again</button> <button id="back">Return to lobby</button> <a href="/">Hub</a>';
  if (w.finish) granny($("prize").querySelector("canvas"));
  document.querySelectorAll("#podium canvas").forEach((c, i) => {
    let g = c.getContext("2d");
    g.translate(175, 72);
    g.scale(3, 1.9);
    vehicle(g, ps[i].car, colors[ps[i].id], -0.25);
  });
  $("play").onclick = () => send({ again: "play" });
  $("back").onclick = () => send({ again: "back" });
}
