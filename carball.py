"""Car Soccer: WebSocket lobby + server-side physics. Standard library only."""
import base64
import hashlib
import json
import math
import random
import re
import socket
import struct
import sys
import threading
import time

import halloffame

GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
BR, CR = 22, 28                # ball / car radius
DEMO_SPEED, DEMO_RESPAWN = 540, 2.0   # ram an opponent this fast (needs boost) and they're wrecked for 2 s
TICK = 1 / 30
MATCH_SECS, COUNTDOWN, GOAL_PAUSE, OVER_SECS = 180, 5, 2.5, 8
MODES = (1, 2, 4)              # players per team (1v1, 2v2, 4v4)
# pitch width, height and goal mouth for each mode: bigger teams get a bigger pitch
DIMS = {1: (1200, 700, 240), 2: (1500, 860, 290), 4: (1900, 1060, 340)}
# kickoff spots as fractions of the pitch, measured from your own goal
FORMATION = {1: [(.25, .5)], 2: [(.2, .3), (.2, .7)], 4: [(.07, .5), (.22, .22), (.22, .78), (.36, .5)]}
SEQ = [0]                      # tick counter sent with every state, so browsers can interpolate on time

LOCK = threading.RLock()
ROOMS = {}
CLIENTS = set()      # every connected page (for the lobby-wide chat)
GCHAT = []           # last messages of the lobby-wide chat
_rid = [0]


def clean(v):
    return re.sub(r"[^\w \-]", "", str(v)).strip().upper()[:12]


class Client:
    def __init__(self, handler):
        self.h = handler
        self.last = 0.0
        self.dead = False
        self.name = "GUEST"
        self.room = None
        self.p = None
        self.lock = threading.Lock()

    def raw(self, head, data=b""):
        if self.dead:
            return
        try:
            with self.lock:
                self.h.wfile.write(head + data)
                self.h.wfile.flush()
        except OSError:
            # A stuck or vanished PC must never block the game loop: drop it.
            self.dead = True
            try:
                self.h.connection.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def send(self, obj):
        data = json.dumps(obj, separators=(",", ":")).encode()
        n = len(data)
        if n < 126:
            head = bytes([0x81, n])
        elif n < 65536:
            head = bytes([0x81, 126]) + struct.pack(">H", n)
        else:
            head = bytes([0x81, 127]) + struct.pack(">Q", n)
        self.raw(head, data)


