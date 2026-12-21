const world = $("world"),
  g = world.getContext("2d"),
  sin = Math.sin,
  cos = Math.cos;
let track,
  palette,
  path,
  sections,
  props,
  views = {},
  cam,
  particles = [],
  marks = [],
  stamp,
  notice = "",
  until = 0;
function mini(ctx, k, x, y, w, ps) {
  let pts = cfg.paths[k],
    f = w / 8400;
  ctx.save();
  ctx.translate(x - f * 900, y - f * 2300);
  ctx.scale(f, f);
  ctx.lineJoin = "round";
  ctx.beginPath();
  for (let i = 0; i < pts.length; i += 6) ctx.lineTo(pts[i][0], pts[i][1]);
  ctx.closePath();
  ctx.lineWidth = 4 / f;
  ctx.strokeStyle = "#b2bdcd";
  ctx.stroke();
  ctx.beginPath();
  for (let i = cfg.forks[k][0]; i <= cfg.forks[k][1]; i++) {
    let [px, py, a] = pts[i],
      d = cfg.offsets[k][i];
    ctx.lineTo(px - sin(a) * d, py + cos(a) * d);
  }
  ctx.lineWidth = 2 / f;
  ctx.stroke();
  rect(ctx, "white", -2 / f, -5 / f, 4 / f, 10 / f);
  for (let p of ps) oval(ctx, colors[p.id], p.x, p.y, (p === me ? 6 : 4) / f);
  ctx.restore();
}
function roadside(i, d) {
  let [x, y, a] = path[(i + path.length) % path.length];
  return [x - d * sin(a), y + d * cos(a)];
}
// Where a world point lands on screen with the current camera.
function toScreen(x, y) {
  let dx = x - cam.x,
    dy = y - cam.y;
  return [cam.ax + cam.fx * (dx * cam.cr - dy * cam.sr) * cam.z, cam.ay + (dx * cam.sr + dy * cam.cr) * cam.z * 0.68];
}
// Start drawing something that stands upright (car, sign, post, label) at a ground point. It always
// stands straight up on screen however the camera turns. Call g.restore() when done.
function stand(x, y) {
  let [sx, sy] = toScreen(x, y);
  g.save();
  g.setTransform(1, 0, 0, 1, sx, sy);
  g.scale(cam.z, cam.z * 0.68);
}
// The ground point that appears h units straight above x, y on screen (for posts, rails and arches).
function lift(x, y, h) {
  return [x - cam.sr * h, y - cam.cr * h];
}
// Direction of the track at progress s (s counts path points from the start line).
function trackAngle(s) {
  let n = path.length,
    i = Math.floor(s),
    a = path[((i % n) + n) % n][2],
    b = path[(((i + 1) % n) + n) % n][2];
  return a + Math.atan2(sin(b - a), cos(b - a)) * (s - i);
}
function begin() {
  track = state.map;
  palette = pal[track];
  path = cfg.paths[track];
  views = {};
  particles = [];
  cam = null;
  sections = [];
  props = [];
  until = 0;
  marks = [];
  // Cache short strips, including the outer barriers and the central route divider.
  for (let i = 0; i < path.length; i += 16) {
    let strip = new Path2D(),
      fork = new Path2D(),
      branch = new Path2D(),
      [a, b] = cfg.forks[track];
    for (let j = i; j <= Math.min(i + 16, path.length); j++) {
      strip.lineTo(...roadside(j, 0));
      if (j >= a && j <= b) branch.lineTo(...roadside(j, 100 + cfg.offsets[track][j]));
      let d = Math.max(0, Math.min(1, (j - a) / 10, (b - j) / 10)) * 30;
      if (d) fork.lineTo(...roadside(j, -d));
    }
    for (let j = Math.min(i + 16, path.length); j >= i; j--) {
      let d = Math.max(0, Math.min(1, (j - a) / 10, (b - j) / 10)) * 30;
      if (d) fork.lineTo(...roadside(j, d + cfg.offsets[track][j]));
    }
    sections.push({ i, strip, fork, branch, x: path[i][0], y: path[i][1] });
  }
  for (let i = 0; i < path.length; i += 4)
    for (let side of [-1, 1]) {
      let [x, y] = roadside(
        i,
        side * (266 + Math.abs(sin(i * 34 + side)) * 380) + (side > 0 ? cfg.offsets[track][i] : 0),
      );
      if (i > 205 && i < 290) continue;
      if (!path.some(([u, v]) => (u - x) ** 2 + (v - y) ** 2 < 255 ** 2))
        props.push({ x, y, n: i + (side + 1) / 2 });
    }
}
let mirroring = false;
function scatter(p, c, n = 12, size = 5) {
  if ($("low").checked || mirroring) return;
  for (let i = 0; i < n && particles.length < 240; i++)
    particles.push({
      x: p.x,
      y: p.y,
      dx: (Math.random() - 0.5) * n * 10,
      dy: (Math.random() - 0.5) * n * 10,
      life: 0.65,
      c,
      size,
    });
}
function snapshot(old) {
  stamp = performance.now();
  let spectate = !me || me.finish;
  $("watch").hidden = !spectate;
  if (spectate) {
    $("watch").querySelector("span").textContent =
      "Watching " + state.players[focus % state.players.length].name;
    $("order").textContent = state.players.map((p, i) => i + 1 + " " + p.name).join(" / ");
  }
  for (let p of state.players) {
    let v = views[p.id];
    if (!v) views[p.id] = { x: p.x, y: p.y, a: p.a, w: 0, qa: p.a, qt: state.t };
    else {
      // how fast this car is turning, so its heading can keep turning smoothly between updates
      let gap = state.t - v.qt;
      if (gap > 0.01)
        v.w = gap < 0.3 && !p.dead && !p.reset
          ? Math.max(-4, Math.min(4, Math.atan2(sin(p.a - v.qa), cos(p.a - v.qa)) / gap))
          : 0;
      v.qa = p.a;
      v.qt = state.t;
      if (p.hp < v.hp) {
        v.loss = Math.round(v.hp - p.hp);
        v.impact = state.t;
        v.ix = p.x;
        v.iy = p.y;
        scatter(p, p.dead ? "#ff6038" : "#ffb135", p.dead ? 48 : 22, p.dead ? 9 : 5);
      }
      if (p.hit && !v.hit) scatter(p, "#ffe28a");
    }
    Object.assign(views[p.id], { hp: p.hp, hit: p.hit });
    if (!$("low").checked && Math.abs(p.slip) > 0.105 && p.v > 300 && marks.length < 170)
      marks.push({ x: p.x, y: p.y, a: p.a, t: state.t });
  }
  if (!old || !me) return;
  if (me.dead && !old.dead) tone(170, 0.65, 23, "sawtooth");
  if (me.item !== old.item && me.item >= 0) {
    notice = items[me.item];
    until = state.t + 1.3;
    tone(610);
    scatter(me, "#ffdd66", 17);
  }
  if (me.item < 0 && old.item >= 0) tone(old.item === 4 ? 780 : 380, 0.32, 70);
  if (me.active && !old.active) tone(320, 0.38, 1220);
  if (me.boost && !old.boost) tone(100, 0.32, 550);
  if (me.hit && !old.hit) tone(130, 0.16, 33, "square");
  if (me.damage > old.damage || me.hp < old.hp) {
    notice = me.hp < old.hp
      ? "-" + Math.round(old.hp - me.hp) + " HP"
      : "Hit! " + Math.round(me.damage - old.damage) + " damage";
    until = state.t + 1.5;
  }
  if (me.lap > old.lap) tone(720, 0.55, me.finish ? 1900 : 1100);
  if (me.finish && !old.finish) for (let c of colors) scatter(me, c, 24, 7);
}
function scenery(o, t) {
  let { x, y, n } = o,
    [base, dark, road, light, hot] = palette;
  let [sx, sy] = toScreen(x, y),
    [cx, cy] = toScreen(cam.car.x, cam.car.y);
  stand(x, y);
  if (Math.abs(sx - cx) < 85 * cam.z && sy > cy && sy - cy < 265 * cam.z * 0.68) g.globalAlpha = 0.23;
  oval(g, "#08081844", 16, 12, 60, 28);
  if (n % 13 === 0) {
    rect(g, dark, -48, -106, 7, 106);
    rect(g, dark, 41, -106, 7, 106);
    rect(g, dark, -68, -133, 136, 65);
    rect(g, hot, -65, -130, 130, 59);
    label(g, "DR // 03", 0, -89, 27, light);
  } else if (track === 1 && n % 3) {
    let h = 85 + (n % 143);
    rect(g, "#10132c", -45, -h, 90, h);
    rect(g, "#24234e", -45, -h, 22, h);
    for (let j = 20; j < h; j += 27) rect(g, j % 2 ? light : hot, -15, -j, 51, 6);
    poly(g, "#363061", -64, -h, -31, -h - 38, 34, -h - 38, 63, -h);
    rect(g, hot, -62, -h, 124, 4);
    oval(g, "#ffa35a", -42, -h + 31, 9, 16);
  } else if (track === 1) {
    rect(g, dark, -6, -84, 12, 84);
    for (let j = 0; j < 7; j++)
      oval(g, j % 2 ? "#ec659c" : "#ff9cbc", sin(j * 12) * 31, -87 + cos(j * 5) * 22, 27);
  } else if (!track && n % 17 === 0) {
    rect(g, "#71362a", -51, -65, 102, 65);
    rect(g, "#362c33", -36, -49, 72, 36);
    rect(g, "#ffd070", -65, -80, 130, 20);
    label(g, "FUEL", 0, -64, 17, dark);
    for (let i of [-38, 38]) {
      rect(g, "#ce4033", i - 8, -27, 16, 38);
      rect(g, "#fff", i - 5, -20, 10, 9);
    }
  } else if (!track && n % 11 === 0) {
    poly(g, dark, -18, 0, 0, -94, 18, 0);
    let h = sin(t * 2) * 20;
    line(g, "#482f2e", 11, -59, -92 + h, 60, -92 - h);
    rect(g, dark, 50, -98 - h, 20, 33);
    line(g, dark, 3, 60, -83 - h, 60, 0);
  } else if (!track && n % 7 === 0) {
    vehicle(g, 3, "#a15539", n);
  } else if (!track && n % 3) {
    rect(g, "#376346", -8, -90, 16, 90);
    rect(g, "#56845b", -26, -44, 52, 9);
    for (let s of [-1, 1]) rect(g, "#56845b", s * 23 - 5, -67, 10, 30);
  } else {
    let h = 42 + (n % 103);
    poly(g, dark, -64, 0, -42, -h, 28, -h, 60, 0);
    poly(g, track ? "#6b4340" : "#af5534", -64, 0, -42, -h, 5, -h, 22, -6);
    poly(g, track ? "#885142" : light, -42, -h, -13, -h - 23, 28, -h, 6, -h + 11);
    if (track === 2) {
      line(g, hot, 9, 0, -h, 12, -56, 3, -30, 15, 0);
      line(g, light, 3, 0, -h, 12, -56, 3, -30, 15, 0);
    }
  }
  g.restore();
}
function road(visible, t) {
  let [base, dark, surface, light, hot] = palette;
  g.lineJoin = "round";
  g.lineCap = "butt";
  for (let s of visible) {
    let height = 26 + Math.sin(s.i * 0.021) ** 2 * [24, 55, 105][track];
    g.save();
    g.translate(cam.sr * height, cam.cr * height);
    g.lineWidth = 416;
    g.strokeStyle = dark;
    g.stroke(s.strip);
    g.restore();
  }
  // Repeated bridge spans and piers cast shadows below the driving surface.
  for (let i = 212; i < 288; i += 6) {
    let [x, y, a] = path[i];
    if (Math.hypot(cam.x - x, cam.y - y) > 1450) continue;
    for (let d of [-194, 194]) {
      let [u, v] = roadside(i, d);
      stand(u, v);
      rect(g, dark, -15, 0, 30, 150);
      rect(g, surface, -10, 0, 9, 145);
      g.restore();
    }
  }
  for (let [w, c] of [
    [cfg.width * 2 + 32, dark],
    [414, light],
    [400, surface],
  ])
    for (let s of visible) {
      g.lineWidth = w;
      g.strokeStyle = c;
      g.stroke(s.strip);
      g.lineWidth = w - 200;
      g.strokeStyle = w === 400 ? ["#b77850", "#453662", "#504047"][track] : c;
      g.stroke(s.branch);
    }
  for (let s of visible) {
    g.setLineDash([42, 42]);
    g.lineDashOffset = -s.i * 20;
    g.lineWidth = 4;
    g.strokeStyle = "#ffffff59";
    g.stroke(s.strip);
    g.setLineDash([]);
    for (let j = s.i; j < Math.min(s.i + 16, path.length); j += 2) {
      for (let side of [-1, 1]) {
        let off = side > 0 ? cfg.offsets[track][j] : 0,
          next = side > 0 ? cfg.offsets[track][(j + 2) % path.length] : 0;
        line(
          g,
          j % 4 ? hot : "#f6ebe0",
          13,
          ...roadside(j, side * 194 + off),
          ...roadside(j + 2, side * 194 + next),
        );
        line(g, "#ffffff80", 3, ...roadside(j, side * 156 + off), ...roadside(j + 2, side * 156 + next));
      }
      let [x, y, a] = path[j];
      g.save();
      g.translate(x, y);
      g.rotate(a);
      if (j % 16 === 8)
        for (let d of [-124, 124 + cfg.offsets[track][j]])
          line(g, light, 6, -14, d - 15, 3, d, -14, d + 15);
      if (!j)
        for (let r = 0; r < 20; r++)
          for (let k = 0; k < 2; k++)
            rect(g, (r + k) % 2 ? "white" : "#14151b", k * 20 - 20, r * 20 - 200, 20, 20);
      if (track === 1) rect(g, j % 4 ? "#ff49ae22" : "#28cffe22", 0, 145 * sin(j * 23), 40, 8);
      g.restore();
    }
    g.fillStyle = dark;
    g.fill(s.fork);
    g.lineWidth = 5;
    g.strokeStyle = light;
    g.stroke(s.fork);
    if (s.i >= 208 && s.i < 288)
      for (let side of [-1, 1]) {
        for (let j = s.i; j < s.i + 16; j += 4) {
          let [x, y] = roadside(j, side * 203),
            [u, v] = roadside(j + 4, side * 203);
          line(g, dark, 9, x, y, ...lift(x, y, 29));
          line(g, light, 6, ...lift(x, y, 29), ...lift(u, v, 29));
          if (track === 1) {
            oval(g, hot, ...lift(x, y, 35), 11);
            line(g, "#52fafa33", 10, x, y, ...lift(x, y, -55));
          }
        }
      }
  }
}
function ring(radius, color, width) {
  g.beginPath();
  g.arc(0, 0, radius, 0, 2 * Math.PI);
  g.strokeStyle = color;
  g.lineWidth = width;
  g.stroke();
}

