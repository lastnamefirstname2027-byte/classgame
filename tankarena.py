"""Tank Arena: diep.io-style free-for-all. Standard library only.

Shoot shapes for XP, level up, spend stat points, upgrade your tank class at levels
10 and 25, and hunt the other tanks. Everyone shares one arena and can drop in at any
time; bots keep it busy when only a few people are on. Reuses the WebSocket helpers
from carball.py.
"""
import base64
import hashlib
import json
import math
import os
import random
import re
import socket
import struct
import sys
import threading
import time
import traceback

from carball import GUID, Client, _frame, clean

WORLD = 3600                 # arena is WORLD x WORLD
TICK = 1 / 30
CELL = 200                   # spatial-hash cell size
MAX_LEVEL = 40
TIER_LEVELS = (10, 25)       # level for the tier-2 class choice (tier 3 is now the Overdrive power-up)
POWER_CAP = 10               # stat points stop here; later levels add only VET_BONUS and a rank
POINTS_PER_LEVEL = 2         # stat points per level up to the cap: 18 in total
VET_BONUS = .002             # after the cap: +0.2% health and bullet damage per level (level 40 = +6%)
RANKS = [(40, "Diamond"), (30, "Gold"), (20, "Silver"), (10, "Bronze")]
STAT_MAX = 7
BOT_TARGET = 8               # bots fill the arena up to this many tanks
BASE_RELOAD = .4             # seconds between shots before any Reload upgrades
BOT_RELOAD, BOT_DAMAGE, BOT_XP = 1.5, .75, .6   # bots shoot slower, hit softer and level up slower
BOT_TURN = 3.5               # how fast a bot can swing its aim (radians per second)
POWERUPS = ["heal", "shield", "speed", "damage", "rapid", "overdrive"]
PU_TIME = {"shield": 6, "speed": 8, "damage": 8, "rapid": 8, "overdrive": 12}   # seconds each effect lasts
PU_MAX, PU_EVERY = 12, 3.5   # power-ups on the map at once, seconds between new ones
BOSS_FIRST, BOSS_EVERY, BOSS_STAY = 120, 180, 150   # first boss, gap between bosses, time before it leaves
BOSS_XP = 5000               # shared by everyone who damaged the boss, by how much they dealt
EMOTES = 6
STREAK_WORDS = {3: "is on a killing spree", 5: "is unstoppable", 8: "is LEGENDARY"}
CLOCK = [0.0]                # arena time, for timed power-up effects
SHAPE_COUNTS = (260, 80, 26)  # squares, triangles, pentagons (+ one alpha pentagon)
ALPHA_RESPAWN = 90
RESPAWN_KEEP = 0.25          # share of your score you keep when you respawn
SPAWN_SHIELD = 4.0
STAT_NAMES = ["Health Regen", "Max Health", "Body Damage", "Bullet Speed",
              "Bullet Penetration", "Bullet Damage", "Reload", "Movement Speed"]
BOT_NAMES = ["REX", "TURBO", "NOVA", "BLITZ", "GHOST", "VIPER", "ATLAS", "ORBIT",
             "PIXEL", "ZED", "KAPPA", "DIESEL", "COMET", "RAVEN", "BOLT", "ONYX"]

# total XP needed to reach each level (index = level)
NEED = [0, 0] + [int(9 * (lv - 1) ** 2.2) for lv in range(2, MAX_LEVEL + 1)]

# sides, radius, hp, xp, contact damage per second, toughness (how much bullet hp it eats), mass
SHAPES = [
    dict(name="square", sides=4, r=18, hp=10, xp=10, body=12, tough=6, mass=.3),
    dict(name="triangle", sides=3, r=18, hp=30, xp=25, body=20, tough=10, mass=.5),
    dict(name="pentagon", sides=5, r=32, hp=100, xp=130, body=30, tough=25, mass=1.5),
    dict(name="alpha pentagon", sides=5, r=95, hp=3000, xp=3000, body=60, tough=80, mass=30),
]


def B(a=0, ln=1.9, w=.84, y=0, rl=1, dm=1, sp=1, pn=1, rc=1, spread=0, delay=0, life=1, tz=0):
    """One barrel. Lengths/widths/offsets are in tank radii; rl/dm/sp/pn are multipliers."""
    return dict(a=math.radians(a), ln=ln, w=w, y=y, rl=rl, dm=dm, sp=sp, pn=pn, rc=rc,
                spread=math.radians(spread), delay=delay, life=life, tz=tz)


CLASSES = {
    "basic": dict(name="Tank", tier=1, up=["twin", "sniper", "machinegun", "flank"], fov=1, b=[B()]),
    "twin": dict(name="Twin", tier=2, up=["triple", "quad"], fov=1,
                 b=[B(y=-.5, w=.7, dm=.65, rc=.75), B(y=.5, w=.7, dm=.65, rc=.75, delay=.5)]),
    "sniper": dict(name="Sniper", tier=2, up=["assassin", "hunter"], fov=1.15,
                   b=[B(ln=2.3, rl=1.5, sp=1.5, rc=1.5, life=1.3)]),
    "machinegun": dict(name="Machine Gun", tier=2, up=["destroyer", "gunner"], fov=1,
                       b=[B(w=.9, tz=1.5, rl=.5, dm=.7, spread=10)]),
    "flank": dict(name="Flank Guard", tier=2, up=["triangle", "twinflank"], fov=1,
                  b=[B(), B(a=180, ln=1.6)]),
    "triple": dict(name="Triple Shot", tier=3, up=[], fov=1,
                   b=[B(a=-45, w=.75, dm=.7, rc=.5), B(w=.75, dm=.7, rc=.5), B(a=45, w=.75, dm=.7, rc=.5)]),
    "quad": dict(name="Quad Tank", tier=3, up=[], fov=1,
                 b=[B(a=a, dm=.75, delay=(i % 2) * .5) for i, a in enumerate((0, 90, 180, 270))]),
    "assassin": dict(name="Assassin", tier=3, up=[], fov=1.35,
                     b=[B(ln=2.7, rl=2, sp=1.8, dm=1.3, rc=2, life=1.5)]),
    "hunter": dict(name="Hunter", tier=3, up=[], fov=1.25,
                   b=[B(ln=2.5, w=.6, rl=1.7, sp=1.6, dm=.85, life=1.3),
                      B(ln=2.15, w=.9, rl=1.7, sp=1.6, dm=.85, life=1.3, delay=.15)]),
    "destroyer": dict(name="Destroyer", tier=3, up=[], fov=1,
                      b=[B(w=1.4, rl=3.6, dm=3.2, pn=2.2, sp=.7, rc=14)]),
    "gunner": dict(name="Gunner", tier=3, up=[], fov=1,
                   b=[B(y=y, w=.42, ln=2.0 if y == 0 else 1.8, rl=.6, dm=.42, sp=1.1, pn=.8, rc=.3, delay=d)
                      for y, d in ((-.45, 0), (0, .33), (.45, .66))]),
    "triangle": dict(name="Tri-Angle", tier=3, up=[], fov=1,
                     b=[B(), B(a=150, ln=1.6, w=.7, rl=.5, dm=.3, pn=.6, rc=2.5, delay=.5),
                        B(a=210, ln=1.6, w=.7, rl=.5, dm=.3, pn=.6, rc=2.5, delay=.5)]),
    "boss": dict(name="Boss", tier=9, up=[], fov=1,
                 b=[B(a=22.5 + 45 * i, ln=1.35, w=.42, rl=1.6, dm=.8, sp=.9, rc=0, delay=(i % 2) * .5) for i in range(8)]
                 + [B(ln=1.65, w=.85, rl=2.4, dm=2.6, pn=3, sp=.85, rc=0)]),
    "twinflank": dict(name="Twin Flank", tier=3, up=[], fov=1,
                      b=[B(y=-.5, w=.7, dm=.6, rc=.6), B(y=.5, w=.7, dm=.6, rc=.6, delay=.5),
                         B(a=180, y=-.5, w=.7, dm=.6, rc=.6), B(a=180, y=.5, w=.7, dm=.6, rc=.6, delay=.5)]),
}
CLS_KEYS = list(CLASSES)
CLS_INDEX = {k: i for i, k in enumerate(CLS_KEYS)}