class Room:
    def __init__(self, n):
        _rid[0] += 1
        self.id, self.n = _rid[0], n
        self.W, self.H, self.GH = DIMS[n]
        self.CY = self.H / 2
        self.touch, self.scorer = None, ""
        self.events = []              # demolitions since the last state message
        self.clock = 0.0
        self.players, self.pid = [], 0
        self.chat = []
        self.phase = "lobby"          # lobby -> countdown -> play -> over -> lobby
        self.reset_match()

    # ---------- lobby ----------
    def reset_match(self):
        self.score = [0, 0]
        self.time = MATCH_SECS
        self.ot = False
        self.freeze = 0.0
        self.cd = 0.0
        self.win = -1
        self.ball = {"x": self.W / 2, "y": self.CY, "vx": 0.0, "vy": 0.0}

    def say(self, name, team, text):
        entry = [name, team, text]
        self.chat = (self.chat + [entry])[-30:]
        for p in self.humans():
            p["c"].send({"t": "chat", "h": [entry]})

    def humans(self):
        return [p for p in self.players if not p["bot"]]

    def count(self, t):
        return sum(1 for p in self.players if p["team"] == t)

    def new_player(self, team, name, c=None):
        self.pid += 1
        p = {"id": self.pid, "name": name, "team": team, "bot": c is None, "c": c,
             "x": 0.0, "y": 0.0, "a": 0.0, "vx": 0.0, "vy": 0.0, "boost": 100.0, "inp": (0, 0, 0), "dead": 0.0, "demos": 0,
             "aimy": 0.0, "aim_t": 0.0, "stuck": 0.0, "back": 0.0, "back_st": 0}
        self.players.append(p)
        return p

    def add(self, c):
        team = 0 if self.count(0) <= self.count(1) else 1
        c.room, c.p = self, self.new_player(team, c.name, c)
        c.send({"t": "chat", "h": self.chat})
        self.say("", -1, c.name + " joined")
        self.lobby_changed()

    def lobby_changed(self):
        if self.phase != "lobby":
            return
        self.send_lobby()               # everyone, including whoever just filled it, learns their id and team
        if len(self.players) == 2 * self.n:
            self.start_countdown()      # lobby is full -> match starts

    def send_lobby(self):
        hum = self.humans()
        host = hum[0]["id"] if hum else 0
        ps = [[p["id"], p["name"], p["team"], p["bot"]] for p in self.players]
        for p in hum:
            p["c"].send({"t": "lobby", "mode": self.n, "need": 2 * self.n,
                         "you": p["id"], "host": host, "ps": ps})

    def switch(self, c, team):
        if self.phase == "lobby" and team in (0, 1) and c.p["team"] != team and self.count(team) < self.n:
            c.p["team"] = team
            self.send_lobby()

    def fill_bots(self):
        if self.phase != "lobby":
            return
        for t in (0, 1):
            while self.count(t) < self.n:
                self.new_player(t, "BOT")
        self.start_countdown()

    def remove(self, c):
        p = c.p
        name = p["name"]
        if self.phase in ("lobby", "countdown"):
            self.players.remove(p)
            if self.phase == "countdown":       # someone left before kickoff: back to waiting
                self.players = [q for q in self.players if not q["bot"]]
                self.phase = "lobby"
        else:                                    # mid-match: a bot takes over the car
            p["bot"], p["c"], p["name"] = True, None, "BOT"
        self.say("", -1, name + " left")
        if not self.humans():
            ROOMS.pop(self.id, None)
        elif self.phase == "lobby":
            self.send_lobby()

    # ---------- match flow ----------
    def start_countdown(self):
        self.reset_match()
        for p in self.players:
            p["boost"] = 100.0
        self.kickoff()
        self.phase, self.cd = "countdown", COUNTDOWN

    def kickoff(self):
        W, H = self.W, self.H
        self.ball = {"x": W / 2, "y": self.CY, "vx": 0.0, "vy": 0.0}
        self.touch = None
        form = FORMATION[self.n]
        cnt = [0, 0]
        for p in self.players:
            i = cnt[p["team"]]
            cnt[p["team"]] += 1
            fx, fy = form[i % len(form)]
            x, a = W * fx, 0.0
            if p["team"] == 1:
                x, a = W - x, math.pi
            # Clients send changes only, so preserve keys held through kickoff.
            p.update(x=x, y=H * fy, a=a, vx=0.0, vy=0.0, dead=0.0)

    def goal(self, team):
        t = self.touch
        if t is None:
            self.scorer = ""
        elif t["team"] == team:
            self.scorer = t["name"]
            if not t["bot"]:
                halloffame.add("soccer", "goals", t["name"])
        else:
            self.scorer = "Own goal by " + t["name"]
        self.score[team] += 1
        if self.ot:
            self.finish()
        else:
            self.freeze = GOAL_PAUSE

    def finish(self):
        self.phase, self.cd, self.freeze = "over", OVER_SECS, 0.0
        self.win = 0 if self.score[0] > self.score[1] else 1
        for p in self.humans():
            if p["team"] == self.win:
                halloffame.add("soccer", "wins", p["name"])

    def back_to_lobby(self):
        self.players = [p for p in self.players if not p["bot"]]
        self.phase = "lobby"
        self.reset_match()
        if not self.players:
            ROOMS.pop(self.id, None)
        else:
            self.lobby_changed()

    def step(self, dt):
        if self.phase == "countdown":
            self.cd -= dt
            if self.cd <= 0:
                self.phase = "play"
        elif self.phase == "play":
            if self.freeze > 0:
                self.freeze -= dt
                if self.freeze <= 0:
                    self.kickoff()
                return
            if not self.ot:
                self.time -= dt
                if self.time <= 0:
                    if self.score[0] == self.score[1]:
                        self.ot, self.time = True, 0
                    else:
                        return self.finish()
            for _ in range(2):
                if self.freeze > 0 or self.phase != "play":
                    break
                self.physics(dt / 2)
        elif self.phase == "over":
            self.cd -= dt
            if self.cd <= 0:
                self.back_to_lobby()

    # ---------- physics ----------
    def physics(self, dt):
        W, H, CY, GH = self.W, self.H, self.CY, self.GH
        P, b = self.players, self.ball
        self.clock += dt
        for p in P:
            if p["dead"] > 0:
                p["dead"] -= dt
                if p["dead"] <= 0:
                    self.respawn(p)
                continue
            if p["bot"]:
                self.bot_ai(p, dt)
            th, st, bo = p["inp"]
            boosting = bool(bo) and p["boost"] > 0
            if boosting:
                th = 1
            ca, sa = math.cos(p["a"]), math.sin(p["a"])
            fv = p["vx"] * ca + p["vy"] * sa           # speed along heading
            lv = -p["vx"] * sa + p["vy"] * ca          # sideways slide
            acc = 1300 if boosting else 650 * th
            if th and fv * th < 0:
                acc *= 2                               # braking
            fv += acc * dt
            if not th:
                fv *= math.exp(-1.6 * dt)
            top = 600 if boosting else 400
            if fv > top:
                fv = max(top, fv - 700 * dt)
            fv = max(fv, -220)
            lv *= math.exp(-7 * dt)
            p["boost"] = max(0.0, p["boost"] - 40 * dt) if boosting else min(100.0, p["boost"] + 8 * dt)
            p["a"] += st * 2.8 * max(-1, min(1, fv / 160)) * dt
            ca, sa = math.cos(p["a"]), math.sin(p["a"])
            p["vx"], p["vy"] = fv * ca - lv * sa, fv * sa + lv * ca
            p["x"] += p["vx"] * dt
            p["y"] += p["vy"] * dt
            if p["x"] < CR:
                p["x"], p["vx"] = CR, abs(p["vx"]) * .3
            elif p["x"] > W - CR:
                p["x"], p["vx"] = W - CR, -abs(p["vx"]) * .3
            if p["y"] < CR:
                p["y"], p["vy"] = CR, abs(p["vy"]) * .3
            elif p["y"] > H - CR:
                p["y"], p["vy"] = H - CR, -abs(p["vy"]) * .3

        for i in range(len(P)):                        # car vs car
            for j in range(i + 1, len(P)):
                a, c = P[i], P[j]
                if a["dead"] > 0 or c["dead"] > 0:
                    continue
                dx, dy = c["x"] - a["x"], c["y"] - a["y"]
                d = math.hypot(dx, dy) or .01
                if d < 2 * CR:
                    nx, ny, o = dx / d, dy / d, (2 * CR - d) / 2
                    if a["team"] != c["team"] and (self.demolish(a, c, nx, ny) or self.demolish(c, a, -nx, -ny)):
                        continue
                    a["x"] -= nx * o; a["y"] -= ny * o
                    c["x"] += nx * o; c["y"] += ny * o
                    rv = (c["vx"] - a["vx"]) * nx + (c["vy"] - a["vy"]) * ny
                    if rv < 0:
                        j_ = -1.5 * rv / 2
                        a["vx"] -= j_ * nx; a["vy"] -= j_ * ny
                        c["vx"] += j_ * nx; c["vy"] += j_ * ny

        k = math.exp(-.5 * dt)                         # ball
        b["vx"] *= k
        b["vy"] *= k
        # curved walls: near a wall the floor tilts up, so a resting ball rolls back into play
        ramp = 60
        if b["y"] < ramp:
            b["vy"] += 420 * (1 - b["y"] / ramp) * dt
        elif b["y"] > H - ramp:
            b["vy"] -= 420 * (1 - (H - b["y"]) / ramp) * dt
        if abs(b["y"] - CY) >= GH / 2:                 # side walls (not in front of the goal mouth)
            if b["x"] < ramp:
                b["vx"] += 420 * (1 - b["x"] / ramp) * dt
            elif b["x"] > W - ramp:
                b["vx"] -= 420 * (1 - (W - b["x"]) / ramp) * dt
        sp = math.hypot(b["vx"], b["vy"])
        if sp > 1100:
            b["vx"] *= 1100 / sp
            b["vy"] *= 1100 / sp
        b["x"] += b["vx"] * dt
        b["y"] += b["vy"] * dt

        for p in P:                                    # car vs ball
            if p["dead"] > 0:
                continue
            dx, dy = b["x"] - p["x"], b["y"] - p["y"]
            d = math.hypot(dx, dy) or .01
            md = CR + BR
            if d < md:
                nx, ny = dx / d, dy / d
                b["x"] += nx * (md - d)
                b["y"] += ny * (md - d)
                rv = (b["vx"] - p["vx"]) * nx + (b["vy"] - p["vy"]) * ny
                if rv < 0:
                    self.touch = p                      # last car to hit the ball gets the goal
                    j = -1.8 * rv / (1 + 1 / 3)        # ball mass 1, car mass 3
                    b["vx"] += j * nx; b["vy"] += j * ny
                    p["vx"] -= j * nx / 3; p["vy"] -= j * ny / 3

        if b["y"] < BR:
            b["y"], b["vy"] = BR, abs(b["vy"]) * .85
        elif b["y"] > H - BR:
            b["y"], b["vy"] = H - BR, -abs(b["vy"]) * .85
        if abs(b["y"] - CY) >= GH / 2 - BR * .5:       # outside the goal mouth -> solid walls
            if b["x"] < BR:
                b["x"], b["vx"] = BR, abs(b["vx"]) * .85
            elif b["x"] > W - BR:
                b["x"], b["vx"] = W - BR, -abs(b["vx"]) * .85
        if b["x"] < -BR:
            self.goal(1)                               # team 0 defends the left goal
        elif b["x"] > W + BR:
            self.goal(0)

    def demolish(self, att, vic, nx, ny):
        """att hits vic, (nx, ny) pointing from att to vic: wreck vic if att is going flat out, head on."""
        sp = math.hypot(att["vx"], att["vy"])
        if sp < DEMO_SPEED or att["vx"] * nx + att["vy"] * ny < .7 * sp:
            return False
        vic["dead"] = DEMO_RESPAWN
        att["demos"] += 1
        self.events.append([vic["id"], att["id"], round(vic["x"], 1), round(vic["y"], 1)])
        self.say("", -1, att["name"] + " demolished " + vic["name"])
        if not att["bot"]:
            halloffame.add("soccer", "demos", att["name"])
        return True

    def respawn(self, p):
        """Back in play in front of your own goal, facing up the pitch, with some boost."""
        own = p["team"] == 0
        p.update(x=self.W * (.07 if own else .93), y=self.CY + random.uniform(-.25, .25) * self.GH,
                 a=0.0 if own else math.pi, vx=0.0, vy=0.0, dead=0.0, boost=max(p["boost"], 50.0))

    def bot_ai(self, p, dt):
        W, H, CY, GH = self.W, self.H, self.CY, self.GH
        b, team = self.ball, p["team"]
        goal_x, own_x = (W, 0) if team == 0 else (0, W)
        side = 1 if team == 0 else -1
        mates = sorted((q for q in self.players if q["team"] == team),
                       key=lambda q: (q["x"] - b["x"]) ** 2 + (q["y"] - b["y"]) ** 2)
        role = mates.index(p)
        near_ball = math.hypot(b["x"] - p["x"], b["y"] - p["y"]) < 200
        attacker = role == 0 or near_ball              # anyone close to the ball clears it instead of parking
        support = self.n == 4 and role == 1 and not attacker
        if attacker:                                   # get behind the ball, then push it at the goal
            if p["back"] > self.clock:                 # unsticking: reverse away in an arc, then come again
                p["inp"] = (-1, p["back_st"], 0)
                return
            if self.clock > p["aim_t"]:                # aim at a different part of the goal now and then
                p["aimy"], p["aim_t"] = random.uniform(-.3, .3) * GH, self.clock + random.uniform(2, 4)
            dx, dy = b["x"] - goal_x, b["y"] - (CY + p["aimy"])
            d = math.hypot(dx, dy) or 1
            tx = min(max(b["x"] + dx / d * 70, CR), W - CR)
            ty = min(max(b["y"] + dy / d * 70, CR), H - CR)
            if math.hypot(p["x"] - tx, p["y"] - ty) < 90:
                tx, ty = b["x"], b["y"]
            # pinned against the ball (head-on with another car, or on a wall)? back off for a moment
            if math.hypot(b["vx"], b["vy"]) < 40 and math.hypot(b["x"] - p["x"], b["y"] - p["y"]) < CR + BR + 30:
                p["stuck"] += dt
            else:
                p["stuck"] = max(0.0, p["stuck"] - dt)
            if p["stuck"] > .9:
                p["stuck"], p["back"], p["back_st"] = 0.0, self.clock + random.uniform(.5, .9), random.choice((-1, 1))
        elif support:                                  # 4v4: one car follows the play a little behind the ball
            tx = min(max(b["x"] - side * 280, CR), W - CR)
            ty = min(max((b["y"] + CY) / 2, CR), H - CR)
        else:                                          # the rest guard the goal, spread across it
            first = 2 if self.n == 4 else 1
            k, nd = role - first, max(1, self.n - first)
            tx = own_x + side * (W * .08 + 70 * k)
            spread = (k - (nd - 1) / 2) * 150
            ty = min(max(CY + spread + (b["y"] - CY) * .4, CY - GH / 2 - 60), CY + GH / 2 + 60)
        diff = (math.atan2(ty - p["y"], tx - p["x"]) - p["a"] + math.pi) % (2 * math.pi) - math.pi
        dist = math.hypot(tx - p["x"], ty - p["y"])
        th = 1 if abs(diff) < 1.2 else 0.4
        if not attacker and not support and dist < 40:
            th = 0
        bo = 1 if attacker and abs(diff) < .15 and dist > 350 else 0
        p["inp"] = (th, max(-1, min(1, diff * 2.5)), bo)

    def send_state(self):
        if self.phase == "lobby":
            return
        msg = {"t": "s", "q": SEQ[0], "ph": self.phase, "cd": math.ceil(max(self.cd, 0)),
               "fd": [self.W, self.H, self.GH],
               "b": [round(self.ball["x"], 1), round(self.ball["y"], 1)],
               "c": [[p["id"], p["team"], round(p["x"], 1), round(p["y"], 1), round(p["a"], 2),
                      int(p["boost"]), p["name"], 1 if p["inp"][2] and p["boost"] > 0 else 0,
                      round(max(p["dead"], 0), 1)] for p in self.players],
               "sc": self.score, "tm": int(self.time), "ot": self.ot,
               "fz": self.freeze > 0, "win": self.win, "gs": self.scorer}
        if self.events:
            msg["dm"], self.events = self.events, []
        for p in self.humans():
            p["c"].send(msg)