function pulse(p) {
  const [x, y, radius, kind] = p.pulse;
  const color = {emp: "#b989ff", shock: "#ff9c37", blast: "#58edff"}[kind];
  const progress = 1 - p.wave / 0.6;
  g.save();
  g.translate(x, y);
  g.globalAlpha = 1 - progress;
  ring(radius, color, 2);
  const r = radius * (1 - (1 - progress) ** 3);
  ring(r, color + "55", 28);
  ring(r, color, 7);
  ring(r * 0.86, "#ffffff", 2);
  if (!$("low").checked) {
    for (let i = 0; i < 24; i++) {
      g.rotate(Math.PI / 12);
      if (kind === "emp") line(g, color, 4, r, 0, r * .68, 18, r * .74, -8, r * .42, 4);
      else line(g, color, 4, r * .7, 0, r, 0);
    }
  }
  g.restore();
}

function weapon(k, x, y, a, t) {
  g.save();
  g.translate(x, y);
  g.rotate(a);
  if (k === 0) {
    const tail = -66 - 16 * sin(t * 50);
    poly(g, "#ff5c2344", -8, -10, tail * 1.6, 0, -8, 10);
    poly(g, "#ff932e", -8, -6, tail, 0, -8, 6);
    poly(g, "#fff9b4", -8, -4, tail * .6, 0, -8, 4);
    poly(g, "#f34533", -17, -13, 2, 0, -17, 13);
    rect(g, "#f9feff", -14, -6, 25, 12);
    poly(g, "#ff4328", 10, -6, 22, 0, 10, 6);
  } else if (k === 1) {
    oval(g, "#090a17dc", 0, 0, 55, 42);
    for (let i = 0; i < 6; i++) {
      g.rotate(Math.PI / 3);
      oval(g, "#10111e", 35, 0, 18 + sin(t * 4 + i) * 4, 18);
      oval(g, i % 2 ? "#914af580" : "#47e0ee70", 29, 0, 3, 9);
    }
  } else {
    ring(44 + 12 * sin(t * 7), "#ff534388", 3);
    oval(g, "#1b1721", 0, 0, 24);
    ring(20, "#ff5137", 4);
    for (let i = 0; i < 6; i++) {
      g.rotate(Math.PI / 3);
      rect(g, "#ffb338", 16, -3, 10, 6);
    }
    oval(g, "#ff4026", 0, 0, 13);
    oval(g, "#fff8ae", 0, 0, 6 + 4 * sin(t * 14));
  }
  g.restore();
}

