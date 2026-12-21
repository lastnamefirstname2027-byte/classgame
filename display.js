function icon(ctx, index, x, y, c) {
  const shapes = [
    "M-12 12L-8 1L9 -12L12 -12L12 -8L0 6Z M-5 7L-10 12",
    "M0 -14Q19 10 0 12Q-19 10 0 -14Z",
    "M-13 8H13L9 0H-9Z M0 0V-10 M-5 -10H5",
    "M-12 0H12 M0 -12V12",
    "M0 -12L11 -8V0Q10 8 0 13Q-10 8 -11 0V-8Z",
    "M-5 -12H5V-7H8V12H-8V-7H-5Z",
    "M4 -12L-9 2H0L-4 13L10 -3H2Z",
    "M-3 -7L-12 0L-3 7 M3 -7L12 0L3 7",
    "M-12 -10L-2 0L-12 10 M0 -10L10 0L0 10",
    "M-11 10V-11H-6V-5H6V-11H11V10Z",
    "M-12 10L-5 -11L0 5L7 -11L12 10",
    "M-14 0H-6L-2 -10L3 10L7 0H14",
    "M-11 12Q8 4 -8 -12 M1 12Q20 4 4 -12",
  ];
  ctx.save();
  ctx.translate(x, y);
  ctx.strokeStyle = c;
  ctx.lineWidth = 3;
  ctx.stroke(new Path2D(shapes[index]));
  ctx.restore();
}
function hud(p, W, H) {
  let ps = state.players,
    panel = "#0d111cee",
    cyan = "#47ebff",
    orange = "#ff9856",
    mid = W / 2;
  let scale = Math.min(1, W / 805);
  g.save();
  g.scale(scale, scale);
  W /= scale;
  H /= scale;
  mid = W / 2;
  rect(g, panel, 16, 16, 174, 72);
  label(g, ps.indexOf(p) + 1 + " / " + ps.length, 60, 61, 27);
  label(g, "LAP " + Math.min(3, p.lap + 1) + "/3", 142, 59, 17, orange);
  rect(g, panel, mid - 87, 16, 174, 46);
  label(g, clock(state.t), mid, 48, 26);
  rect(g, panel, W - 222, 16, 206, 166);
  mini(g, track, W - 119, 99, 186, ps);
  rect(g, panel, 16, H - 134, 205, 118);
  label(g, Math.round(Math.abs(p.v) * 0.32) + " km/h", 32, H - 96, 28, "white", "left");
  for (let [i, name, val, c] of [
    [0, "HP", p.hp, "#88ed94"],
    [1, "N2O", p.fuel, cyan],
  ]) {
    let y = H - 74 + i * 26;
    label(g, name, 32, y + 11, 14, c, "left");
    rect(g, "#353848", 74, y, 130, 11);
    rect(g, c, 74, y, val * 1.3, 11);
    if (!i) {
      rect(g, panel, 177, y - 2, 28, 15);
      label(g, Math.ceil(val), 191, y + 10, 12, "#fff");
    }
  }
  for (let i of [0, 1]) {
    let y = H - 138 + i * 63,
      x = W - 262,
      c = i ? orange : cyan;
    rect(g, panel, x, y, 246, 59);
    label(g, i ? "Q" : "E", x + 19, y + 36, 19, c);
    if (i || p.item >= 0) icon(g, i ? p.car + 8 : p.item, x + 52, y + 29, c);
    label(g, i ? powers[p.car] : items[p.item] || "Empty", x + 80, y + 24, 17, "white", "left");
    label(
      g,
      i ? (p.active ? "Active" : p.cd ? Math.ceil(p.cd) + "s" : "Ready") : tips[p.item] || "Mystery box",
      x + 80,
      y + 44,
      13,
      c,
      "left",
    );
    if (i) rect(g, c, x, y + 56, 246 * (1 - p.cd / 20), 3);
  }
  let msg = p.dead
    ? "Respawn " + p.dead.toFixed(1) + "s"
    : p.reset
      ? "Resetting"
      : p.wrong
        ? "WRONG WAY"
        : state.objects.some((o) => o[3] === p.id)
          ? "Missile incoming"
          : p.emp
            ? "EMP"
            : p.oil
              ? "Oil slick"
              : state.t < 3
                ? "Weapons in " + Math.ceil(3 - state.t) + "s"
                : ps[0].finish
                  ? ps[0].name + " wins / " + state.left + "s"
                  : until > state.t
                    ? notice
                    : p.lap === 2
                      ? "FINAL LAP"
                      : state.left < 30
                        ? state.left + "s left"
                        : "";
  if (!p.dead && !p.finish && state.t >= 3) {
    if (p.miss) msg = "No exposed target in range";
    if (until > state.t && (notice.startsWith("Hit!") || notice.startsWith("-"))) msg = notice;
  }
  if (msg) {
    let y = p.dead ? 74 : 184; // below the rear-view mirror while it's showing
    rect(g, panel, mid - 160, y, 320, 40);
    label(g, msg, mid, y + 27, 20, orange);
  }
  if (state.feed) {
    rect(g, panel, 16, 98, 300, 31);
    label(g, state.feed, 26, 119, 15, "white", "left");
  }
  g.restore();
  if (gain) {
    gain.gain.value =
      $("mute").checked || p.dead || !state || ws.readyState !== 1 ? 0 : $("volume").value * 0.00042;
    engine.frequency.value = 42 + Math.abs(p.v) * 0.19 + p.boost * 35;
    if (Math.abs(p.slip) > 0.14 && Math.random() < 0.08) tone(440, 0.12, 220, "sawtooth");
  }
}
let last = 0;
function frame(now) {
  let t = now / 1000,
    dt = Math.min(0.07, t - last);
  last = t;
  if (state?.phase === "race") {
    if (world.width !== innerWidth || world.height !== innerHeight) {
      world.width = innerWidth;
      world.height = innerHeight;
    }
    raceFrame(t, dt);
  } else if (state?.phase === "lobby" && !state.count) {
    let ctx = $("show").getContext("2d"),
      c = colors[me?.id ?? 0];
    rect(ctx, "#11151d", 0, 0, 900, 300);
    for (let i = -3; i < 25; i++) {
      let x = i * 60 + ((t * 65) % 60);
      line(ctx, "#252b36", 2, x, 0, x - 190, 300);
    }
    for (let i = 0; i < 6; i++) {
      let y = 55 + i * 40;
      rect(ctx, i === 2 ? c : "#ffffff26", 0, y, 320 + i * 26, 5);
    }
    label(ctx, "0" + (selected + 1), 795, 222, 190, "#222834");
    ctx.save();
    ctx.translate(436, 190);
    ctx.scale(6, 4.2);
    vehicle(ctx, selected, c, -0.38 + 0.16 * sin(t), false, false, t * 10);
    ctx.restore();
  }
  requestAnimationFrame(frame);
}
connect();
requestAnimationFrame(frame);
