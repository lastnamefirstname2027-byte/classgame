"""Authoritative LAN race. World distances in pixels, times in seconds."""

import math, random, secrets, socket, threading, time, queue
from math import sin, cos, hypot, atan2, pi
import carball as ws
import halloffame

DT = 1 / 60
MINE_ARM = 0.12
MISSILE_SPEED, MISSILE_LIFE = 1160, 3.6
# Minimum armour multiplier is .8. Even the lightest weapon deals at least 50 HP.
SHOCKWAVE_DAMAGE, REPULSOR_DAMAGE, EMP_DAMAGE, OIL_DAMAGE = 68, 66, 64, 63
MISSILE_DAMAGE, MINE_DAMAGE = 68, 70
BLAST_RANGE, EMP_RANGE = 460, 550
RESPAWN = 0.5
WIDTH, LIMIT, STEP = 200, 180, 20
LAPS, TIMEOUT, GRACE = 3, 480, 10
STATS = [(9, 8, 7, 4), (6, 6, 7, 9), (5, 7, 6, 10), (8, 9, 5, 6), (7, 6, 10, 5)]
DURATION = [3, 4, 3, 0.6, 5]
ODDS = [20, 15, 15, 15, 10, 10, 10, 5]
COOLDOWN, BOX_WAIT = 20, 8
TRACKS = [
    [
        (0, 0),
        (32, 0),
        (45, 6),
        (49, 21),
        (38, 30),
        (35, 43),
        (14, 48),
        (3, 35),
        (-13, 39),
        (-24, 28),
        (-23, 13),
        (-12, 0),
    ],
    [
        (0, 0),
        (26, 0),
        (39, 9),
        (36, 20),
        (20, 23),
        (20, 32),
        (40, 36),
        (38, 47),
        (13, 51),
        (-2, 41),
        (-18, 46),
        (-26, 35),
        (-12, 24),
        (-24, 14),
        (-14, 0),
    ],
    [
        (0, 0),
        (28, 0),
        (40, 10),
        (31, 22),
        (42, 33),
        (29, 45),
        (17, 35),
        (7, 49),
        (-9, 46),
        (-10, 32),
        (-24, 27),
        (-28, 11),
        (-12, 0),
    ],
]


def clamp(x, a, b):
    return min(b, max(a, x))


def angle(a):
    return (a + pi) % (2 * pi) - pi


def resample(curve):
    points = [curve[0]]
    for x, y in curve[1:] + curve[:1]:
        while math.dist(points[-1], (x, y)) >= STEP:
            u, v = points[-1]
            f = STEP / hypot(x - u, y - v)
            points.append((u + (x - u) * f, v + (y - v) * f))
    if math.dist(points[-1], points[0]) < 10:
        points.pop()
    return points