function drawCar(p, t) {
  let v = views[p.id];
  const age = state.t - v.impact;
  if (age < .85) {
    stand(v.ix, v.iy);
    if (age < .45) {
      g.globalAlpha = 1 - age / .45;
      const r = (p.dead ? 300 : 165) * age;
      ring(r, "#ff8534", 12);
      ring(r * .8, "#fff6b8", 5);
      if (p.dead) oval(g, "#ff5b2e99", 0, 0, r * .75);
    }
    g.scale(1, 1 / .68);
    g.globalAlpha = Math.min(1, (.85 - age) * 4);
    label(g, "-" + v.loss, 1, -82 - age * 70, 25, "#180911");
    label(g, "-" + v.loss, 0, -84 - age * 70, 25, "#ffb34f");
    g.restore();
  }
  if (p.dead || p.reset || (!p.online && p !== me)) return;
  if (!track && p.v > 120 && !$("low").checked) {
    let [x, y, a] = path[((Math.round(p.s) % path.length) + path.length) % path.length];
    if (Math.abs((p.y - y) * cos(a) - (p.x - x) * sin(a)) > 150) scatter(v, "#e9b372", 2, 10);
  }
  stand(v.x, v.y);
  if (p.guard || p.shield || p.active) {
    let c = p.guard ? "#fff" : p.shield ? "#4afaff" : colors[p.id];
    oval(g, c + (c.length === 4 ? "3" : "33"), 0, 0, 52);
    g.strokeStyle = c;
    g.lineWidth = 3;
    g.stroke();
  }
  if (Math.abs(p.slip) > 0.09 || p.boost) {
    if (Math.random() < 0.6) scatter(v, p.boost ? "#87edff" : "#dfd5c6", 2, 8);
  }
  vehicle(
    g,
    p.car,
    colors[p.id],
    cam.fx < 0 ? Math.PI - v.a - cam.r : v.a + cam.r,
    p.boost || (!p.car && p.active),
    p.v < 0 || (p === me && keys.has("s")),
    t * p.v,
  );
  g.scale(1, 1 / 0.68);
  rect(g, "#0a0f19dd", -85, -70, 170, 25);
  label(g, p.id + 1 + " " + p.name, 0, -52, 16, colors[p.id]);
  rect(g, "#531d27", -50, -45, 100, 6);
  rect(g, "#7cfa91", -50, -45, p.hp, 6);
  g.restore();
}
function raceFrame(t, dt) {
  let ps = state.players,
    p = me && !me.finish ? me : ps[focus % ps.length];
  if (!p) return;
  let W = world.width,
    H = world.height,
    z = Math.min(1.28, Math.max(0.56, Math.min(W / 1340, H / 760)));
  for (let q of ps) {
    // the car the camera follows is drawn slightly ahead of the last update (position and heading),
    // so it moves and turns evenly between the server's 20 updates a second
    let v = views[q.id],
      lead = q === p && !q.dead ? Math.min(0.09, (performance.now() - stamp) / 1000 + 0.032) : 0;
    let f = Math.hypot(q.x - v.x, q.y - v.y) > 145 ? 1 : 1 - Math.exp(-dt * (q === p ? 27 : 16));
    let a = q.a + lead * (v.w || 0);
    v.x += (q.x + lead * q.v * cos(a) - v.x) * f;
    v.y += (q.y + lead * q.v * sin(a) - v.y) * f;
    v.a += Math.atan2(sin(a - v.a), cos(a - v.a)) * f;
  }
  let car = views[p.id],
    chase = !$("topdown").checked;
  if (!cam || cam.car !== car) cam = { x: car.x, y: car.y, car, r: chase ? -Math.PI / 2 - car.a : 0, away: 0 };
  if (chase) {
    // Default camera, above and behind the car, a bit below the middle of the screen so the road
    // behind stays in view. To keep the view steady it does not turn with the steering or follow
    // every bend: it holds one of four directions (up, down, left, right along the map) and only
    // makes a slow, smooth quarter turn (just under a second) when the road has swung more than
    // about 65 degrees away from it.
    // So most of the time the view is perfectly still and the road ahead points roughly up.
    // If the car ends up facing the wrong way for a moment, the view turns round behind it.
    let spacing = Math.hypot(path[1][0] - path[0][0], path[1][1] - path[0][1]) || 20,
      road = trackAngle(p.s + (Math.max(0, p.v) * 0.3) / spacing),
      facing = cos(car.a - trackAngle(p.s)),
      quarter = (a) => Math.round(a / (Math.PI / 2)) * (Math.PI / 2);
    cam.away = facing < -0.34 ? cam.away + dt : 0;
    let dir = cam.away > 0.6 ? car.a : road,
      jump = cam.q == null || p.dead || p.reset || Math.hypot(car.x - cam.x, car.y - cam.y) > 145;
    if (jump || Math.abs(Math.atan2(sin(dir - cam.q), cos(dir - cam.q))) > 1.13) {
      let q = quarter(dir);
      if (q !== cam.q) Object.assign(cam, { q, from: cam.r, k: 0 });
    }
    let want = -Math.PI / 2 - cam.q;
    if (jump) Object.assign(cam, { r: want, from: want, k: 1 });
    else {
      // ease in and out: starts gently, ends gently
      cam.k = Math.min(1, cam.k + dt / 0.9);
      let e = cam.k * cam.k * (3 - 2 * cam.k);
      cam.r = cam.from + Math.atan2(sin(want - cam.from), cos(want - cam.from)) * e;
    }
    cam.x = car.x;
    cam.y = car.y;
  } else {
    // V: fixed top-down camera, north up, looking ahead of the car
    cam.r += Math.atan2(sin(-cam.r), cos(-cam.r)) * (1 - Math.exp(-dt * 6));
    cam.x += (car.x + cos(car.a) * p.v * 0.28 - cam.x) * (1 - Math.exp(-dt * 7));
    cam.y += (car.y + sin(car.a) * p.v * 0.28 - cam.y) * (1 - Math.exp(-dt * 7));
  }
  Object.assign(cam, { ax: W / 2, ay: chase ? H * 0.64 : H / 2, z, fx: 1, view: [0, 0, W, H] });
  drawWorld(t, dt, car);
  if (!$("low").checked)
    for (let i = 0; i < 42; i++)
      rect(
        g,
        track === 1 ? "#ff91cba0" : "#ffcb7866",
        (i * 271 + 30 * t) % W,
        (H + ((i * 193 + (track === 2 ? -45 : 36) * t) % H)) % H,
        4,
        3,
      );
  if (!p.dead) mirror(t, car, W, z);
  hud(p, W, H);
}

