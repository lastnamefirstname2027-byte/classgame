"""Rooftop Rumble: a turn-based throwing duel on a city rooftop.

Two fighters stand either side of a brick chimney stack and take turns throwing junk at each other.
Hold to charge the throw, let go to throw; the wind changes every turn. Head hits do extra damage
("BONK"), the chimney crumbles where it's hit, and each player has five one-use power-ups.
Play another person on the LAN or a bot (easy, normal, hard). The server works out every throw,
so both players always see the same thing.
"""

from concurrent.futures import ThreadPoolExecutor
import math
import queue
import random
import socket
import threading
import time

import carball as ws          # WebSocket plumbing (handshake, frames, Client) and name cleaning
import halloffame

# ---------- the rooftop (all distances in world units; the page scales them to the screen) ----------
W, H, GROUND = 1600, 900, 760
X = (230, 1370)                          # where the two fighters stand
BODY = (GROUND - 58, 46)                 # body hit circle: centre height, radius
HEAD = (GROUND - 124, 27)                # head hit circle
HAND_Y = GROUND - 150                    # throws start from up here
STACK_X, BRICK, COLS, ROWS = 800, 30, 4, 12    # chimney: 4 bricks wide, 12 high, in the middle
STACK_LEFT = STACK_X - COLS * BRICK / 2
G, WIND_ACC = 900, 230                   # gravity, and wind push at full strength
V0, V1 = 280, 1060                       # throw speed at no power and full power
TURN_SECS, MAX_HP, HEAL = 20, 100, 25
ITEMS = ("double", "mega", "calm", "heal", "shield")
JUNK = 5                                 # kinds of junk the page can draw (mega is always the sink)
CRITTERS = 4
LEVELS = {"easy": (10.0, .13, .15), "normal": (6.0, .075, .4), "hard": (3.5, .045, .7)}  # aim error, power error, item use

MAPS = ("city", "hall", "chai", "moon", "world", "beach")
UNIVERSAL = ("pigeons", "disco", "alien", "cat", "early", "meme", "news", "rainbow", "ducks", "sleep")
SPECIALS = (("luxury", "press"), ("potato", "parade"), ("tea", "ribbon"), ("snow", "bear"))
CHAOS_SECONDS = 5
SEARCH = ThreadPoolExecutor(max_workers=2, thread_name_prefix="rumble")
LOCK = threading.Lock()
CLIENTS = set()
ROOMS = {}
_rid = [0]


def bricks_full():
    return [(1 << ROWS) - 1 for _ in range(COLS)]