# ---------- matchmaking / messages ----------
def find_room(n):
    for r in ROOMS.values():
        if r.n == n and r.phase == "lobby" and len(r.players) < 2 * n:
            return r
    r = Room(n)
    ROOMS[r.id] = r
    return r


def leave(c):
    r = c.room
    if r:
        c.room = None
        r.remove(c)
        c.p = None


def handle(c, m):
    t = m.get("t")
    with LOCK:
        if t == "hello":
            c.name = clean(m.get("name", "")) or "PILOT"
        elif t == "join":
            leave(c)
            if m.get("room"):                          # join a specific open lobby
                r = ROOMS.get(int(m["room"]))
                if r and r.phase == "lobby" and len(r.players) < 2 * r.n:
                    r.add(c)
                else:
                    c.send({"t": "err", "m": "That lobby is full or already started."})
            elif int(m.get("mode", 0)) in MODES:       # quick join: any open lobby of this size
                find_room(int(m["mode"])).add(c)
        elif t == "chat":
            text = re.sub(r"[\x00-\x1f]", "", str(m.get("text", ""))).strip()[:120]
            now = time.time()
            if text and now - c.last > 0.4:
                c.last = now
                if m.get("scope") == "g":
                    gsay(c, text)
                elif c.room:
                    c.room.say(c.name, c.p["team"], text)
        elif t == "team" and c.room:
            c.room.switch(c, int(m.get("team", 0)))
        elif t == "bots" and c.room:
            hum = c.room.humans()
            if hum and hum[0]["c"] is c:               # only the lobby host
                c.room.fill_bots()
        elif t == "leave":
            leave(c)
        elif t == "in" and c.p:
            throttle = max(-1, min(1, -int(m.get("dy", 0))))
            steering = max(-1, min(1, int(m.get("dx", 0))))
            c.p["inp"] = (throttle, steering, 1 if m.get("bo") else 0)