// Draws the track, scenery and cars as seen by cam, inside cam.view on screen.
// Called once for the main view and once more, mirrored, for the rear-view mirror.
function drawWorld(t, dt, car) {
  let ps = state.players,
    { ax, ay, z, fx } = cam,
    [vx, vy, vw, vh] = cam.view,
    zy = z * 0.68,
    cr = cos(cam.r),
    sr = sin(cam.r);
  Object.assign(cam, { cr, sr });
  let depth = (o) => (o.x - cam.x) * sr + (o.y - cam.y) * cr,
    near = (o) => {
      let dx = o.x - cam.x,
        dy = o.y - cam.y,
        sx = ax + fx * (dx * cr - dy * sr) * z,
        sy = ay + (dx * sr + dy * cr) * zy;
      return Math.abs(sx - vx - vw / 2) < vw / 2 + 390 * z && sy > vy - 420 * zy && sy < vy + vh + 420 * zy;
    };
  rect(g, palette[0], vx, vy, vw, vh);
  g.save();
  g.translate(ax, ay);
  g.scale(fx * z, zy);
  g.rotate(cam.r);
  g.translate(-cam.x, -cam.y);
  for (let x = Math.floor(cam.x / 300) * 300 - 1500; x < cam.x + 1700; x += 300) {
    if (track === 2) {
      let y = cam.y - 1400;
      for (let i = 0; i < 3; i++)
        line(g, ["#a42c1d", "#fa5219", "#ffb72d"][i], [85, 55, 12][i], x, y, x + sin(t) * 18, y + 2800);
    }
    for (let y = Math.floor(cam.y / 100) * 100 - 1200; y < cam.y + 1300; y += 100)
      oval(g, "#080a161f", x + sin(x + y) * 110, y, 35, 10);
  }
  road(sections.filter(near), t);
  if (!mirroring) marks = marks.filter((m) => state.t - m.t < 2);
  for (let m of marks)
    if (near(m)) {
      g.save();
      g.translate(m.x, m.y);
      g.rotate(m.a);
      g.globalAlpha = 0.44 * (1 - (state.t - m.t) / 2);
      for (let y of [-15, 15]) rect(g, "#141518", -35, y, 31, 4);
      g.restore();
    }
  // Raised canyon arch, tunnel lighting or stone bridge gates.
  for (let i = 220; i < 280; i += 12) {
    let [x, y, a] = path[i];
    if (Math.hypot(cam.x - x, cam.y - y) > 1350) continue;
    let [u, v] = roadside(i, -215),
      [r, s] = roadside(i, 215);
    line(g, "#08091444", track === 1 ? 250 : 42, u, v, r, s);
    for (let [xx, yy] of [
      [u, v],
      [r, s],
    ])
      line(g, palette[1], 32, xx, yy, ...lift(xx, yy, 105));
    g.globalAlpha = Math.hypot(x - car.x, y - car.y) < 340 ? 0.18 : 0.8;
    line(g, palette[1], track === 1 ? 80 : 34, ...lift(u, v, 100), ...lift(r, s, 100));
    line(g, palette[3], 6, ...lift(u, v, 103), ...lift(r, s, 103));
    g.globalAlpha = 1;
  }
  cfg.boxes[track].forEach(([x, y], i) => {
    if (!near({ x, y }) || state.used.includes(i)) return;
    stand(x, y);
    oval(g, "#0005", 0, 0, 24, 10);
    g.translate(0, -21 + 6 * sin(t * 4 + i));
    g.scale(1, 1.4);
    g.rotate(0.14 * sin(t * 3 + i));
    rect(g, "#fff6a8", -18, -18, 36, 36);
    rect(g, "#e58216", -15, -15, 30, 30);
    label(g, "?", 0, 10, 29);
    g.restore();
  });
  for (let q of ps) if (q.pulse) pulse(q);
  for (let [k, x, y, , a] of state.objects)
    if (near({ x, y })) weapon(k, x, y, a, t);
  for (let o of particles) {
    if (!mirroring) {
      o.life -= dt;
      o.x += o.dx * dt;
      o.y += o.dy * dt;
    }
    g.globalAlpha = Math.max(0, o.life);
    oval(g, o.c, o.x, o.y, o.size);
  }
  if (!mirroring) particles = particles.filter((o) => o.life > 0);
  g.globalAlpha = 1;
  for (let o of (mirroring && $("low").checked ? [] : props)
    .filter(near)
    .concat(ps.filter(near))
    .sort((a, b) => depth(a) - depth(b)))
    o.id == null ? scenery(o, t) : drawCar(o, t);
  g.restore();
}