class Circuit:
    def __init__(self, k):
        # Resample the closed Catmull-Rom curve at uniform arc distances.
        nodes = TRACKS[k]
        points = [(0, 0)]
        for i in range(len(nodes)):
            controls = [nodes[(i + j) % len(nodes)] for j in (-1, 0, 1, 2)]
            for j in range(1, 101):
                t = j / 100
                x, y = [
                    50
                    * (
                        2 * b
                        + (c - a) * t
                        + (2 * a - 5 * b + 4 * c - d) * t * t
                        + (3 * b - a - 3 * c + d) * t**3
                    )
                    for a, b, c, d in zip(*controls)
                ]
                points.append((x, y))
        points = resample(points)
        # Round tight inside bends so the two edges never fold across themselves.
        smoothed = [
            tuple(
                sum(axis) / 33
                for axis in zip(
                    *(points[(i + j) % len(points)] for j in range(-16, 17))
                )
            )
            for i in range(len(points))
        ]
        points = resample(smoothed)
        self.n = len(points)
        self.path = []
        for i, (x, y) in enumerate(points):
            u, v = points[i - 1]
            a, b = points[(i + 1) % self.n]
            self.path.append([round(x, 2), round(y, 2), round(atan2(b - v, a - u), 5)])
        self.fork = [52, 42, 48][k], [103, 110, 117][k]
        self.offsets = [
            (
                round(
                    [175, 245, 210][k]
                    * sin(pi * (i - self.fork[0]) / (self.fork[1] - self.fork[0])) ** 2,
                    2,
                )
                if self.fork[0] < i < self.fork[1]
                else 0
            )
            for i in range(self.n)
        ]
        # The rough lane trades a little speed for an extra weapon pickup.
        self.boxes = []
        for row, i in enumerate(range(24, self.n - 20, 48)):
            lanes = (0,) if row % 3 == 2 else (-94, 94)
            if self.island(i):
                lanes = (94,)
            for d in lanes:
                self.boxes.append(self.at(i, d + self.offsets[i])[:2])

    def at(self, i, d=0):
        x, y, a = self.path[i % self.n]
        return x - sin(a) * d, y + cos(a) * d, a

    def project(self, p):
        # Search only adjacent segments, so a nearby hairpin cannot steal progress.
        i = round(p.s)

        def distance(j):
            x, y, _ = self.at(j)
            return (x - p.x) ** 2 + (y - p.y) ** 2

        j = min(range(i - 4, i + 5), key=distance)
        x, y, a = self.at(j)
        dx, dy = p.x - x, p.y - y
        p.s = j + clamp((dx * cos(a) + dy * sin(a)) / STEP, -0.5, 0.5)
        return dy * cos(a) - dx * sin(a), a

    def island(self, s):
        a, b = self.fork
        return max(0, min(1, (s % self.n - a) / 10, (b - s % self.n) / 10)) * 30

    def offset(self, s):
        i = math.floor(s)
        return self.offsets[i % self.n] * (1 - s + i) + self.offsets[
            (i + 1) % self.n
        ] * (s - i)


CIRCUITS = list(map(Circuit, range(3)))