def gsay(c, text):
    entry = [c.name, c.p["team"] if c.p else 2, text]
    GCHAT[:] = (GCHAT + [entry])[-30:]
    for x in list(CLIENTS):
        x.send({"t": "chat", "g": 1, "h": [entry]})


def live():
    with LOCK:
        playing = lobby = 0
        for r in ROOMS.values():
            n = len(r.humans())
            if r.phase == "lobby":
                lobby += n
            else:
                playing += n
        return {"playing": playing, "lobby": lobby, "online": len(CLIENTS)}


def summary():
    with LOCK:
        return {"waiting": [{"id": r.id, "mode": r.n, "have": len(r.players), "need": 2 * r.n,
                             "host": (r.humans() or [{"name": "?"}])[0]["name"]}
                            for r in ROOMS.values() if r.phase == "lobby"],
                "playing": sum(1 for r in ROOMS.values() if r.phase != "lobby")}


# ---------- minimal WebSocket server (called from the HTTP handler) ----------
def _read(f, n):
    buf = b""
    while len(buf) < n:
        chunk = f.read(n - len(buf))
        if not chunk:
            raise EOFError
        buf += chunk
    return buf


def _frame(c):
    while True:
        b0, b1 = _read(c.h.rfile, 2)
        op, ln = b0 & 15, b1 & 127
        if ln == 126:
            ln = struct.unpack(">H", _read(c.h.rfile, 2))[0]
        elif ln == 127:
            ln = struct.unpack(">Q", _read(c.h.rfile, 8))[0]
        if ln > 4096:
            return None
        mask = _read(c.h.rfile, 4) if b1 & 128 else b"\0\0\0\0"
        data = bytes(x ^ mask[i % 4] for i, x in enumerate(_read(c.h.rfile, ln)))
        if op == 8:
            return None
        if op == 9:
            c.raw(bytes([0x8A, len(data)]), data)
        elif op == 1:
            return json.loads(data.decode())