class Room:
    def __init__(self, bot=None):
        _rid[0] += 1
        self.id = _rid[0]
        self.bot = bot                     # None for two humans, else the bot's level
        self.players = []
        self.phase = "waiting"             # waiting -> intro -> aim -> flight -> aim ... -> over
        self.first = random.randint(0, 1)
        self.pending, self.wind, self.deadline, self.land_at = [], 0.0, 0.0, 0.0
        self.round = 0
        self.map = "city"
        self.winner = self.event = self.search = None
        self.bricks = bricks_full()
        self.turn = self.turns = 0

    @staticmethod
    def reset_player(p):
        p.update(hp=MAX_HP, items=dict.fromkeys(ITEMS, 1), shield=False, again=False,
                 react_at=0, stats=dict.fromkeys(("throws", "hits", "bonks", "bricks", "timeouts",
                                                 "blocks", "reactions"), 0))

    def new_match(self):
        votes = [p["vote"] for p in self.players if p.get("vote") in MAPS]
        self.map = random.choice(votes or MAPS)
        self.round += 1
        self.bricks = bricks_full()
        self.turn = self.first
        self.first = 1 - self.first
        self.wind = self.turns = 0
        self.next_event = random.randint(4, 6)
        self.seen = set()
        self.pending = []
        self.winner = self.event = self.search = None
        self.land_at = self.event_end = 0
        for p in self.players:
            self.reset_player(p)
            p["vote"] = None
        self.phase = "intro"
        self.deadline = time.monotonic() + 1.65

    def add(self, p):
        self.reset_player(p)
        self.players.append(p)
        if len(self.players) == 2:
            self.new_match()
        self.send_all()

    def chaos(self):
        special = {e for p in self.players for e in SPECIALS[p["critter"]]}
        if self.seen >= special.union(UNIVERSAL):
            self.seen.clear()
        personal = sorted(special - self.seen)
        general = sorted(set(UNIVERSAL) - self.seen)
        self.event = random.choice(personal if personal and (not general or random.random() < .5) else general)
        self.seen.add(self.event)
        self.event_end = time.monotonic() + CHAOS_SECONDS
        self.next_event = self.turns + random.randint(4, 6)

    def react(self, side, kind, index):
        now = time.monotonic()
        p = self.players[side]
        if (self.phase not in ("aim", "flight") or now < p["react_at"] or
                type(index) is not int or not 0 <= index < (4 if kind == "emote" else 6)):
            return
        p["react_at"] = now + 2.6
        p["stats"]["reactions"] += 1
        self.send_all({"t": kind, "side": side, "i": index})

    def start_turn(self):
        self.phase = "aim"
        self.wind = round(random.uniform(-1, 1) ** 3 * 1.0 + random.uniform(-.25, .25), 2)
        self.wind = max(-1.0, min(1.0, self.wind))
        self.deadline = time.monotonic() + TURN_SECS
        p = self.players[self.turn]
        if p.get("level"):
            p["think"] = time.monotonic() + random.uniform(1.1, 2.0)

    def end_turn(self):
        if self.phase == "over":
            return
        self.turns += 1
        if self.turns >= self.next_event and not self.event:
            self.chaos()
        self.turn = 1 - self.turn
        self.start_turn()

    # ---------- a throw ----------
    def fly(self, side, angle, power, mega=False, calm=False, record=True):
        return self.trajectory(self.bricks, self.wind, side, angle, power, mega, calm, record)

    @staticmethod
    def trajectory(bricks, wind, side, angle, power, mega=False, calm=False, record=True):
        """Follow one throw until it hits someone, the chimney, the roof, or leaves the screen.
        Returns (path, outcome); outcome is a dict with what was hit."""
        d = 1 if side == 0 else -1
        x, y = X[side] + 34 * d, HAND_Y
        v = V0 + (V1 - V0) * max(0.0, min(1.0, power))
        a = math.radians(max(3.0, min(87.0, angle)))
        vx, vy = math.cos(a) * v * d, -math.sin(a) * v
        wind = 0.0 if calm or mega else wind
        r = 17 if mega else 11
        dt = 1 / 120 if record else 1 / 60
        path, t, step = [[round(x), round(y)]], 0.0, 0
        while t < 9:
            vy += G * dt
            vx += wind * WIND_ACC * dt
            x += vx * dt
            y += vy * dt
            t += dt
            step += 1
            if record and step % 2 == 0:
                path.append([round(x), round(y)])
            hit = None
            for j in (0, 1):
                if j == side and t < .35:      # can't hit yourself as it leaves your hand
                    continue
                hx = X[j]
                if math.hypot(x - hx, y - HEAD[0]) < HEAD[1] + r:
                    hit = {"kind": "head", "who": j}
                elif math.hypot(x - hx, y - BODY[0]) < BODY[1] + r:
                    hit = {"kind": "body", "who": j}
                if hit:
                    break
            if not hit:
                col = int((x - STACK_LEFT) // BRICK)
                if 0 <= col < COLS and y > GROUND - ROWS * BRICK - r:
                    row = int((GROUND - y + r) // BRICK)
                    if 0 <= row < ROWS and bricks[col] >> row & 1:
                        hit = {"kind": "brick", "col": col, "row": row}
                    elif y >= GROUND - r and not hit:
                        hit = {"kind": "roof"}
            if not hit and y >= GROUND - r:
                hit = {"kind": "roof"}
            if not hit and (x < -300 or x > W + 300 or y > H + 200):
                hit = {"kind": "gone"}
            if hit:
                hit.update(x=round(x), y=round(y), speed=round(math.hypot(vx, vy)))
                if record and path[-1] != [round(x), round(y)]:
                    path.append([round(x), round(y)])
                return path, hit
        return path, {"kind": "gone", "x": round(x), "y": round(y), "speed": 0}

    def throw(self, p, angle, power, items):
        side = self.players.index(p)
        use = [k for k in ("double", "mega", "calm") if k in items and p["items"][k] > 0]
        for k in use:
            p["items"][k] -= 1
        mega, calm = "mega" in use, "calm" in use
        shots = [(angle, power)]
        if "double" in use:
            shots.append((angle + 4, power - .05))
        flights = [self.fly(side, a, pw, mega, calm) for a, pw in shots]
        hits = []
        for path, hit in flights:
            hit["junk"] = -1 if mega else random.randrange(JUNK)
            if hit["kind"] in ("head", "body"):
                target = self.players[hit["who"]]
                dmg = 14 + 10 * min(1.0, hit["speed"] / 1100)
                if hit["kind"] == "head":
                    dmg += 10
                if mega:
                    dmg *= 1.8
                if target["shield"]:
                    hit["blocked"] = True
                    target["shield"] = False
                    dmg = 0
                hit["dmg"] = int(round(dmg))
                if hit["kind"] == "head" and dmg and not p.get("level"):
                    halloffame.add("rumble", "bonks", p["name"])
            elif hit["kind"] == "brick":
                hit["gone"] = self.crumble(hit["x"], hit["y"], 70 if mega else 40)
            hits.append(hit)
        p["stats"]["throws"] += 1
        self.phase = "flight"
        longest = max(len(path) for path, _ in flights)
        self.land_at = time.monotonic() + longest / 60 + .9
        self.pending = hits
        self.send_all({"t": "throw", "side": side, "paths": [path for path, _ in flights],
                       "hits": hits, "mega": mega, "calm": calm, "double": "double" in use})

    def crumble(self, x, y, radius):
        """Knock out the bricks near where a throw hit the chimney."""
        gone = []
        for c in range(COLS):
            for r in range(ROWS):
                if self.bricks[c] >> r & 1:
                    bx, by = STACK_LEFT + (c + .5) * BRICK, GROUND - (r + .5) * BRICK
                    if math.hypot(bx - x, by - y) < radius:
                        gone.append([c, r])
        if not gone:   # always take at least the brick that was hit
            c = int((x - STACK_LEFT) // BRICK)
            r = int((GROUND - y) // BRICK)
            if 0 <= c < COLS and 0 <= r < ROWS:
                gone.append([c, r])
        return gone

    def land(self):
        """The throw has finished on screen: apply the damage and broken bricks, then next turn."""
        stats = self.players[self.turn]["stats"]
        for hit in self.pending:
            if hit.get("blocked"):
                self.players[hit["who"]]["stats"]["blocks"] += 1
            if hit.get("dmg") and hit["who"] != self.turn:
                stats["hits"] += 1
                stats["bonks"] += int(hit["kind"] == "head")
            if hit.get("dmg"):
                t = self.players[hit["who"]]
                t["hp"] = max(0, t["hp"] - hit["dmg"])
            for c, r in hit.get("gone", []):
                stats["bricks"] += (self.bricks[c] >> r) & 1
                self.bricks[c] &= ~(1 << r)
        for side, player in enumerate(self.players):
            if player.get("level") and random.random() < .34:
                scored = any(h.get("dmg") and h["who"] != side for h in self.pending)
                positive, puzzled = ((1, 2), (3, 2), (3, 1), (3, 2))[player["critter"]]
                self.react(side, "emote", positive if scored else puzzled)
        self.pending = []
        dead = [i for i, p in enumerate(self.players) if p["hp"] <= 0]
        if dead:
            self.finish(1 - dead[0] if len(dead) == 1 else 1 - self.turn)
        else:
            self.end_turn()
        self.send_all()

    def use(self, p, item):
        """Heal and shield work straight away and don't use up your throw."""
        if item not in ("heal", "shield") or p["items"][item] <= 0:
            return
        p["items"][item] -= 1
        before = p["hp"]
        if item == "heal":
            p["hp"] = min(MAX_HP, p["hp"] + HEAL)
        else:
            p["shield"] = True
        self.send_all({"t": "fx", "side": self.players.index(p), "item": item, "gain": p["hp"] - before})
        self.send_all()

    def finish(self, winner):
        self.phase = "over"
        self.winner = winner
        self.event = None
        if self.search:
            self.search.cancel()
            self.search = None
        w = self.players[winner]
        if not w.get("level") and (self.bot is None or self.bot != "easy"):
            halloffame.add("rumble", "wins", w["name"])

    def forfeit(self, leaver):
        if self.phase in ("intro", "aim", "flight") and len(self.players) == 2:
            self.pending = []
            self.finish(1 - self.players.index(leaver))

    # ---------- bot ----------
    def bot_plan(self, p):
        side = self.players.index(p)
        item_use = LEVELS[p["level"]][2]
        if p["items"]["heal"] and p["hp"] <= 45 and random.random() < item_use + .3:
            self.use(p, "heal")
        if p["items"]["shield"] and p["hp"] <= 70 and random.random() < item_use:
            self.use(p, "shield")
        items = []
        if p["items"]["calm"] and abs(self.wind) > .55 and random.random() < item_use:
            items.append("calm")
        # The worker reads only this snapshot. Mutations and messages stay on the game thread.
        self.bot_items = items
        self.search = SEARCH.submit(self.best_aim, side, tuple(self.bricks), self.wind, bool(items))

    @staticmethod
    def best_aim(side, bricks, wind, calm):
        best, best_score = (45.0, .7), -1e9
        for ang in range(14, 84, 3):
            for k in range(26):
                pw = .3 + k * .028
                _, hit = Room.trajectory(bricks, wind, side, ang, pw, calm=calm, record=False)
                if hit["kind"] in ("head", "body") and hit["who"] == 1 - side:
                    score = 1000 + (200 if hit["kind"] == "head" else 0) - abs(ang - 50)
                else:
                    score = -abs(hit["x"] - X[1 - side]) - (400 if hit["kind"] == "brick" else 0)
                if score > best_score:
                    best, best_score = (ang, pw), score
        return best, best_score

    def bot_throw(self, p):
        best, best_score = self.search.result()
        self.search = None
        items = self.bot_items
        err_a, err_p, item_use = LEVELS[p["level"]]
        foe = self.players[1 - self.turn]
        if best_score > 900 and p["items"]["mega"] and foe["hp"] > 20 and random.random() < item_use:
            items.append("mega")
        elif p["items"]["double"] and random.random() < item_use * .6:
            items.append("double")
        ang = best[0] + random.gauss(0, err_a)
        pw = best[1] + random.gauss(0, err_p)
        self.throw(p, ang, max(0.0, min(1.0, pw)), items)

    # ---------- messages ----------
    def view(self, side):
        return {"match": [self.id, self.round], "map": self.map, "turns": self.turns,
                "event": self.event, "eventLeft": max(0, self.event_end - time.monotonic()) if self.event else 0,
                "t": "s", "phase": self.phase, "you": side, "turn": self.turn, "wind": self.wind,
                "left": max(0, round(self.deadline - time.monotonic(), 1)),
                "bricks": self.bricks.copy(), "winner": self.winner, "bot": self.bot,
                "ps": [{"name": p["name"], "critter": p["critter"], "hp": p["hp"], "items": p["items"].copy(), "stats": p["stats"].copy(),
                        "shield": p["shield"], "again": p["again"], "bot": bool(p.get("level"))}
                       for p in self.players]}

    def send_all(self, msg=None):
        for i, p in enumerate(self.players):
            c = p.get("c")
            if c:
                c.out_put(msg if msg is not None else self.view(i))

    def step(self, now):
        if self.event and now >= self.event_end:
            self.event = None
            self.send_all()
        if self.phase == "intro" and now >= self.deadline:
            self.start_turn()
            self.send_all()
        elif self.phase == "aim":
            p = self.players[self.turn]
            if now >= self.deadline:
                if self.search:
                    self.search.cancel()
                    self.search = None
                p["stats"]["timeouts"] += 1
                self.send_all({"t": "timeout", "side": self.turn})
                self.end_turn()
                self.send_all()
            elif p.get("level") and now >= p["think"]:
                if not self.search:
                    self.bot_plan(p)
                elif self.search.done():
                    self.bot_throw(p)
        elif self.phase == "flight" and now >= self.land_at:
            self.land()


# ---------- connections ----------
def put(c, msg):
    if not c.dead:
        try:
            c.out.put_nowait(msg)
        except queue.Full:
            pass


def leave(c):
    r = c.room
    if not r:
        return
    p = next((p for p in r.players if p.get("c") is c), None)
    if p:
        r.forfeit(p)
        p["c"] = None
        if r.phase in ("waiting",):
            r.players.remove(p)
    c.room = None
    if not any(p.get("c") for p in r.players):
        ROOMS.pop(r.id, None)
    else:
        r.send_all({"t": "left"})
        r.send_all()


def handle(c, m):
    t = m.get("t")
    if t == "hello":
        c.name = ws.clean(m.get("name", "")) or "PLAYER"
        k = m.get("critter")
        c.critter = k if type(k) is int and 0 <= k < CRITTERS else 0
    elif t == "join":
        leave(c)
        vote = m.get("map", "city")
        me = {"vote": vote if vote in MAPS else "random", "name": c.name, "critter": c.critter, "c": c}
        level = m.get("bot")
        if isinstance(level, str) and level in LEVELS:
            r = Room(bot=level)
            ROOMS[r.id] = r
            c.room = r
            r.add(me)
            names = {"easy": "ROOKIE BOT", "normal": "ALLEY BOT", "hard": "BOSS BOT"}
            r.add({"name": names[level], "critter": random.choice([k for k in range(CRITTERS) if k != c.critter]),
                   "level": level})
        else:
            r = next((r for r in ROOMS.values() if r.bot is None and r.phase == "waiting"
                      and len(r.players) == 1), None)
            if not r:
                r = Room()
                ROOMS[r.id] = r
            c.room = r
            r.add(me)
    elif t == "leave":
        leave(c)
    elif c.room:
        r = c.room
        p = next((p for p in r.players if p.get("c") is c), None)
        if not p:
            return
        side = r.players.index(p)
        now = time.monotonic()
        active = r.phase == "aim" and r.turn == side and now < r.deadline
        if t == "throw" and active:
            items = m.get("items") if isinstance(m.get("items"), list) else []
            try:
                a, power = float(m.get("a", 45)), float(m.get("p", .5))
            except (TypeError, ValueError, OverflowError):
                return
            if math.isfinite(a) and math.isfinite(power):
                r.throw(p, a, power, items[:3])
        elif t == "use" and active:
            r.use(p, m.get("item"))
        elif t in ("taunt", "emote"):
            r.react(side, t, m.get("i"))
        elif t == "aim" and active and now >= p.get("aim_at", 0):
            p["aim_at"] = now + .075
            # let the other player watch you line up (angle only, never the power)
            try:
                a = round(float(m.get("a", 45)), 1)
            except (TypeError, ValueError, OverflowError):
                return
            if not 0 <= a <= 90:
                return
            other = r.players[1 - side] if len(r.players) == 2 else None
            if other and other.get("c"):
                other["c"].out_put({"t": "aim", "a": a, "charging": bool(m.get("charging"))})
        elif t == "again" and r.phase == "over":
            if p["again"]:
                return
            p["vote"] = m.get("map") if m.get("map") in (*MAPS, "random") else None
            p["again"] = True
            if r.bot or all(q["again"] for q in r.players if q.get("c")):
                if len(r.players) == 2 and all(q.get("c") or q.get("level") for q in r.players):
                    if all(q.get("vote") is None for q in r.players):
                        p["vote"] = r.map
                    r.new_match()
            r.send_all()


def live():
    with LOCK:
        humans = [p for r in ROOMS.values() for p in r.players if p.get("c")]
        waiting = sum(1 for r in ROOMS.values() if r.phase == "waiting")
        return {"playing": len(humans) - waiting, "waiting": waiting}


def writer(c):
    while not c.dead:
        msg = c.out.get()
        if msg is None:
            break
        c.send(msg)


def serve(h):
    key = h.headers.get("Sec-WebSocket-Key")
    if not key:
        return h.send_error(400)
    accept = ws.base64.b64encode(ws.hashlib.sha1((key + ws.GUID).encode()).digest()).decode()
    h.wfile.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                   "Sec-WebSocket-Accept: " + accept + "\r\n\r\n").encode())
    h.wfile.flush()
    try:
        h.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except OSError:
        pass
    c = ws.Client(h)
    c.out = queue.Queue(64)
    c.out_put = lambda msg, c=c: put(c, msg)
    c.critter = 0
    c.name = "PLAYER"
    with LOCK:
        if len(CLIENTS) >= 40:
            return
        CLIENTS.add(c)
    threading.Thread(target=writer, args=(c,), daemon=True).start()
    try:
        while not c.dead:
            m = ws._frame(c)
            if m is None:
                break
            if isinstance(m, dict):
                with LOCK:
                    handle(c, m)
    except (OSError, EOFError, ValueError, RecursionError):
        pass
    finally:
        with LOCK:
            CLIENTS.discard(c)
            leave(c)
            c.dead = True
            try:
                c.out.put_nowait(None)
            except queue.Full:
                pass


def _loop():
    last_tick = 0.0
    while True:
        time.sleep(.05)
        now = time.monotonic()
        with LOCK:
            for r in list(ROOMS.values()):
                r.step(now)
            if now - last_tick >= 1:            # keep the turn clocks in step once a second
                last_tick = now
                for r in ROOMS.values():
                    if r.phase == "aim":
                        r.send_all()


threading.Thread(target=_loop, daemon=True).start()