class Racer:
    def __init__(self, id):
        self.id = id
        self.name = f"DRIVER {id+1}"
        self.car = 0
        self.ready = False
        self.vote = -1
        self.online = True
        self.token = secrets.token_hex(16)
        self.keys = set()
        self.away = 0

    def start(self, c, slot):
        self.s = -2 - 4 * (slot // 2)
        self.x, self.y, self.a = c.at(self.s, 65 if slot % 2 else -65)
        self.hp = self.fuel = 100
        self.v = self.slip = self.px = self.py = self.charge = self.idle = 0
        self.dead = self.guard = self.cd = self.active = self.shield = self.emp = (
            self.oil
        ) = 0
        self.reset = self.lock = self.hit = self.wave = self.boost = self.wrong = 0
        self.lap = self.gate = self.lastlap = self.best = self.finish = 0
        self.kills = self.deaths = self.damage = 0
        self.worst = 1
        self.item = -1
        self.pulse = None
        self.miss = 0
        self.keys.clear()

    def drive(self, c):
        self.charge = max(0, self.charge - DT)
        self.idle = self.idle + DT if abs(self.v) < 35 else 0
        speed, acc, handling, _ = STATS[self.car]
        k = self.keys
        grip = self.car == 4 and self.active > 0
        self.boost = int("n" in k and self.fuel > 0 and not self.emp and self.v >= 0)
        if self.boost:
            self.fuel = max(0, self.fuel - 25 * DT)
            self.charge = 2
        elif self.charge <= 0:
            self.fuel = min(100, self.fuel + 100 / 12 * DT)
        top = (508 + 11 * speed) * max(
            1 + 0.20 * self.boost, 1.15 if self.active and not self.car else 1
        )
        steer = ("d" in k) - ("a" in k)
        turn = steer * (1.87 + 0.058 * handling) * clamp(self.v / 115, -1, 1)
        self.a = angle(self.a + turn * DT)
        self.slip += (
            (
                turn
                * min(1, abs(self.v) / 480)
                * (0.22 if self.oil else 0.025 if grip else 0.084)
                - self.slip
            )
            * DT
            * 9
        )
        throttle = ("w" in k) - ("s" in k)
        if throttle:
            self.v += throttle * (620 if throttle * self.v < 0 else 253 + 14 * acc) * DT
        else:
            self.v *= 0.986
        if steer and not grip:
            self.v *= 0.997
        self.v = clamp(self.v, -165, max(top, self.v - 10))
        self.x += (self.v * cos(self.a - self.slip) + self.px) * DT
        self.y += (self.v * sin(self.a - self.slip) + self.py) * DT
        self.px *= 0.91
        self.py *= 0.91
        old = self.s
        d, a = c.project(self)
        self.wrong = int(self.v * cos(self.a - a) < -42)
        island = c.island(self.s)
        offset = c.offset(self.s)
        edge = clamp(d, -LIMIT, LIMIT + offset)
        if island and -island - 19 < d < offset + island + 19:
            edge = -island - 19 if d < offset / 2 else offset + island + 19
        if edge != d:
            self.x -= sin(a) * (edge - d)
            self.y += cos(a) * (edge - d)
            self.v *= 0.82 if not self.hit else 0.975
            self.hit = 0.35
            self.px = self.py = 0
            self.a = angle(self.a + angle(a - self.a) * 0.15)
        if d < -155 or d > 155 + offset:
            self.v *= 0.988
        elif island and d > 0:
            self.v *= 0.998
        # Eight ordered gates per lap. Reverse crossings never advance the gate.
        target = (self.gate + 1) * c.n / 8
        if old < target <= self.s:
            self.gate += 1
            return self.gate % 8 == 0
        return False


CAR_R = 25                                # cars are solid circles this big for bumping

TIMERS = "dead guard cd active shield emp oil reset lock hit wave miss".split()
FIELDS = "x y a s v slip hp fuel dead guard cd active shield emp oil reset lock hit wave boost wrong lap best finish kills deaths damage worst item".split()


class Object:
    def __init__(self, p, kind, target):
        self.owner, self.kind, self.target = p, kind, target
        self.life = [MISSILE_LIFE, 8, 10][kind]
        self.s, self.a = p.s, p.a
        self.x, self.y = p.x, p.y
        if target:
            self.a = atan2(target.y - p.y, target.x - p.x)
        if kind:
            self.x -= 42 * cos(p.a)
            self.y -= 42 * sin(p.a)


class Bot(Racer):
    def __init__(self, players):
        super().__init__(next(i for i in range(8) if all(p.id != i for p in players)))
        self.solo = len(players) == 1
        self.name = "APEX BOT"
        self.car = 4
        self.ready = True

    def steer(self, race):
        # Follow a line through the pickup rows using ordinary driver inputs.
        c = race.c
        x, y, _ = c.at(round(self.s) + 11, -88)
        error = angle(atan2(y - self.y, x - self.x) - self.a)
        self.keys = {"w"}
        if abs(error) > .04:
            self.keys.add("d" if error > 0 else "a")
        if self.idle > 1.5 or self.wrong:
            race.action(self, "r")
        gaps = [p.s - self.s for p in race.opponents(self)]
        gap = max(gaps, default=0)
        # Ease off when leading so a new player can catch up.
        if gap < -15 and self.v > 390:
            self.keys.discard("w")
        if gap > 8 and abs(error) < .08 and self.v > 400:
            self.keys.add("n")
        if abs(error) > .18 and not self.cd:
            race.action(self, "q")
        if self.item >= 0 and (self.item not in (4, 6, 7) or any(abs(g) < 14 for g in gaps)):
            race.action(self, "e")


class Race:
    def __init__(self):
        self.players = []
        self.phase = "lobby"
        self.t = self.count = self.map = 0
        self.feed = ""
        self.objects = []
        self.box_until = {}

    def solo(self, human):
        if self.phase == "lobby" and self.players == [human]:
            human.ready = True
            self.players.append(Bot(self.players))
            self.ready()

    def set_bot(self, enabled):
        if self.phase != "lobby":
            return
        humans = [p for p in self.players if not isinstance(p, Bot)]
        if enabled and 2 <= len(humans) < 8 and len(humans) == len(self.players):
            self.players.append(Bot(humans))
        elif not enabled:
            self.players = humans
        self.ready()

    def ready(self):
        if self.phase != "lobby":
            return
        humans = [p for p in self.players if not isinstance(p, Bot)]
        bot = next((p for p in self.players if isinstance(p, Bot)), None)
        if bot and (not humans or (bot.solo and (len(humans) != 1 or not humans[0].ready))):
            self.players = humans
        ready = sum(p.ready for p in humans)
        if ready < 2 and not (ready == 1 and len(humans) == 1 and bot in self.players):
            self.count = 0
            for p in self.players:
                p.vote = -1
        elif not self.count:
            self.count = 600

    def start(self):
        votes = [sum(p.vote == i for p in self.players) for i in range(3)]
        self.map = random.choice([i for i, n in enumerate(votes) if n == max(votes)])
        self.c = CIRCUITS[self.map]
        self.t = self.count = 0
        self.phase = "race"
        self.end = TIMEOUT
        self.box_until.clear()
        self.objects = []
        self.feed = ""
        random.shuffle(self.players)
        for i, p in enumerate(self.players):
            p.start(self.c, i)

    def opponents(self, p):
        return (
            q
            for q in self.players
            if q != p
            and q.online
            and not (q.dead or q.finish or q.guard or q.reset or q.shield)
        )

    def burst(self, p, damage, emp=False):
        radius = EMP_RANGE if emp else BLAST_RANGE
        targets = [q for q in self.opponents(p) if hypot(q.x - p.x, q.y - p.y) <= radius]
        if not targets:
            p.miss = 1
            return False
        p.miss = 0
        p.wave = 0.6
        kind = "emp" if emp else "shock" if damage == SHOCKWAVE_DAMAGE else "blast"
        p.pulse = [round(p.x), round(p.y), radius, kind]
        for q in targets:
            dx, dy = q.x - p.x, q.y - p.y
            dist = max(1, hypot(dx, dy))
            self.damage(p, q, damage)
            if q.dead:
                continue
            if emp:
                q.emp = 2.5
                q.active = q.boost = 0
            else:
                power = 300 if q.car == 2 and q.active else 580
                q.px, q.py = dx / dist * power, dy / dist * power
        return True

    def action(self, p, key):
        if p.finish or p.dead or p.reset:
            return
        if key == "r" and not p.lock:
            p.reset, p.lock = 0.75, 6
            p.boost = 0
        if self.t < 3:
            return
        if key == "q" and not (p.cd or p.emp):
            if p.car == 3 and not self.burst(p, SHOCKWAVE_DAMAGE):
                return
            p.active = DURATION[p.car]
            p.cd = COOLDOWN
        if key != "e" or p.item < 0:
            return
        k = p.item
        if k < 3:
            target = None
            if k == 0:
                targets = [
                    q for q in self.opponents(p) if 0 < (q.s - p.s) % self.c.n < 75
                ]
                if not targets:
                    p.miss = 1
                    return
                target = min(targets, key=lambda q: (q.s - p.s) % self.c.n)
            self.objects.append(Object(p, k, target))
        elif k == 3:
            if p.hp >= 100:
                return
            p.hp = min(100, p.hp + 35)
        elif k == 4:
            p.shield = 4
        elif k == 5:
            if p.fuel >= 100:
                return
            p.fuel = 100
        else:
            if not self.burst(p, EMP_DAMAGE if k == 6 else REPULSOR_DAMAGE, emp=k == 6):
                return
        p.miss = 0
        p.item = -1

    def damage(self, p, q, value):
        if q.guard or q.shield or q.dead:
            return
        amount = min(
            q.hp,
            value
            * (1.08 - 0.028 * STATS[q.car][3])
            * (0.25 if q.car == 1 and q.active else 1),
        )
        q.hp -= amount
        p.damage += amount
        if q.hp:
            q.v *= 0.72
        q.hit = 0.45
        if not q.hp:
            q.dead = RESPAWN
            q.px = q.py = q.slip = q.oil = q.emp = 0
            q.item = -1
            q.active = q.boost = 0
            q.deaths += 1
            p.kills += 1
            self.feed = f"{p.name} wrecked {q.name}"
            self.expire = self.t + 4

    def projectile(self, o):
        o.life -= DT
        if o.life <= 0:
            return False
        if not o.kind:
            q = o.target
            if q.finish or q.dead or not q.online:
                return False
            o.a += clamp(angle(atan2(q.y - o.y, q.x - o.x) - o.a), -4 * DT, 4 * DT)
            o.x += cos(o.a) * MISSILE_SPEED * DT
            o.y += sin(o.a) * MISSILE_SPEED * DT
        d, _ = self.c.project(o)
        offset = self.c.offset(o.s)
        island = self.c.island(o.s)
        if d < -WIDTH or d > WIDTH + offset or -island < d < island + offset:
            return False
        if o.kind == 2 and o.life > 10 - MINE_ARM:
            return True
        for q in self.opponents(o.owner):
            if hypot(q.x - o.x, q.y - o.y) < (48 if not o.kind else 76):
                if o.kind == 1:
                    self.damage(o.owner, q, OIL_DAMAGE)
                    if not q.dead:
                        q.oil = 1.25
                else:
                    self.damage(o.owner, q, MINE_DAMAGE if o.kind else MISSILE_DAMAGE)
                return False
        return True

    def recover(self, p):
        i = math.floor(p.s)
        while True:
            for d in (-78, 78, -140, 140):
                x, y, a = self.c.at(i, d + self.c.offset(i) if d > 0 else d)
                if all(
                    q == p or q.dead or q.finish or hypot(q.x - x, q.y - y) > 60
                    for q in self.players
                ):
                    p.s, p.x, p.y, p.a = i, x, y, a
                    p.v = p.slip = p.px = p.py = p.wrong = p.oil = 0
                    return
            i -= 4

    def collide(self, p, q):
        """Cars are solid: they can't drive through each other. They shove each other apart, trade
        speed like real bumper cars (the faster or heavier car wins), and a hard hit does damage."""
        dx, dy = q.x - p.x, q.y - p.y
        r = hypot(dx, dy)
        # just-respawned cars, and cars left parked (someone away from the keyboard), stay ghosts
        if r >= CAR_R * 2 or p.guard or q.guard or max(p.idle, q.idle) > 3:
            return
        n = len(self.c.path)
        if abs((p.s - q.s + n / 2) % n - n / 2) > 14:   # one is on a bridge above the other: no bump
            return
        nx, ny = (dx / r, dy / r) if r > 0.01 else (cos(p.a), sin(p.a))
        mp, mq = self.mass(p), self.mass(q)
        # never overlap: push them apart, the lighter car moves more
        o = CAR_R * 2 - r
        p.x -= nx * o * mq / (mp + mq)
        p.y -= ny * o * mq / (mp + mq)
        q.x += nx * o * mp / (mp + mq)
        q.y += ny * o * mp / (mp + mq)
        # how fast they're closing along the line between them
        pvx, pvy, qvx, qvy = p.v * cos(p.a), p.v * sin(p.a), q.v * cos(q.a), q.v * sin(q.a)
        impact = (pvx - qvx) * nx + (pvy - qvy) * ny
        if impact <= 0:
            return
        jp, jq = impact * mq / (mp + mq), impact * mp / (mp + mq)
        attacker, victim = (p, q) if abs(p.v) * mp >= abs(q.v) * mq else (q, p)   # who hit whom
        # each car loses (or gains) speed along its own heading, and gets a bounce
        p.v -= jp * 1.3 * (cos(p.a) * nx + sin(p.a) * ny)
        q.v += jq * 1.3 * (cos(q.a) * nx + sin(q.a) * ny)
        p.px, p.py = p.px - nx * jp * 0.55, p.py - ny * jp * 0.55
        q.px, q.py = q.px + nx * jq * 0.55, q.py + ny * jq * 0.55
        # a hit from the side twists the car
        for a, j, s in ((p, jp, -1), (q, jq, 1)):
            side = s * (-sin(a.a) * nx + cos(a.a) * ny)
            a.slip = max(-0.6, min(0.6, a.slip + side * j * 0.0011))
        if impact > 170 and not (p.hit or q.hit):
            hurt = min(26, 4 + (impact - 170) * 0.07)
            self.damage(attacker, victim, hurt)
            self.damage(victim, attacker, hurt * 0.35)   # ramming hurts you a little too
            if attacker.hp:
                attacker.hit = 0.35
            if victim.hp:
                victim.hit = 0.55

    @staticmethod
    def mass(p):
        """The ram car is heavy, and much heavier while its ability is on."""
        return (3.0 if p.active else 1.6) if p.car == 2 else 1.0

    def step(self):
        if self.phase == "lobby":
            if self.count:
                self.count -= 1
                if not self.count:
                    self.start()
            return
        self.t += DT
        if self.phase == "results":
            if self.t >= self.back:
                self.lobby()
            return
        if self.feed and self.t >= self.expire:
            self.feed = ""
        active = []
        for p in self.players:
            if not p.online:
                p.away += DT
                p.boost = 0
                if p.away >= GRACE:
                    continue
            if p.finish:
                continue
            delayed = p.dead or p.reset
            for key in TIMERS:
                remaining = getattr(p, key) - DT
                setattr(p, key, remaining if remaining > 1e-9 else 0)
            if delayed:
                if not (p.dead or p.reset):
                    if not p.hp:
                        # Keep the wreck location, heading and momentum. Protection
                        # lets overlapping racers pass through each other safely.
                        p.hp, p.guard = 100, 2
                    else:
                        self.recover(p)
                continue
            if isinstance(p, Bot):
                p.steer(self)
            if p.drive(self.c):
                p.lap += 1
                lap = self.t - p.lastlap
                p.lastlap = self.t
                p.best = min(lap, p.best or lap)
                if not isinstance(p, Bot):
                    halloffame.lap(self.map, p.name, lap)
                if p.lap == LAPS:
                    if not any(q.finish for q in self.players):
                        self.feed = f"{p.name} wins the Russian Granny!"
                        self.expire = self.t + 5
                    p.finish = self.t
                    self.end = min(self.end, self.t + 30)
                    continue
            if self.t >= 3:
                for q in active:
                    if not (q.dead or p.dead):
                        self.collide(p, q)
                active.append(p)
            if p.item < 0 and not p.dead:
                for i, (x, y) in enumerate(self.c.boxes):
                    if (
                        abs(p.x - x) < 49
                        and hypot(p.x - x, p.y - y) < 49
                        and self.box_until.get(i, 0) <= self.t
                    ):
                        p.item = random.choices(range(8), ODDS)[0]
                        self.box_until[i] = self.t + BOX_WAIT
                        break
        self.objects = [o for o in self.objects if self.projectile(o)]
        self.players.sort(key=lambda p: (p.finish or math.inf, -p.s))
        for i, p in enumerate(self.players):
            p.worst = max(i + 1, p.worst)
        if not any(p.online or p.away < GRACE for p in self.players if not isinstance(p, Bot)):
            self.lobby()
        elif self.t >= self.end or all(
            p.finish or p.away >= GRACE for p in self.players
        ):
            self.phase = "results"
            self.back = self.t + 20
            first = self.players[0] if self.players else None
            if first and first.finish and not isinstance(first, Bot):
                halloffame.add("race", "wins", first.name)

    def lobby(self):
        self.players = [p for p in self.players if p.online and not isinstance(p, Bot)]
        for p in self.players:
            p.ready = False
            p.vote = -1

        self.phase = "lobby"
        self.t = self.count = 0
        self.feed = ""
        self.objects = []

    def state(self):
        rows = []
        for p in self.players:
            row = dict(
                id=p.id,
                name=p.name,
                car=p.car,
                ready=p.ready,
                vote=p.vote,
                online=p.online,
                bot=isinstance(p, Bot),
            )
            if self.phase != "lobby":
                row.update({k: round(getattr(p, k), 3) for k in FIELDS})
                row["pulse"] = p.pulse if p.wave else None
                row["miss"] = bool(p.miss)
            rows.append(row)
        return dict(
            phase=self.phase,
            t=round(self.t, 3),
            count=math.ceil(self.count / 60),
            map=self.map,
            players=rows,
            used=[i for i, t in self.box_until.items() if t > self.t],
            feed=self.feed,
            left=math.ceil(getattr(self, "end", 0) - self.t),
            objects=[
                [o.kind, round(o.x), round(o.y), o.target.id if o.target else -1, round(o.a, 3)]
                for o in self.objects
            ],
        )


race = Race()
lock = threading.RLock()
clients = []
config = dict(
    paths=[c.path for c in CIRCUITS],
    boxes=[c.boxes for c in CIRCUITS],
    offsets=[c.offsets for c in CIRCUITS],
    forks=[c.fork for c in CIRCUITS],
    stats=STATS,
    width=WIDTH,
)


def live():
    with lock:
        n = sum(
            p.online and (race.phase != "race" or not p.finish)
            for p in race.players if not isinstance(p, Bot)
        )
        return dict(
            playing=n if race.phase == "race" else 0,
            lobby=n if race.phase == "lobby" else 0,
        )


def seat(c):
    if c.p or race.phase != "lobby":
        return
    if len(race.players) >= 8:
        if not any(isinstance(p, Bot) for p in race.players):
            return
        race.set_bot(False)
    c.p = Racer(next(i for i in range(8) if all(p.id != i for p in race.players)))
    race.players.append(c.p)
    race.ready()


def handle(c, m):
    if not isinstance(m, dict):
        return
    c.last = time.monotonic()
    if not c.joined:
        c.joined = True
        c.p = next(
            (
                p
                for p in race.players
                if not p.online and p.away < GRACE and p.token == m.get("token")
            ),
            None,
        )
        if c.p:
            c.p.online = True
            c.p.away = 0
        seat(c)
    p = c.p
    if race.phase in ("results", "lobby") and m.get("again"):
        had_bot = any(isinstance(q, Bot) for q in race.players)
        if race.phase == "results":
            race.lobby()
        seat(c)
        if c.p:
            c.p.ready = m["again"] == "play"
            if had_bot and c.p.ready:
                if len(race.players) == 1:
                    race.solo(c.p)
                else:
                    race.set_bot(True)
        race.ready()
        return
    if not p:
        return
    if race.phase == "lobby":
        if "name" in m:
            p.name = ws.clean(m["name"]) or f"DRIVER {p.id+1}"
        if type(m.get("car")) == int and 0 <= m["car"] < 5:
            p.car = m["car"]
        if type(m.get("ready")) == bool:
            p.ready = m["ready"]
        if m.get("solo") is True:
            race.solo(p)
        if type(m.get("bot")) is bool:
            race.set_bot(m["bot"])
        if race.count and type(m.get("vote")) == int and 0 <= m["vote"] < 3:
            p.vote = m["vote"]
        race.ready()
    elif race.phase == "race":
        if isinstance(m.get("keys"), str):
            p.keys = set(m["keys"]) & set("wasdn")
        if m.get("action") in ("q", "e", "r"):
            race.action(p, m["action"])


def writer(c):
    c.send(config)
    while not c.dead:
        data = c.out.get()
        if data is None:
            break
        c.send(data)


def serve(h):
    key = h.headers.get("Sec-WebSocket-Key")
    if not key:
        return h.send_error(400)
    accept = ws.base64.b64encode(
        ws.hashlib.sha1((key + ws.GUID).encode()).digest()
    ).decode()
    h.wfile.write(
        (
            "HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: "
            + accept
            + "\r\n\r\n"
        ).encode()
    )
    h.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    c = ws.Client(h)
    c.out = queue.Queue(2)
    c.joined = False
    c.last = time.monotonic()
    with lock:
        if len(clients) >= 24:
            return
        clients.append(c)
    threading.Thread(target=writer, args=(c,), daemon=True).start()
    try:
        while not c.dead:
            m = ws._frame(c)
            if m is None:
                break
            with lock:
                handle(c, m)
    except (OSError, EOFError, ValueError, RecursionError):
        pass
    finally:
        with lock:
            clients.remove(c)
            c.dead = True
            if not c.out.full():
                c.out.put(None)
            if c.p:
                c.p.online = False
                c.p.keys.clear()
                if race.phase == "lobby":
                    race.players.remove(c.p)
                    race.ready()


def loop():
    deadline = time.monotonic()
    tick = 0
    while True:
        with lock:
            race.step()
            tick += 1
            if clients and tick % (12 if race.phase == "lobby" else 3) == 0:
                for c in clients:
                    if c.joined:
                        seat(c)
                state = race.state()
                for c in clients:
                    if time.monotonic() - c.last > 15:
                        try:
                            c.h.connection.shutdown(socket.SHUT_RDWR)
                        except OSError:
                            pass
                    if c.joined and not c.out.full():
                        c.out.put(
                            dict(
                                state,
                                id=c.p.id if c.p else -1,
                                token=c.p.token if c.p else "",
                            )
                        )
        deadline = max(deadline + DT, time.monotonic() - 0.2)
        time.sleep(max(0, deadline - time.monotonic()))