def serve(h):
    key = h.headers.get("Sec-WebSocket-Key")
    if not key:
        return h.send_error(400)
    accept = base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()
    # Browsers require an HTTP/1.1 status line here; the stock handler answers HTTP/1.0.
    h.wfile.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n"
                   "Connection: Upgrade\r\nSec-WebSocket-Accept: %s\r\n\r\n" % accept).encode())
    h.wfile.flush()
    c = Client(h)
    sock = h.connection
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)       # no Nagle delay
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)       # notice dead PCs
        for opt, v in (("TCP_KEEPIDLE", 20), ("TCP_KEEPINTVL", 10), ("TCP_KEEPCNT", 3)):
            if hasattr(socket, opt):
                sock.setsockopt(socket.IPPROTO_TCP, getattr(socket, opt), v)
        if sys.platform.startswith("linux"):                             # writes give up after 2 s
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDTIMEO, struct.pack("ll", 2, 0))
    except OSError:
        pass
    with LOCK:
        CLIENTS.add(c)
    c.send({"t": "chat", "g": 1, "h": GCHAT})
    try:
        while True:
            m = _frame(c)
            if m is None:
                break
            try:
                handle(c, m)
            except (KeyError, TypeError, ValueError, AttributeError):
                pass
    except (OSError, EOFError, ValueError):
        pass
    finally:
        with LOCK:
            CLIENTS.discard(c)
            leave(c)


def _loop():
    nxt = time.time()
    while True:
        nxt += TICK
        with LOCK:
            SEQ[0] += 1
            for r in list(ROOMS.values()):
                r.step(TICK)
                r.send_state()
        d = nxt - time.time()
        if d > 0:
            time.sleep(d)
        else:
            nxt = time.time()


threading.Thread(target=_loop, daemon=True).start()