NCOL, NDEC = 14, 6           # player colours and body decals to choose from (bots use colour -1)
ROCK_COUNT = 24


def make_rocks():
    """Fixed stones to hide behind. Same layout every time the server starts."""
    rng = random.Random(20261219)
    rocks, tries = [], 0
    while len(rocks) < ROCK_COUNT and tries < 5000:
        tries += 1
        r = rng.uniform(55, 120)
        x, y = rng.uniform(r + 200, WORLD - r - 200), rng.uniform(r + 200, WORLD - r - 200)
        if math.hypot(x - WORLD / 2, y - WORLD / 2) < 320 + r:          # keep the pentagon nest open
            continue
        if any(math.hypot(x - a, y - b) < r + rr + 220 for a, b, rr, _ in rocks):
            continue
        n, pts = rng.randint(7, 10), []
        for i in range(n):
            ang = 2 * math.pi * i / n + rng.uniform(-.2, .2)
            d = r * rng.uniform(.9, 1.1)
            pts += [round(x + math.cos(ang) * d, 1), round(y + math.sin(ang) * d, 1)]
        rocks.append((x, y, r, pts))
    return rocks


ROCKS = make_rocks()
ROCK_GRID = {}
for _rk in ROCKS:
    _m = _rk[2] + 160
    for _gx in range(int((_rk[0] - _m) // CELL), int((_rk[0] + _m) // CELL) + 1):
        for _gy in range(int((_rk[1] - _m) // CELL), int((_rk[1] + _m) // CELL) + 1):
            ROCK_GRID.setdefault((_gx, _gy), []).append(_rk)


def rocks_near(x, y):
    return ROCK_GRID.get((int(x // CELL), int(y // CELL)), ())


def in_rock(x, y, pad):
    return any((x - a) ** 2 + (y - b) ** 2 < (r + pad) ** 2 for a, b, r, _ in rocks_near(x, y))


def push_out(o, rad, bounce=False):
    """Move a tank or shape out of any stone it overlaps and stop it moving into the stone."""
    for a, b, r, _ in rocks_near(o.x, o.y):
        dx, dy = o.x - a, o.y - b
        md = r + rad
        d2 = dx * dx + dy * dy
        if d2 < md * md:
            d = math.sqrt(d2) or .01
            nx, ny = dx / d, dy / d
            o.x, o.y = a + nx * md, b + ny * md
            vn = o.vx * nx + o.vy * ny
            if vn < 0:
                o.vx -= vn * nx
                o.vy -= vn * ny
            if bounce and o.dx * nx + o.dy * ny < 0:          # drifting shapes bounce off
                dn = o.dx * nx + o.dy * ny
                o.dx -= 2 * dn * nx
                o.dy -= 2 * dn * ny

LOCK = threading.RLock()
CLIENTS = set()
EVENTS = []                  # kill feed entries waiting to be broadcast
ANN = []                     # big announcements (streaks, bounties, bosses) waiting to be broadcast
_ids = [0]

BEST_FILE = os.path.join(os.path.dirname(os.environ.get("DATA_FILE", "scores.json")) or ".", "tanks_best.json")


def nid():
    _ids[0] += 1
    return _ids[0]


def announce(text, kind):
    ANN.append([text, kind])


def fmt(n):
    return "{:,}".format(int(n))


def power_level(level):
    return min(level, POWER_CAP)


def vet_mult(level):
    return 1 + VET_BONUS * max(0, level - POWER_CAP)


def points_for(level):
    return POINTS_PER_LEVEL * (power_level(level) - 1)


def radius_for(level):
    return 24 * (1 + (power_level(level) - 1) * .012)


def rank_of(level):
    return next((name for lv, name in RANKS if level >= lv), "")


def level_for(xp):
    lv = 1
    while lv < MAX_LEVEL and xp >= NEED[lv + 1]:
        lv += 1
    return lv


# ---------- all-time best scores ----------
def load_best():
    try:
        with open(BEST_FILE, encoding="utf-8") as f:
            d = json.load(f)
            return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


BEST = load_best()


def record_best(t):
    if t.bot or t.xp <= BEST.get(t.name, {}).get("score", 0):
        return
    BEST[t.name] = {"score": int(t.xp), "level": t.level, "cls": CLASSES[t.cls]["name"]}
    try:
        folder = os.path.dirname(BEST_FILE)
        if folder:
            os.makedirs(folder, exist_ok=True)
        tmp = BEST_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(BEST, f)
        os.replace(tmp, BEST_FILE)
    except OSError:
        pass


# ---------- entities ----------
class Shape:
    __slots__ = ("id", "k", "x", "y", "vx", "vy", "dx", "dy", "rot", "vr", "hp")

    def __init__(self, k, x, y):
        self.id, self.k, self.x, self.y = nid(), k, x, y
        a = random.random() * 6.283
        s = random.uniform(3, 9)
        self.dx, self.dy = math.cos(a) * s, math.sin(a) * s
        self.vx, self.vy = self.dx, self.dy
        self.rot, self.vr = random.random() * 6.283, random.uniform(-.4, .4)
        self.hp = SHAPES[k]["hp"]


class PowerUp:
    __slots__ = ("id", "k", "x", "y", "vx", "vy")

    def __init__(self, k, x, y):
        self.id, self.k, self.x, self.y, self.vx, self.vy = nid(), k, x, y, 0.0, 0.0


class Bullet:
    __slots__ = ("id", "owner", "x", "y", "vx", "vy", "r", "dmg", "hp", "life", "hit", "col")

    def __init__(self, owner, x, y, vx, vy, r, dmg, hp, life, col):
        self.id, self.owner = nid(), owner
        self.x, self.y, self.vx, self.vy = x, y, vx, vy
        self.r, self.dmg, self.hp, self.life = r, dmg, hp, life
        self.hit = []
        self.col = col


class Tank:
    def __init__(self, name, client=None):
        self.id = nid()
        self.name, self.c, self.bot = name, client, client is None
        self.alive = False
        self.xp, self.level, self.points = 0, 1, 0
        self.stats = [0] * 8
        self.cls = "basic"
        self.x = self.y = WORLD / 2
        self.vx = self.vy = 0.0
        self.a, self.mx, self.my, self.fire, self.auto = 0.0, 0.0, 0.0, False, False
        self.hp = self.mhp = 50.0
        self.r = 24.0
        self.reload = [0.0]
        self.last_hit, self.inv, self.kills, self.born, self.died = 0.0, 0.0, 0, 0.0, 0.0
        self.killer = ""
        self.col, self.dec = -1, 0                             # bots stay colour -1
        self.dead_info = None
        self.prio, self.strafe, self.strafe_t = [], 1, 0.0     # bot brain
        self.grudge, self.grudge_t = 0, -99.0                  # who hit this tank last
        self.weak = self.bot                                   # bots get the handicaps above
        self.aim_err, self.lead_k, self.aim_t = 0.0, .5, 0.0
        self.boss, self.boss_hp, self.dmg_by, self.leave_at = False, 0, {}, 0.0
        self.fx = {}                                           # power-up name -> when it wears off
        self.od = ""                                           # tank class while Overdrive lasts
        self.notes = []                                        # power-ups picked up, for this player's screen
        self.streak = 0
        self.say, self.say_t, self.emo, self.emo_t = "", 0.0, -1, 0.0

    def has(self, k):
        return self.fx.get(k, 0) > CLOCK[0]

    def ecls(self):
        """The class the tank fights as right now (its Overdrive form while that lasts)."""
        return self.od if self.od and self.has("overdrive") else self.cls

    # derived stats
    def max_hp(self):
        if self.boss:
            return self.boss_hp
        return (50 + 2 * (power_level(self.level) - 1) + 20 * self.stats[1]) * vet_mult(self.level)

    def body(self):
        if self.boss:
            return 90
        return 30 + 12 * self.stats[2]

    def bspeed(self):
        if self.boss:
            return 430
        return 520 * (1 + .07 * self.stats[3])

    def bpen(self):
        if self.boss:
            return 30
        return 10 + 6 * self.stats[4]

    def bdmg(self):
        if self.boss:
            return 9
        return (7 * (1 + .25 * self.stats[5]) * (BOT_DAMAGE if self.weak else 1) * (2 if self.has("damage") else 1)
                * vet_mult(self.level))

    def reload_time(self):
        if self.boss:
            return .5
        return BASE_RELOAD * .88 ** self.stats[6] * (BOT_RELOAD if self.weak else 1) * (.5 if self.has("rapid") else 1)

    def speed(self):
        if self.boss:
            return 115
        bonus = (1.12 if self.ecls() == "triangle" else 1) * (1.45 if self.has("speed") else 1)
        return 285 * (1 + .07 * self.stats[7]) * (1 - .006 * (power_level(self.level) - 1)) * bonus

    def fov(self):
        return CLASSES[self.ecls()]["fov"] * (1 + .006 * (power_level(self.level) - 1))

    def choices(self):
        c = CLASSES[self.cls]
        if c["tier"] == 1 and self.level >= TIER_LEVELS[0]:        # only the one choice at level 10
            return c["up"]
        return []

    def set_level(self):
        old = self.mhp
        self.level = level_for(self.xp)
        self.mhp = self.max_hp()
        self.hp = min(self.mhp, self.hp + max(0, self.mhp - old))
        self.r = radius_for(self.level)


class Arena:
    def __init__(self):
        self.tanks = []
        self.shapes = []
        self.bullets = []
        self.alpha_at = 0.0
        self.now = 0.0
        self.pups, self.pu_at = [], 0.0
        self.boss, self.boss_at, self.lead_id = None, BOSS_FIRST, 0
        self.sgrid, self.bgrid = {}, {}
        for k, n in enumerate(SHAPE_COUNTS):
            for _ in range(n):
                self.spawn_shape(k)
        self.spawn_shape(3)

    # ---------- spawning ----------
    def spawn_shape(self, k):
        for _ in range(20):
            if k == 3:
                x, y = WORLD / 2 + random.uniform(-150, 150), WORLD / 2 + random.uniform(-150, 150)
            elif k == 2 and random.random() < .7:                  # pentagon nest in the middle
                a, d = random.random() * 6.283, random.uniform(0, 650)
                x, y = WORLD / 2 + math.cos(a) * d, WORLD / 2 + math.sin(a) * d
            else:
                x, y = random.uniform(80, WORLD - 80), random.uniform(80, WORLD - 80)
            if in_rock(x, y, SHAPES[k]["r"] + 15):
                continue
            if all((t.x - x) ** 2 + (t.y - y) ** 2 > 350 ** 2 for t in self.tanks if t.alive):
                self.shapes.append(Shape(k, x, y))
                return                                   # no good spot: try again next tick

    def safe_spot(self, pad=60):
        best, bd = (WORLD / 2, WORLD / 2), -1
        for _ in range(25):
            x, y = random.uniform(250, WORLD - 250), random.uniform(250, WORLD - 250)
            if in_rock(x, y, pad):
                continue
            d = min([(t.x - x) ** 2 + (t.y - y) ** 2 for t in self.tanks if t.alive] or [1e12])
            if d > bd:
                best, bd = (x, y), d
            if d > 900 ** 2:
                break
        return best

    def spawn_tank(self, t, keep=0):
        t.xp = min(int(keep), NEED[15])
        t.level, t.stats, t.cls = level_for(t.xp), [0] * 8, "basic"
        t.points = points_for(t.level)
        t.mhp = t.hp = t.max_hp()
        t.r = radius_for(t.level)
        t.x, t.y = self.safe_spot()
        t.vx = t.vy = 0.0
        t.reload = [0.0] * len(CLASSES["basic"]["b"])
        t.alive, t.inv, t.kills, t.born = True, SPAWN_SHIELD, 0, self.now
        t.last_hit, t.killer, t.dead_info = self.now - 99, "", None
        t.fire = False
        t.fx, t.notes, t.streak, t.say, t.emo, t.od = {}, [], 0, "", -1, ""
        if t.bot:
            t.prio = random.choice([[5, 4, 6, 3, 7, 1, 0, 2], [6, 5, 4, 3, 1, 7, 0, 2], [2, 1, 7, 0, 5, 4, 6, 3],
                                    [5, 6, 4, 7, 3, 1, 0, 2]])
        if t not in self.tanks:
            self.tanks.append(t)

    def spawn_pup(self):
        for _ in range(20):
            x, y = random.uniform(150, WORLD - 150), random.uniform(150, WORLD - 150)
            if not in_rock(x, y, 40):
                self.pups.append(PowerUp(random.randrange(len(POWERUPS)), x, y))
                return

    def pickup(self, t, p):
        name = POWERUPS[p.k]
        if name == "heal":
            t.hp = t.mhp
        else:
            t.fx[name] = self.now + PU_TIME[name]
        if name == "overdrive":                  # evolve to a tier-3 form of your tank for a while
            ups = CLASSES[t.cls]["up"]
            if CLASSES[t.cls]["tier"] == 2:
                t.od = random.choice(ups)
            else:
                t.od = random.choice([k for k in CLASSES if CLASSES[k]["tier"] == 3])
        t.notes.append(p.k)
        p.k = -1

    def spawn_boss(self):
        humans = sum(1 for t in self.tanks if not t.bot and t.alive)
        b = Tank("BOSS")
        b.boss, b.weak, b.col, b.cls, b.level = True, False, -2, "boss", 45
        b.boss_hp = 2500 + 1000 * min(humans, 6)
        b.mhp = b.hp = b.boss_hp
        b.r = 78
        b.x, b.y = self.safe_spot(110)
        b.reload = [0.0] * len(CLASSES["boss"]["b"])
        b.alive, b.inv, b.born, b.leave_at = True, 0, self.now, self.now + BOSS_STAY
        self.tanks.append(b)
        self.boss = b
        announce("A BOSS has appeared! Team up and take it down", "boss")

    def remove_boss(self):
        if self.boss in self.tanks:
            self.tanks.remove(self.boss)
        self.boss, self.boss_at = None, self.now + BOSS_EVERY

    def boss_down(self, b):
        total = sum(b.dmg_by.values()) or 1
        byid = {t.id: t for t in self.tanks}
        best, best_d = None, 0
        for tid, d in b.dmg_by.items():
            o = byid.get(tid)
            if o is None or not o.alive:
                continue
            self.give_xp(o, max(200, BOSS_XP * d / total))
            if d > best_d:
                best, best_d = o, d
        announce("BOSS defeated!" + (" Top damage: " + best.name if best else ""), "boss")
        EVENTS.append([best.name if best else "Everyone", "BOSS"])
        self.remove_boss()

    def bounty(self, t):
        """Extra XP for whoever destroys this tank: for long kill streaks and for the leader."""
        if t.boss:
            return 0
        b = 150 * t.streak if t.streak >= 3 else 0
        if t.id == self.lead_id and t.xp >= 1000 and sum(1 for o in self.tanks if o.alive and not o.boss) > 2:
            b += int(t.xp * .2)
        return min(b, 10000)

    # ---------- progression ----------
    def give_xp(self, t, n):
        if not t.alive or t.boss:
            return
        old = t.level
        t.xp = min(t.xp + int(n * (BOT_XP if t.weak else 1)), 10 ** 7)
        t.set_level()
        t.points += points_for(t.level) - points_for(old)
        if not t.bot and rank_of(t.level) != rank_of(old) and t.level >= 20:
            announce("%s reached %s rank!" % (t.name, rank_of(t.level)), "streak")

    def upgrade_stat(self, t, i):
        if t.alive and 0 <= i < 8 and t.points > 0 and t.stats[i] < STAT_MAX:
            t.stats[i] += 1
            t.points -= 1
            if i == 1:
                t.mhp = t.max_hp()
                t.hp = min(t.mhp, t.hp + 20)

    def upgrade_class(self, t, key):
        if t.alive and key in t.choices():
            t.cls = key
            t.reload = [0.0] * len(CLASSES[key]["b"])

    # ---------- damage ----------
    def hurt(self, t, dmg, by):
        if t.inv > 0 or not t.alive or t.has("shield"):
            return
        if t.boss and isinstance(by, Tank):
            t.dmg_by[by.id] = t.dmg_by.get(by.id, 0) + min(dmg, max(t.hp, 0))
        t.hp -= dmg
        t.last_hit = self.now
        if isinstance(by, Tank) and by is not t:
            t.grudge, t.grudge_t = by.id, self.now
        if t.hp <= 0:
            self.kill(t, by)

    def kill(self, t, by):
        t.alive = False
        t.died = self.now
        if t.boss:
            return self.boss_down(t)
        if isinstance(by, Tank):
            t.killer = by.name
            if by.alive and by is not t and not by.boss:
                bonus = self.bounty(t)
                by.kills += 1
                self.give_xp(by, min(30 + t.xp // 4, 8000) + bonus)
                if t.streak >= 3:
                    announce("%s ended %s's %d-kill streak! +%s" % (by.name, t.name, t.streak, fmt(bonus)), "bounty")
                elif bonus:
                    announce("%s took down the leader %s! +%s" % (by.name, t.name, fmt(bonus)), "bounty")
                by.streak += 1
                n = by.streak
                word = STREAK_WORDS.get(n) or ("is godlike" if n >= 10 and n % 5 == 0 else "")
                if word and (not by.bot or n in (5, 10)):          # bots only get the big ones
                    announce("%s %s! (%d kills)" % (by.name, word, n), "streak")
                if by.bot and random.random() < .3:
                    by.emo, by.emo_t = random.choice((1, 2, 5)), self.now + 2.5
        else:
            t.killer = by or "an accident"
        t.dead_info = {"by": t.killer, "score": int(t.xp), "lv": t.level, "cls": CLASSES[t.cls]["name"],
                       "kills": t.kills, "secs": int(self.now - t.born)}
        EVENTS.append([t.killer, t.name])
        record_best(t)

    def shape_dead(self, s, by):
        s.hp = 0
        if isinstance(by, Tank):
            self.give_xp(by, SHAPES[s.k]["xp"])
        if s.k == 3:
            self.alpha_at = self.now + ALPHA_RESPAWN

    # ---------- simulation ----------
    def step(self, dt):
        self.now += dt
        now = CLOCK[0] = self.now
        tanks = [t for t in self.tanks if t.alive]
        byid = {t.id: t for t in self.tanks}

        for t in tanks:
            if t.boss:
                self.boss_think(t, tanks)
            elif t.bot:
                self.bot_think(t, tanks)
            if t.fx:
                t.fx = {k: v for k, v in t.fx.items() if v > now}
            # movement: ease toward the wanted velocity (recoil and knockback fade out naturally)
            sp = t.speed()
            k = min(1.0, dt * 6)
            t.vx += (t.mx * sp - t.vx) * k
            t.vy += (t.my * sp - t.vy) * k
            t.x = min(max(t.x + t.vx * dt, t.r), WORLD - t.r)
            t.y = min(max(t.y + t.vy * dt, t.r), WORLD - t.r)
            push_out(t, t.r)
            if t.inv > 0:
                t.inv -= dt
            rate = 0 if t.boss else t.mhp * (.004 + .004 * t.stats[0]) * (5 if now - t.last_hit > 8 else 1)
            t.hp = min(t.mhp, t.hp + rate * dt)
            self.shoot(t, dt)

        # power-ups
        for t in tanks:
            if t.boss:
                continue
            for p in self.pups:
                if p.k >= 0 and (p.x - t.x) ** 2 + (p.y - t.y) ** 2 < (t.r + 22) ** 2:
                    self.pickup(t, p)
        self.pups = [p for p in self.pups if p.k >= 0]
        if len(self.pups) < PU_MAX and now >= self.pu_at:
            self.spawn_pup()
            self.pu_at = now + PU_EVERY

        # bullets
        live = []
        for b in self.bullets:
            b.life -= dt
            b.x += b.vx * dt
            b.y += b.vy * dt
            if b.life > 0 and b.hp > 0 and -50 < b.x < WORLD + 50 and -50 < b.y < WORLD + 50 \
                    and not in_rock(b.x, b.y, b.r):
                live.append(b)
        self.bullets = live

        # shapes drift, spin and shake off knockback
        k = min(1.0, dt * 2)
        for s in self.shapes:
            s.vx += (s.dx - s.vx) * k
            s.vy += (s.dy - s.vy) * k
            s.x += s.vx * dt
            s.y += s.vy * dt
            s.rot += s.vr * dt
            r = SHAPES[s.k]["r"]
            if s.x < r or s.x > WORLD - r:
                s.dx, s.x = -s.dx, min(max(s.x, r), WORLD - r)
            if s.y < r or s.y > WORLD - r:
                s.dy, s.y = -s.dy, min(max(s.y, r), WORLD - r)
            push_out(s, r, bounce=True)

        # spatial hashes
        sg, bg = {}, {}
        for s in self.shapes:
            sg.setdefault((int(s.x // CELL), int(s.y // CELL)), []).append(s)
        for b in self.bullets:
            bg.setdefault((int(b.x // CELL), int(b.y // CELL)), []).append(b)
        self.sgrid, self.bgrid = sg, bg

        # bullet vs bullet (different owners cancel each other out)
        for b in self.bullets:
            if b.hp <= 0:
                continue
            cx, cy = int(b.x // CELL), int(b.y // CELL)
            for gx in (cx - 1, cx, cx + 1):
                for gy in (cy - 1, cy, cy + 1):
                    for o in bg.get((gx, gy), ()):
                        if o.id > b.id and o.owner != b.owner and o.hp > 0:
                            rr = b.r + o.r
                            if (o.x - b.x) ** 2 + (o.y - b.y) ** 2 < rr * rr:
                                b.hp, o.hp = b.hp - o.dmg, o.hp - b.dmg

        # bullet vs shapes and tanks
        for b in self.bullets:
            if b.hp <= 0:
                continue
            owner = byid.get(b.owner)
            cx, cy = int(b.x // CELL), int(b.y // CELL)
            for gx in (cx - 1, cx, cx + 1):
                for gy in (cy - 1, cy, cy + 1):
                    for s in sg.get((gx, gy), ()):
                        if s.hp <= 0 or s.id in b.hit:
                            continue
                        info = SHAPES[s.k]
                        rr = b.r + info["r"]
                        dx, dy = s.x - b.x, s.y - b.y
                        if dx * dx + dy * dy < rr * rr:
                            b.hit.append(s.id)
                            s.hp -= b.dmg
                            push = 140 / info["mass"]
                            spd = math.hypot(b.vx, b.vy) or 1
                            s.vx += b.vx / spd * push
                            s.vy += b.vy / spd * push
                            b.hp -= info["tough"]
                            if s.hp <= 0:
                                self.shape_dead(s, owner)
                            if b.hp <= 0:
                                break
                    if b.hp <= 0:
                        break
                if b.hp <= 0:
                    break
            if b.hp <= 0:
                continue
            for t in tanks:
                if t.id == b.owner or not t.alive or t.id in b.hit:
                    continue
                rr = b.r + t.r
                dx, dy = t.x - b.x, t.y - b.y
                if dx * dx + dy * dy < rr * rr:
                    b.hit.append(t.id)
                    if t.inv <= 0:
                        spd = math.hypot(b.vx, b.vy) or 1
                        t.vx += b.vx / spd * 40
                        t.vy += b.vy / spd * 40
                    self.hurt(t, b.dmg, owner or "a stray bullet")
                    b.hp -= 15 + 4 * t.stats[2]
                    if b.hp <= 0:
                        break

        # tank vs shape contact
        for t in tanks:
            if not t.alive:
                continue
            cx, cy = int(t.x // CELL), int(t.y // CELL)
            for gx in (cx - 1, cx, cx + 1):
                for gy in (cy - 1, cy, cy + 1):
                    for s in sg.get((gx, gy), ()):
                        if s.hp <= 0:
                            continue
                        info = SHAPES[s.k]
                        rr = t.r + info["r"] * .9
                        dx, dy = s.x - t.x, s.y - t.y
                        d2 = dx * dx + dy * dy
                        if d2 < rr * rr:
                            d = math.sqrt(d2) or .01
                            nx, ny, over = dx / d, dy / d, rr - d
                            w = info["mass"] / (info["mass"] + 1)          # heavier shapes push the tank more
                            s.x += nx * over * (1 - w)
                            s.y += ny * over * (1 - w)
                            t.x -= nx * over * w
                            t.y -= ny * over * w
                            s.vx += nx * 60
                            s.vy += ny * 60
                            s.hp -= t.body() * dt
                            if s.hp <= 0:
                                self.shape_dead(s, t)
                            self.hurt(t, info["body"] * dt, "a " + info["name"])
                            if not t.alive:
                                break
                    if not t.alive:
                        break
                if not t.alive:
                    break

        # tank vs tank ramming
        for i, a in enumerate(tanks):
            for b in tanks[i + 1:]:
                if not (a.alive and b.alive):
                    continue
                rr = a.r + b.r
                dx, dy = b.x - a.x, b.y - a.y
                d2 = dx * dx + dy * dy
                if d2 < rr * rr:
                    d = math.sqrt(d2) or .01
                    nx, ny, over = dx / d, dy / d, (rr - d) / 2
                    a.x -= nx * over
                    a.y -= ny * over
                    b.x += nx * over
                    b.y += ny * over
                    a.vx -= nx * 80
                    a.vy -= ny * 80
                    b.vx += nx * 80
                    b.vy += ny * 80
                    da, db = a.body() * dt, b.body() * dt
                    self.hurt(b, da, a)
                    self.hurt(a, db, b)

        # shoves from ramming must not leave anything inside a stone
        for t in tanks:
            if t.alive:
                push_out(t, t.r)

        # clean up and refill
        self.shapes = [s for s in self.shapes if s.hp > 0]
        self.bullets = [b for b in self.bullets if b.hp > 0]
        counts = [0, 0, 0, 0]
        for s in self.shapes:
            counts[s.k] += 1
        for k, n in enumerate(SHAPE_COUNTS):
            for _ in range(min(n - counts[k], 2)):
                self.spawn_shape(k)
        if counts[3] == 0 and now >= self.alpha_at:
            self.spawn_shape(3)
        for t in self.tanks:
            if t.bot and not t.boss and not t.alive and now - t.died > 3:
                self.spawn_tank(t, t.xp * RESPAWN_KEEP)
        if self.boss is not None and self.boss.alive and now > self.boss.leave_at:
            announce("The boss got away...", "boss")
            self.remove_boss()
        elif self.boss is None and now >= self.boss_at and any(t.alive and not t.bot for t in self.tanks):
            self.spawn_boss()
        ld = self.leader()
        self.lead_id = ld.id if ld else 0

    def shoot(self, t, dt):
        cls = CLASSES[t.ecls()]
        firing = t.fire or t.auto
        base = t.reload_time()
        for i, br in enumerate(cls["b"]):
            if i >= len(t.reload):
                t.reload.append(0.0)
            rt = base * br["rl"]
            if not firing:
                t.reload[i] = max(t.reload[i] - dt, br["delay"] * rt)   # stay staggered (twin, quad...)
                continue
            t.reload[i] -= dt
            if t.reload[i] > 0:
                continue
            t.reload[i] += rt
            if t.reload[i] < 0:
                t.reload[i] = 0
            a = t.a + br["a"] + random.uniform(-br["spread"], br["spread"])
            ca, sa = math.cos(a), math.sin(a)
            ln, off = br["ln"] * t.r, br["y"] * t.r
            x = t.x + ca * ln - sa * off
            y = t.y + sa * ln + ca * off
            spd = t.bspeed() * br["sp"]
            r = br["w"] * t.r * .5 * (1.25 if br["tz"] else 1)
            self.bullets.append(Bullet(t.id, x, y, ca * spd + t.vx * .2, sa * spd + t.vy * .2, r,
                                       t.bdmg() * br["dm"], t.bpen() * br["pn"], 1.6 * br["life"], t.col))
            t.vx -= ca * br["rc"] * 9
            t.vy -= sa * br["rc"] * 9
            t.inv = 0                                  # shooting ends spawn protection

    # ---------- bots ----------
    def bot_think(self, t, tanks):
        while t.points > 0:
            for i in t.prio:
                if t.stats[i] < STAT_MAX:
                    self.upgrade_stat(t, i)
                    break
            else:
                break
        ch = t.choices()
        if ch:
            self.upgrade_class(t, random.choice(ch))
        if self.now > t.strafe_t:
            t.strafe, t.strafe_t = random.choice((-1, 1)), self.now + random.uniform(1.5, 4)

        enemy, ed, foe = None, 1e9, None
        for o in tanks:
            if o is not t and o.alive:
                d = math.hypot(o.x - t.x, o.y - t.y)
                if d < ed:
                    enemy, ed = o, d
                if o.id == t.grudge and self.now - t.grudge_t < 8 and d < (700 if t.weak else 900):
                    foe = o                                   # it shot us recently: fight back
        low = t.hp < t.mhp * (.5 if t.weak else .35)
        target, mode = None, "farm"
        if enemy and ed < 600 and low:
            target, mode = enemy, "flee"
        elif foe is not None and foe.inv <= 0:
            target, mode = foe, "fight"
        elif enemy and ed < 420 and 5 <= enemy.level <= t.level and enemy.inv <= 0:
            target, mode = enemy, "fight"     # picks on smaller tanks nearby, but leaves new players alone
        else:
            pu = min(self.pups, key=lambda q: (q.x - t.x) ** 2 + (q.y - t.y) ** 2, default=None)
            if pu is not None and math.hypot(pu.x - t.x, pu.y - t.y) < 450:
                target, mode = pu, "grab"          # bots go for power-ups that are close by
        if target is None and mode == "farm":
            best, bs = None, 0
            cx, cy = int(t.x // CELL), int(t.y // CELL)
            for gx in range(cx - 3, cx + 4):
                for gy in range(cy - 3, cy + 4):
                    for s in self.sgrid.get((gx, gy), ()):
                        if s.hp <= 0 or (s.k == 3 and t.level < 25):
                            continue
                        d = math.hypot(s.x - t.x, s.y - t.y)
                        v = SHAPES[s.k]["xp"] / (d + 250)
                        if v > bs:
                            best, bs = s, v
            target = best

        mx = my = 0.0
        t.fire = False
        if target is not None:
            dx, dy = target.x - t.x, target.y - t.y
            d = math.hypot(dx, dy) or 1
            lead = d / (t.bspeed() or 1) * (t.lead_k if t.weak else 1)
            px, py = target.x + target.vx * lead, target.y + target.vy * lead
            want_a = math.atan2(py - t.y, px - t.x)
            if t.weak:                         # sloppy aim that swings over slowly, so players can dodge
                if self.now > t.aim_t:
                    t.aim_err, t.lead_k = random.uniform(-.22, .22), random.uniform(.2, .8)
                    t.aim_t = self.now + random.uniform(.4, .9)
                want_a += t.aim_err if mode != "farm" else t.aim_err * .3
                diff = (want_a - t.a + math.pi) % (2 * math.pi) - math.pi
                t.a += max(-BOT_TURN * TICK, min(BOT_TURN * TICK, diff))
            else:
                t.a = want_a
            aimed = abs((want_a - t.a + math.pi) % (2 * math.pi) - math.pi) < .3
            ux, uy = dx / d, dy / d
            want = 380 if mode == "fight" else -100 if mode == "grab" else 230
            if mode == "flee":
                mx, my = -ux - uy * t.strafe * .6, -uy + ux * t.strafe * .6
            elif d > want + 60:
                mx, my = ux, uy
            elif d < want - 60:
                mx, my = -ux, -uy
            else:
                mx, my = -uy * t.strafe, ux * t.strafe
            t.fire = aimed and mode != "grab" and d < (900 if mode != "farm" else 600)
        else:
            mx, my = (WORLD / 2 - t.x), (WORLD / 2 - t.y)
        self.steer(t, mx, my)

    def steer(self, t, mx, my):
        """Set a bot's movement, bending around stones and away from the arena edge."""
        n = math.hypot(mx, my)
        if n > 0:
            mx, my = mx / n, my / n
            for a, b, r, _ in rocks_near(t.x, t.y):
                dx, dy = a - t.x, b - t.y
                if dx * mx + dy * my > 0 and math.hypot(dx, dy) < r + t.r + 140:
                    side = dx * -my + dy * mx              # which side of our path the stone is on
                    if abs(side) < r + t.r + 25:
                        sgn = -1 if side > 0 else 1
                        mx, my = mx + -my * sgn * 1.6, my + mx * sgn * 1.6
        m = 200
        if t.x < m:
            mx += 1
        elif t.x > WORLD - m:
            mx -= 1
        if t.y < m:
            my += 1
        elif t.y > WORLD - m:
            my -= 1
        n = math.hypot(mx, my)
        t.mx, t.my = (mx / n, my / n) if n > 0 else (0.0, 0.0)

    def boss_think(self, b, tanks):
        """The boss lumbers after the nearest tank, turning its big cannon slowly toward it."""
        target, td = None, 1400.0
        for o in tanks:
            if o is not b and o.alive and o.inv <= 0:
                d = math.hypot(o.x - b.x, o.y - b.y)
                if d < td:
                    target, td = o, d
        if self.now > b.strafe_t:
            b.strafe, b.strafe_t = random.choice((-1, 1)), self.now + random.uniform(2, 5)
        b.fire = False
        if target is None:
            b.a += .4 * TICK
            return self.steer(b, WORLD / 2 - b.x, WORLD / 2 - b.y)
        want = math.atan2(target.y - b.y, target.x - b.x)
        diff = (want - b.a + math.pi) % (2 * math.pi) - math.pi
        b.a += max(-1.3 * TICK, min(1.3 * TICK, diff))
        ux, uy = (target.x - b.x) / (td or 1), (target.y - b.y) / (td or 1)
        if td > 420:
            mx, my = ux, uy
        elif td < 260:
            mx, my = -ux, -uy
        else:
            mx, my = -uy * b.strafe, ux * b.strafe
        b.fire = td < 950
        self.steer(b, mx, my)

    # ---------- network snapshots ----------
    def leader(self):
        alive = [t for t in self.tanks if t.alive and not t.boss]
        return max(alive, key=lambda t: t.xp) if alive else None

    def view(self, c, tick):
        t = c.p
        if t is not None and t.alive:
            cx, cy, fov = t.x, t.y, t.fov()
        elif t is not None and t.dead_info:
            cx, cy, fov = t.x, t.y, t.fov()
        else:
            ld = self.leader()
            cx, cy, fov = (ld.x, ld.y, 1.1) if ld else (WORLD / 2, WORLD / 2, 1.1)
        hh = 500 * fov
        hw = hh * c.asp
        x0, x1, y0, y1 = cx - hw - 120, cx + hw + 120, cy - hh - 120, cy + hh + 120
        gx0, gx1, gy0, gy1 = int(x0 // CELL), int(x1 // CELL), int(y0 // CELL), int(y1 // CELL)
        sh, bu = [], []
        for gx in range(gx0, gx1 + 1):
            for gy in range(gy0, gy1 + 1):
                for s in self.sgrid.get((gx, gy), ()):
                    if s.hp > 0:
                        sh.append([s.id, s.k, int(s.x), int(s.y), round(s.rot, 2),
                                   int(100 * s.hp / SHAPES[s.k]["hp"])])
                for b in self.bgrid.get((gx, gy), ()):
                    if b.hp > 0:
                        bu.append([b.id, int(b.x), int(b.y), int(b.r), b.owner, b.col])
        now = self.now
        tk = [[o.id, int(o.x), int(o.y), round(o.a, 2), round(o.r, 1), CLS_INDEX[o.ecls()],
               int(100 * max(o.hp, 0) / o.mhp), o.name, o.level, 1 if o.inv > 0 else 0, o.col, o.dec,
               sum(1 << i for i, k in enumerate(("shield", "speed", "damage", "rapid", "overdrive")) if o.fx.get(k, 0) > now),
               o.say if o.say_t > now else "", o.emo if o.emo_t > now else -1, self.bounty(o),
               1 if o.id == self.lead_id else 0]
              for o in self.tanks if o.alive and x0 < o.x < x1 and y0 < o.y < y1]
        pu = [[p.id, p.k, int(p.x), int(p.y)] for p in self.pups if x0 < p.x < x1 and y0 < p.y < y1]
        msg = {"t": "s", "v": [int(cx), int(cy), int(hh)], "k": tk, "h": sh, "b": bu, "u": pu}
        if t is not None:
            msg["me"] = {"id": t.id, "alive": t.alive, "xp": int(t.xp), "lv": t.level, "pts": t.points,
                         "st": t.stats, "cls": CLS_INDEX[t.ecls()], "ch": [CLS_INDEX[k] for k in t.choices()],
                         "hp": int(t.hp), "mhp": int(t.mhp), "kills": t.kills, "auto": t.auto,
                         "x": int(t.x), "y": int(t.y), "dead": t.dead_info, "col": t.col, "dec": t.dec,
                         "fx": [[k, round(v - now, 1)] for k, v in t.fx.items() if v > now],
                         "nt": t.notes, "streak": t.streak, "bounty": self.bounty(t)}
            t.notes = []
        if tick % 10 == 0:
            ranked = sorted((o for o in self.tanks if o.alive and not o.boss), key=lambda o: -o.xp)
            ld = ranked[0] if ranked else None
            msg["lb"] = [[o.name, int(o.xp), o.id, CLS_INDEX[o.cls], o.col, o.level] for o in ranked[:10]]
            msg["tk"] = sorted({o.col for o in self.tanks if not o.bot and o is not t})
            msg["ld"] = [int(ld.x), int(ld.y), ld.id] if ld else None
            msg["n"] = sum(1 for o in self.tanks if not o.bot)
            b = self.boss
            msg["boss"] = ([int(b.x), int(b.y), int(100 * max(b.hp, 0) / b.mhp), int(b.leave_at - now)]
                           if b is not None and b.alive else None)
        return msg

    def balance_bots(self):
        humans = sum(1 for t in self.tanks if not t.bot)
        want = max(0, BOT_TARGET - humans) if CLIENTS else 0     # bots only while someone is watching
        bots = [t for t in self.tanks if t.bot and not t.boss]
        while len(bots) > want:
            gone = min(bots, key=lambda t: (t.alive, t.xp))
            bots.remove(gone)
            self.tanks.remove(gone)
        used = {t.name for t in self.tanks}
        while len(bots) < want:
            name = next((n for n in random.sample(BOT_NAMES, len(BOT_NAMES)) if "BOT " + n not in used), "BOT")
            t = Tank("BOT " + name if name != "BOT" else "BOT")
            used.add(t.name)
            self.spawn_tank(t, random.choice((0, 0, 100, 300, 600)))
            bots.append(t)


ARENA = Arena()


# ---------- messages from browsers ----------
def handle(c, m):
    t = m.get("t")
    with LOCK:
        if t == "hello":
            c.asp = min(max(float(m.get("asp", 1.6)), 1.0), 2.6)
            if m.get("name"):
                c.name = clean(m["name"]) or "TANK"
        elif t == "asp":
            c.asp = min(max(float(m.get("v", 1.6)), 1.0), 2.6)
        elif t == "play":
            name = clean(m.get("name", "")) or c.name or "TANK"
            p = c.p
            if p is None:
                p = c.p = Tank(name, c)
                pick_look(p, m)
                ARENA.spawn_tank(p)
                ARENA.balance_bots()
            elif not p.alive and ARENA.now - p.died > 1:
                keep = p.xp * RESPAWN_KEEP
                p.name = name
                pick_look(p, m)
                ARENA.spawn_tank(p, keep)
        elif t == "chat" and c.p is not None:
            text = re.sub(r"[\x00-\x1f\x7f]", "", str(m.get("m", ""))).strip()[:80]
            now = time.time()
            if text and now - c.last > .7:
                c.last = now
                p = c.p
                p.say, p.say_t = text, ARENA.now + 5            # speech bubble over the tank
                msg = {"t": "chat", "n": p.name, "c": p.col, "m": text}
                for x in list(CLIENTS):
                    x.send(msg)
        elif t == "emo" and c.p is not None and c.p.alive:
            i = int(m.get("e", -1))
            now = time.time()
            if 0 <= i < EMOTES and now - c.last_emo > .8:
                c.last_emo = now
                c.p.emo, c.p.emo_t = i, ARENA.now + 2.5
        elif c.p is not None and c.p.alive:
            p = c.p
            if t == "in":
                mx, my = float(m.get("mx", 0)), float(m.get("my", 0))
                n = math.hypot(mx, my)
                p.mx, p.my = (mx / n, my / n) if n > 0 else (0.0, 0.0)
                a = float(m.get("a", 0))
                if math.isfinite(a):
                    p.a = a
                p.fire = bool(m.get("f"))
            elif t == "auto":
                p.auto = not p.auto
            elif t == "up":
                ARENA.upgrade_stat(p, int(m.get("s", -1)))
            elif t == "cls":
                ARENA.upgrade_class(p, CLS_KEYS[int(m.get("c", 0)) % len(CLS_KEYS)])


def pick_look(p, m):
    """Each player gets their chosen colour unless another player already has it."""
    try:
        want, dec = int(m.get("col", 0)), int(m.get("dec", 0))
    except (TypeError, ValueError):
        want, dec = 0, 0
    p.dec = dec if 0 <= dec < NDEC else 0
    taken = {o.col for o in ARENA.tanks if not o.bot and o is not p}
    if 0 <= want < NCOL and want not in taken:
        p.col = want
    else:
        free = [i for i in range(NCOL) if i not in taken]
        p.col = free[0] if free else want % NCOL


def drop(c):
    p = c.p
    if p is not None:
        if p.alive:
            record_best(p)
        if p in ARENA.tanks:
            ARENA.tanks.remove(p)
        c.p = None
    ARENA.balance_bots()


def config():
    return {"t": "cfg", "world": WORLD, "need": NEED, "stats": STAT_NAMES, "smax": STAT_MAX,
            "tiers": TIER_LEVELS, "cap": POWER_CAP, "vet": VET_BONUS, "ranks": RANKS, "shapes": [[s["sides"], s["r"]] for s in SHAPES],
            "ncol": NCOL, "ndec": NDEC, "pups": POWERUPS, "putime": PU_TIME, "rocks": [[round(x), round(y), round(r), pts] for x, y, r, pts in ROCKS],
            "cls": [[CLASSES[k]["name"], [[round(b["a"], 3), b["ln"], b["w"], b["y"], b["tz"]] for b in CLASSES[k]["b"]]]
                    for k in CLS_KEYS]}


def live():
    with LOCK:
        humans = [t for t in ARENA.tanks if not t.bot]
        return {"playing": sum(1 for t in humans if t.alive), "online": len(CLIENTS)}


def best():
    with LOCK:
        top = sorted(BEST.items(), key=lambda kv: -kv[1]["score"])[:10]
        return {"best": [[n, v["score"], v["level"], v["cls"]] for n, v in top]}


# ---------- WebSocket endpoint (called from the HTTP handler for /ws-tank) ----------
def serve(h):
    key = h.headers.get("Sec-WebSocket-Key")
    if not key:
        return h.send_error(400)
    accept = base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()
    h.wfile.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n"
                   "Connection: Upgrade\r\nSec-WebSocket-Accept: %s\r\n\r\n" % accept).encode())
    h.wfile.flush()
    c = Client(h)
    c.p, c.asp, c.last_emo = None, 1.6, 0.0
    sock = h.connection
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        if sys.platform.startswith("linux"):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDTIMEO, struct.pack("ll", 2, 0))
    except OSError:
        pass
    c.send(config())
    with LOCK:
        CLIENTS.add(c)
        ARENA.balance_bots()
    try:
        while True:
            m = _frame(c)
            if m is None:
                break
            try:
                handle(c, m)
            except (KeyError, TypeError, ValueError, AttributeError, IndexError):
                pass
    except (OSError, EOFError, ValueError):
        pass
    finally:
        with LOCK:
            CLIENTS.discard(c)
            drop(c)


def _loop():
    nxt, tick = time.time(), 0
    while True:
        nxt += TICK
        with LOCK:
            try:
                if CLIENTS:                      # the arena sleeps while nobody has the page open
                    ARENA.step(TICK)
                    tick += 1
                    ev, ann = EVENTS[:], ANN[:]
                    EVENTS.clear()
                    ANN.clear()
                    for c in list(CLIENTS):
                        msg = ARENA.view(c, tick)
                        if ev:
                            msg["ev"] = ev
                        if ann:
                            msg["ann"] = ann
                        c.send(msg)
            except Exception:
                traceback.print_exc()
        d = nxt - time.time()
        if d > 0:
            time.sleep(d)
        else:
            nxt = time.time()


threading.Thread(target=_loop, daemon=True).start()