// Rear-view mirror at the top of the screen: the road behind the car, further back than the main
// view shows, flipped left-to-right like a real mirror (a car behind you on the left shows on the left).
function mirror(t, car, W, z) {
  let k = Math.min(1, W / 805),
    mw = 300 * k,
    mh = 104 * k,
    mx = W / 2 - mw / 2,
    my = 70 * k,
    zm = z * 0.36,
    main = cam;
  g.save();
  g.beginPath();
  g.roundRect(mx, my, mw, mh, 14 * k);
  g.clip();
  // looking back: turned half round from the main view, mirrored, car just below the bottom edge
  cam = { ...main, r: main.r + Math.PI, fx: -1, z: zm, x: car.x, y: car.y, ax: W / 2, ay: my + mh + 110 * zm * 0.68, view: [mx, my, mw, mh] };
  mirroring = true;
  try {
    drawWorld(t, 0, car);
  } finally {
    mirroring = false;
    cam = main;
    g.restore();
  }
  g.save();
  g.beginPath();
  g.roundRect(mx, my, mw, mh, 14 * k);
  g.lineWidth = 5 * k;
  g.strokeStyle = "#0d111c";
  g.stroke();
  g.lineWidth = 1.5 * k;
  g.strokeStyle = "#ffffff55";
  g.stroke();
  g.restore();
}
