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
import queue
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
TIER_LEVELS = (10, 25)
POWER_CAP = 10               # stat points stop here; later levels add only VET_BONUS and a rank
POINTS_PER_LEVEL = 2         # stat points per level up to the cap: 18 in total
VET_BONUS = .002             # after the cap: +0.2% health and bullet damage per level (level 40 = +6%)
RANKS = [(40, "Diamond"), (30, "Gold"), (20, "Silver"), (10, "Bronze")]
STAT_MAX = 7
BOT_TARGET = 8               # bots fill the arena up to this many tanks
BASE_RELOAD = .4             # seconds between shots before any Reload upgrades
BOT_RELOAD, BOT_DAMAGE, BOT_XP = 1.5, .75, .6   # bots shoot slower, hit softer and level up slower
BOT_TURN = 3.5  # how fast a bot can swing its aim (radians per second)
POWERUPS = ["heal", "shield", "speed", "damage", "rapid", "overdrive"]
PU_TIME = {"shield": 6, "speed": 8, "damage": 8, "rapid": 8, "overdrive": 12}  # seconds each effect lasts
PU_MAX, PU_EVERY = 12, 3.5  # power-ups on the map at once, seconds between new ones
RARE = {
    "flame": 7,
    "chain": 7,
    "magnet": 5,
    "ghost": 6,
    "missile": 6,
    "gravity": 5,
    "repair": 9,
    "mirror": 7,
    "devastator": 2,
    "cryo": 8,
}
POWERUPS.extend(RARE)
PU_TIME.update(RARE)
SOLID = {"brick", "metal", "barrel", "mirror"}
TERRAIN = {
    "brick": (39, 90, 18),
    "metal": (46, -1, 12),
    "barrel": (22, 18, 22),
    "mirror": (46, -1, 9),
    "bush": (85, -1, 16),
    "mud": (100, -1, 9),
    "repair": (55, -1, 6),
}
BOSS_FIRST, BOSS_EVERY, BOSS_STAY = 120, 180, 150  # first boss, gap between bosses, time before it leaves
BOSSES = ("Titan", "Sand Scorpion", "Spider Queen", "Mothership", "Reaper")
BOSS_XP = 5000  # shared by everyone who damaged the boss, by how much they dealt
QUICK = ("GG", "Help", "Attack", "Retreat", "Nice shot", "Thanks")
EMOTES = 6
MODES = (
    "Meteor Shower",
    "Blackout",
    "Supply Drop",
    "Overdrive",
    "Gold Rush",
    "Crown Hunt",
    "Portal Storm",
    "Alien Invasion",
    "Sandstorm",
    "Ice Age",
)
EVENT_GAP = (120,240)
EVENT_DURATION, WARNING, HUNT = 42, 10, "Juggernaut Hunt"
STREAK_WORDS = {2:"Double Trouble",3:"Killing Spree",5:"Dominating",7:"Unstoppable",
                10:"Godlike",15:"Absolute Menace",20:"Server Boss"}
ASSIST_WINDOW, FARM_WINDOW = 9, 60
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
    dict(name="square", sides=4, r=18, hp=10, xp=10, body=12, tough=6, mass=0.3),
    dict(name="triangle", sides=3, r=18, hp=30, xp=25, body=20, tough=10, mass=0.5),
    dict(name="pentagon", sides=5, r=32, hp=100, xp=130, body=30, tough=25, mass=1.5),
    dict(name="alpha pentagon", sides=5, r=95, hp=3000, xp=3000, body=60, tough=80, mass=30),
]


def B(a=0, ln=1.9, w=0.84, y=0, rl=1, dm=1, sp=1, pn=1, rc=1, spread=0, delay=0, life=1, tz=0):
    """One barrel. Lengths/widths/offsets are in tank radii; rl/dm/sp/pn are multipliers."""
    return dict(
        a=math.radians(a),
        ln=ln,
        w=w,
        y=y,
        rl=rl,
        dm=dm,
        sp=sp,
        pn=pn,
        rc=rc,
        spread=math.radians(spread),
        delay=delay,
        life=life,
        tz=tz,
    )


def chassis(name, hp, speed, skill, description, barrels, up=(), fov=1, cooldown=14):
    return dict(
        name=name,
        hp=hp,
        speed=speed,
        skill=skill,
        desc=description,
        b=barrels,
        up=up,
        tier=2 if up else 3,
        fov=fov,
        cooldown=cooldown,
    )


CLASSES = {
    "basic": chassis(
        "Basic", 1, 1, "Pulse", "Push nearby enemies away", [B()], ("heavy", "assault", "scout", "sniper")
    ),
    "heavy": chassis(
        "Heavy Tank",
        1.2,
        0.84,
        "Brace",
        "Halve damage for 3s",
        [B(w=1.08, dm=1.35, rl=1.35)],
        ("juggernaut", "fortress"),
    ),
    "assault": chassis(
        "Assault Tank",
        1,
        0.98,
        "Salvo",
        "Fire three spread rounds",
        [B(y=y, w=0.66, dm=0.58, delay=i * 0.5) for i, y in enumerate((-0.43, 0.43))],
        ("destroyer", "gunner"),
    ),
    "scout": chassis(
        "Scout Tank",
        0.86,
        1.17,
        "Sprint",
        "Accelerate for 3s",
        [B(ln=1.6, w=0.6, rl=0.8, dm=0.74)],
        ("phantom", "interceptor"),
    ),
    "sniper": chassis(
        "Sniper Tank",
        0.9,
        0.96,
        "Focus",
        "Fast precision fire for 4s",
        [B(ln=2.35, w=0.58, sp=1.5, rl=1.5, dm=1.55, life=1.25)],
        ("rail", "artillery"),
        1.16,
    ),
    "juggernaut": chassis(
        "Juggernaut", 1.28, 0.78, "Ironclad", "Ram harder, resist 60% for 4s", [B(ln=1.65, w=1.23, dm=1.6, rl=1.7)]
    ),
    "fortress": chassis(
        "Fortress",
        1.2,
        0.83,
        "Bastion",
        "Deploy a bullet barrier for 5s",
        [B(ln=1.6, w=0.72, y=y, dm=0.65, rl=1.3) for y in (-0.52, 0.52)],
    ),
    "destroyer": chassis(
        "Destroyer",
        1.03,
        0.91,
        "Demolition",
        "Mark a blast at the cursor",
        [B(ln=2.12, w=1.2, tz=1.2, rl=2.1, dm=1.8, pn=1.6, rc=3)],
    ),
    "gunner": chassis(
        "Machine Gunner",
        0.96,
        1,
        "Vent",
        "Cool barrels and suppress heat for 3s",
        [
            B(ln=2 - abs(y), w=0.39, y=y, dm=0.37, rl=0.8, spread=6, delay=i / 3)
            for i, y in enumerate((-0.5, 0, 0.5))
        ],
        cooldown=10,
    ),
    "phantom": chassis(
        "Phantom",
        0.84,
        1.14,
        "Vanish",
        "Hide for 5s or until firing",
        [B(ln=2.07, w=0.59, tz=0.55, dm=1.05, rl=1.1)],
    ),
    "interceptor": chassis(
        "Interceptor",
        0.88,
        1.19,
        "Dash",
        "Dash in movement direction",
        [B(a=a, ln=1.65, w=0.49, dm=0.5) for a in (-12, 12)],
        cooldown=8,
    ),
    "rail": chassis(
        "Railgun",
        0.86,
        0.94,
        "Pierce",
        "Charge a piercing rail shot",
        [B(ln=2.72, w=0.48, dm=1.65, rl=1.75, sp=1.7, pn=1.8)],
        fov=1.22,
    ),
    "artillery": chassis(
        "Artillery",
        0.95,
        0.86,
        "Barrage",
        "Mark three delayed impacts",
        [B(ln=2.25, w=0.96, tz=0.7, dm=1.8, rl=1.85, sp=1.35)],
        fov=1.2,
    ),
    "boss": chassis(
        "Boss",
        1,
        1,
        "Slam",
        "Slam and missile volley",
        [B(a=45 * i, ln=1.28, w=0.32, rl=2.6, dm=0.55, rc=0) for i in range(8)]
        + [B(ln=1.65, w=0.61, rl=2, dm=1.75, pn=2, rc=0)],
        cooldown=10,
    ),
}
CLASSES["basic"]["tier"] = 1
CLASSES["boss"]["tier"] = 9
CLASSES["giant"] = chassis(
    "Juggernaut Prime",
    1,
    1,
    "Slam + missiles",
    "Heavy cannon",
    [B(ln=1.6, w=0.64, dm=1, rl=1.2)],
    fov=1.24,
    cooldown=9,
)
CLASSES["giant"]["tier"] = 9
CLS_KEYS = list(CLASSES)
CLS_INDEX = {k: i for i, k in enumerate(CLS_KEYS)}

NCOL, NDEC = 14, 6  # player colours and body decals to choose from (bots use colour -1)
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
    __slots__ = ("id", "owner", "x", "y", "vx", "vy", "r", "dmg", "hp", "life", "hit", "col", "kind", "trail")

    def __init__(self, owner, x, y, vx, vy, r, dmg, hp, life, col):
        self.id, self.owner = nid(), owner
        self.x, self.y, self.vx, self.vy = x, y, vx, vy
        self.r, self.dmg, self.hp, self.life = r, dmg, hp, life
        self.hit = []
        self.col = col
        self.kind = "round"
        self.trail=0


class Tank:
    def __init__(self, name, client=None):
        self.id = nid()
        self.name, self.c, self.bot = name, client, client is None
        self.alive = False
        self.xp, self.level, self.points = 0, 1, 0
        self.stats = [0] * 8
        self.cls = "basic"
        self.giant=False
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
        self.shot = self.confirm = 0
        self.incoming = 0
        self.cool = self.heat = self.jam = 0
        self.range = 400
        self.deaths = self.assists = self.total = self.peak = self.revenge = 0
        self.last_killer = self.repeat = self.chain = self.barrels = self.bosses = 0
        self.last_kill = -100
        self.attackers, self.farm, self.rivals = {}, {}, {}
        self.awards, self.notices = set(), []
        self.contrib = self.credit = 0
        self.critical = False
        self.combat = 0
        self.look = [0] * 5
        self.last_combat = -99
        self.say, self.say_t, self.emo, self.emo_t = "", 0.0, -1, 0.0

    def unlock(self, name):
        if not self.bot and name not in self.awards:
            self.awards.add(name)
            self.notices.append(name)

    def has(self, k):
        return self.fx.get(k, 0) > CLOCK[0]

    def ecls(self):
        """The class the tank fights as right now (its Overdrive form while that lasts)."""
        if self.giant:
            return "giant"
        return self.od if self.od and self.has("overdrive") else self.cls

    # derived stats
    def max_hp(self):
        if self.boss or self.giant:
            return self.boss_hp
        return (
            (50 + 2 * (power_level(self.level) - 1) + 20 * self.stats[1])
            * vet_mult(self.level)
            * CLASSES[self.cls]["hp"]
        )

    def body(self):
        if self.giant:
            return 65
        if self.boss:
            return 90
        return (30 + 12 * self.stats[2]) * (1.65 if self.has("iron") else 1.25 if self.cls == "juggernaut" else 1)

    def bspeed(self):
        if self.boss:
            return 430
        return 520 * (1 + 0.07 * self.stats[3]) * (1.35 if self.has("focus") else 1)

    def bpen(self):
        if self.boss:
            return 30
        return 10 + 6 * self.stats[4]

    def bdmg(self):
        if self.giant:
            return 21
        if self.boss:
            return 9
        return (
            7
            * (1 + 0.25 * self.stats[5])
            * (BOT_DAMAGE if self.weak else 1)
            * (2 if self.has("damage") else 1)
            * vet_mult(self.level)
        )

    def reload_time(self):
        if self.giant:
            return 0.55
        if self.boss:
            return 0.5
        return (
            BASE_RELOAD
            * 0.88 ** self.stats[6]
            * (BOT_RELOAD if self.weak else 1)
            * (0.5 if self.has("rapid") else 1)
        )

    def speed(self):
        if self.giant:
            return 148
        if self.boss:
            return 115
        bonus = CLASSES[self.ecls()]["speed"] * (1.45 if self.has("speed") or self.has("sprint") else 1)
        return 285 * (1 + 0.07 * self.stats[7]) * (1 - 0.006 * (power_level(self.level) - 1)) * bonus

    def fov(self):
        return CLASSES[self.ecls()]["fov"] * (1 + 0.006 * (power_level(self.level) - 1))

    def choices(self):
        if self.giant:
            return []
        c = CLASSES[self.cls]
        if c["up"] and self.level >= TIER_LEVELS[c["tier"] - 1]:
            return c["up"]
        return []

    def set_level(self):
        old = self.mhp
        self.level = level_for(self.xp)
        self.mhp = self.max_hp()
        self.hp = min(self.mhp, self.hp + max(0, self.mhp - old))
        self.r = 68 if self.giant else radius_for(self.level)


class Arena:
    def __init__(self):
        self.tanks = []
        self.shapes = []
        self.bullets = []
        self.alpha_at = 0.0
        self.now = 0.0
        self.pups, self.pu_at = [], 0.0
        self.zones = []
        self.terrain,self.grid=[],{}
        self.build_cover()
        self.first = True
        self.mode = self.previous = ""
        self.starts = self.ends = self.pulse_at = 0
        self.event_at = random.randint(*EVENT_GAP)
        self.hazards,self.volunteers,self.recent = [],set(),[]
        self.carrier = self.giant = None
        self.last_boss=""
        self.boss, self.boss_at, self.lead_id = None, BOSS_FIRST, 0
        self.sgrid, self.bgrid = {}, {}
        self.packed = {}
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
            if in_rock(x, y, SHAPES[k]["r"] + 15) or self.blocked(x,y,SHAPES[k]["r"]):
                continue
            if all((t.x - x) ** 2 + (t.y - y) ** 2 > 350 ** 2 for t in self.tanks if t.alive):
                self.shapes.append(Shape(k, x, y))
                return                                   # no good spot: try again next tick

    def safe_spot(self, pad=60):
        best, bd = (WORLD / 2, WORLD / 2), -1
        for _ in range(25):
            x, y = random.uniform(250, WORLD - 250), random.uniform(250, WORLD - 250)
            if in_rock(x, y, pad) or self.blocked(x,y,pad):
                continue
            d = min([(t.x - x) ** 2 + (t.y - y) ** 2 for t in self.tanks if t.alive] or [1e12])
            if d > bd:
                best, bd = (x, y), d
            if d > 900 ** 2:
                break
        return best

    def spawn_tank(self, t, keep=0):
        keep += t.credit
        t.credit = t.chain = t.combat = 0
        t.attackers.clear()
        t.critical = False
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
        t.cool = t.heat = t.jam = 0
        t.mx = t.my = 0
        t.fx, t.notes, t.streak, t.say, t.emo, t.od = {}, [], 0, "", -1, ""
        if t.bot:
            t.prio = random.choice([[5, 4, 6, 3, 7, 1, 0, 2], [6, 5, 4, 3, 1, 7, 0, 2], [2, 1, 7, 0, 5, 4, 6, 3],
                                    [5, 6, 4, 7, 3, 1, 0, 2]])
        if t not in self.tanks:
            self.tanks.append(t)

    def spawn_pup(self):
        for _ in range(20):
            x, y = random.uniform(150, WORLD - 150), random.uniform(150, WORLD - 150)
            if not in_rock(x, y, 40) and not self.blocked(x, y, 40):
                k = random.randrange(6) if random.random() < 0.69 else random.randrange(6, len(POWERUPS))
                self.pups.append(PowerUp(k, x, y))
                return

    def pickup(self, t, p):
        name = POWERUPS[p.k]
        if name in RARE:
            for key in RARE:
                t.fx.pop(key, None)
            x, y = t.x + math.cos(t.a) * t.range, t.y + math.sin(t.a) * t.range
            if name == "gravity":
                self.zone("gravity", x, y, 250, 5, t)
            if name == "devastator":
                self.zone("devastator", x, y, 235, 2, t)
            if name == "mirror":
                for d in (-1, 1):
                    self.zone("decoy", t.x, t.y, 28, 7, t, t.a + d * 0.7)
            if name == "missile":
                for d in (-0.45, 0, 0.45):
                    self.round(t, t.a + d, "missile", 11, 375)
            if name in ("missile", "gravity", "devastator"):
                t.inv = 0
        if name in ("damage", "rapid", "overdrive"):
            for key in ("damage", "rapid", "overdrive"):
                t.fx.pop(key, None)
        if name == "heal":
            t.hp = t.mhp
        else:
            t.fx[name] = self.now + PU_TIME[name]
        if name == "overdrive":  # evolve to a tier-3 form of your tank for a while
            ups = CLASSES[t.cls]["up"]
            if CLASSES[t.cls]["tier"] == 2:
                t.od = random.choice(ups)
            else:
                t.od = random.choice([k for k in CLASSES if CLASSES[k]["tier"] == 3])
        t.notes.append(p.k)
        p.k = -1

    def spawn_boss(self, name=None):
        if self.mode or self.boss:
            return
        humans = sum(1 for t in self.tanks if not t.bot and t.alive)
        self.last_boss = name or random.choice([n for n in BOSSES if n != self.last_boss])
        b = Tank(self.last_boss)
        b.special = self.now + 3
        b.phase = 1
        b.boss, b.weak, b.col, b.cls, b.level = True, False, -2, "boss", 45
        b.boss_hp = 1300 + 600 * humans
        b.mhp = b.hp = b.boss_hp
        b.r = 78
        b.x, b.y = self.safe_spot(110)
        b.reload = [0.0] * len(CLASSES["boss"]["b"])
        b.alive, b.inv, b.born, b.leave_at = True, 0, self.now, self.now + BOSS_STAY
        self.tanks.append(b)
        self.boss = b
        self.zone("impact", b.x, b.y, 260, 0.28)
        announce(b.name + " has arrived! Team up", "boss")

    def remove_boss(self):
        self.hazards.clear()
        self.zones = [z for z in self.zones if z[5] is not self.boss]
        self.bullets = [b for b in self.bullets if b.owner != self.boss.id]
        if self.boss in self.tanks:
            self.tanks.remove(self.boss)
        self.boss, self.boss_at = None, self.now + BOSS_EVERY

    def boss_down(self, b):
        byid = {t.id: t for t in self.tanks}
        total = sum(d for tid, d in b.dmg_by.items() if tid in byid and not byid[tid].bot) or 1
        best, best_d = None, 0
        for tid, d in b.dmg_by.items():
            o = byid.get(tid)
            if o is None or o.bot or d < 1:
                continue
            amount = max(100, int(BOSS_XP * d / total))
            if o.alive:
                self.give_xp(o, amount)
            else:
                o.credit += amount
            o.bosses += 1
            if o.bosses >= 5:
                o.unlock("Boss Hunter")
            if d > best_d:
                best, best_d = o, d
        announce("BOSS defeated!" + (" Top damage: " + best.name if best else ""), "boss")
        EVENTS.append([best.name if best else "Everyone", b.name, "boss", b.id])
        self.zone("impact", b.x, b.y, 310, 0.28)
        self.remove_boss()

    def bounty(self, t):
        """Extra XP for whoever destroys this tank: for long kill streaks and for the leader."""
        if t.boss:
            return 0
        b = min(2500, 100 * t.streak + 15 * t.streak**2) if t.streak >= 3 else 0
        if t.id == self.lead_id and t.xp >= 1000 and sum(1 for o in self.tanks if o.alive and not o.boss) > 2:
            b += int(t.xp * 0.2)
        return min(b, 10000)

    # ---------- progression ----------
    def give_xp(self, t, n):
        if not t.alive or t.boss:
            return
        old = t.level
        t.xp = min(t.xp + int(n * (BOT_XP if t.weak else 1)), 10**7)
        t.set_level()
        t.points += points_for(t.level) - points_for(old)
        if not t.bot and rank_of(t.level) != rank_of(old) and t.level >= 20:
            announce("%s reached %s rank!" % (t.name, rank_of(t.level)), "streak")

    def upgrade_stat(self, t, i):
        if not t.giant and t.alive and 0 <= i < 8 and t.points > 0 and t.stats[i] < STAT_MAX:
            t.stats[i] += 1
            t.points -= 1
            if i == 1:
                t.mhp = t.max_hp()
                t.hp = min(t.mhp, t.hp + 20 * CLASSES[t.cls]["hp"])

    def upgrade_class(self, t, key):
        if t.alive and key in t.choices():
            ratio = t.hp / t.mhp
            t.cls = key
            t.mhp = t.max_hp()
            t.hp = ratio * t.mhp
            t.reload = [0.0] * len(CLASSES[key]["b"])

    def hidden(self, t, x, y):
        return (t.has("hide") or t.has("ghost") or t.has("bush")) and math.hypot(t.x - x, t.y - y) > 110

    def zone(self, k, x, y, r, delay, owner=None, a=0):
        self.zones.append((k, x, y, r, self.now + delay, owner, a))

    def blast(self, x, y, r, damage, owner, skip=None):
        self.zone("impact", x, y, r, 0.28)
        for t in self.tanks[:]:
            if t.alive and t not in (owner, skip) and math.hypot(t.x - x, t.y - y) < r + t.r:
                self.hurt(t, damage, owner or "Meteor")

    def splash(self, b, owner, skip=None):
        if b.kind == "destroyer":
            self.blast(b.x, b.y, 118, b.dmg * 0.6, owner, skip)
            b.hp = 0

    def round(self, t, a, kind, damage, speed=620):
        u, v = math.cos(a), math.sin(a)
        b = Bullet(
            t.id,
            t.x + u * t.r,
            t.y + v * t.r,
            u * speed,
            v * speed,
            9,
            damage,
            180 if kind == "pierce" else 18,
            1.7,
            t.col,
        )
        b.kind = kind
        b.trail = t.look[1]
        self.bullets.append(b)
        t.shot += 1

    def ability(self, t):
        if not t.alive or t.cool > self.now or t.boss:
            return
        key = t.ecls()
        t.cool = self.now + CLASSES[key]["cooldown"]
        t.inv = 0
        a = t.a
        u, v = math.cos(a), math.sin(a)
        x, y = t.x + u * t.range, t.y + v * t.range
        buffs = {
            "heavy": ("brace", 3),
            "juggernaut": ("iron", 4),
            "scout": ("sprint", 3),
            "gunner": ("vent", 3),
            "sniper": ("focus", 4),
            "phantom": ("hide", 5),
        }
        if t.giant:
            self.zone("slam", t.x, t.y, 285, 1, t)
            for i in range(-2, 3):
                self.round(t, a + i * 0.4, "missile", 9, 375)
        elif key in buffs:
            k, d = buffs[key]
            t.fx[k] = self.now + d
            if key == "gunner":
                t.jam = t.heat = 0
            if key == "phantom":
                t.auto = t.fire = False
        elif key == "basic":
            self.zone("impact", t.x, t.y, 210, 0.28)
            for o in self.tanks:
                if (
                    o is not t
                    and o.alive
                    and not self.allies(o, t)
                    and not o.boss
                    and not o.inv
                    and math.hypot(o.x - t.x, o.y - t.y) < 210
                ):
                    o.vx += (o.x - t.x) * 5
                    o.vy += (o.y - t.y) * 5
        elif key == "assault":
            for d in (-0.2, 0, 0.2):
                self.round(t, a + d, "salvo", min(13, t.bdmg()))
        elif key == "fortress":
            self.zone("wall", t.x + u * 130, t.y + v * 130, 92, 5, t)
        elif key == "interceptor":
            if t.mx or t.my:
                u, v = t.mx, t.my
            for _ in range(19):
                nx, ny = t.x + u * 10, t.y + v * 10
                if min(nx, ny, WORLD - nx, WORLD - ny) < t.r or in_rock(nx, ny, t.r) or self.blocked(nx, ny, t.r):
                    break
                t.x, t.y = nx, ny
        elif key == "rail":
            t.fx["charge"] = self.now + 0.85
            t.fx["anchor"] = self.now + 0.85
            self.zone("rail", t.x, t.y, 1250, 0.85, t, a)
        elif key in ("artillery", "destroyer"):
            for i in range(3 if key == "artillery" else 1):
                off = (0, -175, 175)[i]
                self.zone("shell", x - v * off, y + u * off, 125, 1.1 + i * 0.26, t)

    def resolve_zones(self):
        pending, self.zones = self.zones, []
        for z in pending:
            k, x, y, r, end, owner, a = z
            if owner and owner.boss and owner is not self.boss:
                continue
            if end > self.now:
                if k == "slow":
                    for o in self.tanks:
                        if o != owner and not o.inv and math.hypot(o.x - x, o.y - y) < r:
                            o.fx["cold"] = self.now + 0.2
                if k == "gravity":
                    for o in self.tanks:
                        if (
                            o.alive
                            and o != owner
                            and not self.allies(o, owner)
                            and not o.inv
                            and not o.boss
                            and math.hypot(o.x - x, o.y - y) < r
                        ):
                            o.vx += (x - o.x) * 0.32
                            o.vy += (y - o.y) * 0.32
                if k == "decoy":
                    x += math.cos(a) * TICK * 125
                    y += math.sin(a) * TICK * 125
                    if self.blocked(x, y, 25) or in_rock(x, y, 25):
                        a += math.pi
                    z = (k, x, y, r, end, owner, a)
                self.zones.append(z)
            elif k == "rail" and owner.alive:
                self.round(owner, a, "pierce", 32, 1090)
            elif k in ("slam", "tail", "emerge", "web", "warp"):
                if k in ("emerge", "warp"):
                    owner.x, owner.y = x, y
                    push_out(owner, owner.r)
                    owner.fx.pop("burrow", None)
                self.blast(x, y, r, 14 if k == "web" else 23, owner)
                if k == "web":
                    self.zone("slow", x, y, r, 5, owner)
                if k == "slam" and owner.name == "Titan":
                    owner.fx["exposed"] = self.now + 3
            elif k == "beam":
                for o in self.tanks[:]:
                    dx, dy = o.x - x, o.y - y
                    if (
                        o != owner
                        and 0 < dx * math.cos(a) + dy * math.sin(a) < r
                        and abs(dx * math.sin(a) - dy * math.cos(a)) < o.r + 15
                    ):
                        self.hurt(o, 27, owner)
                self.zone("arc", x, y, r, 0.28, None, a)
            elif k == "shell":
                self.blast(x, y, r, 26, owner)
            elif k == "meteor":
                self.blast(x, y, r, 23, None)
            elif k == "crate":
                self.pups.append(PowerUp(random.randrange(6, len(POWERUPS)), x, y))
            elif k == "devastator":
                self.blast(x, y, r, 40, owner)

    def elimination(self, by, t):
        now = self.now
        for o in self.tanks:
            if o is not by and o.alive and not o.boss and now - t.attackers.get(o.id, -100) < ASSIST_WINDOW:
                o.assists += 1
                self.give_xp(o, 55)
        t.repeat = t.repeat + 1 if t.last_killer == by.id else 1
        t.last_killer = by.id
        t.rivals[by.name] = t.rivals.get(by.name, 0) + 1
        if t.repeat == 3:
            announce(f"{by.name} is {t.name}'s Nemesis", "bounty")
        by.kills += 1
        by.total += 1
        recent = [s for s in by.farm.get(t.id, []) if now - s < FARM_WINDOW]
        by.farm[t.id] = (recent + [now])[-3:]
        if len(recent) >= 2:
            return
        bonus = self.bounty(t)
        tags = []
        if self.first and not by.bot:
            tags.append("First Blood")
            self.first = False
        if by.last_killer == t.id:
            if by.repeat >= 3:
                by.unlock("Revenge Arc")
            by.revenge += 1
            by.last_killer = by.repeat = 0
            bonus += 150
            tags.append("Revenge")
        if t.streak >= 3:
            tags.append("Shutdown")
        if by.hp <= by.mhp * 0.12:
            tags.append("Close Call")
        if by.critical:
            by.unlock("Comeback King")
        by.chain = by.chain + 1 if now - by.last_kill <= 5 else 1
        by.last_kill = now
        if by.chain >= 2:
            tags.append({2: "Double Kill", 3: "Triple Kill"}.get(by.chain, "Multi Kill"))
        if by.chain >= 3:
            by.unlock("Main Character")
        by.streak += 1
        by.peak = max(by.peak, by.streak)
        if by.streak == 10:
            by.unlock("Certified Menace")
        if by.streak == 20:
            by.unlock("Final Boss")
        if by.streak in STREAK_WORDS:
            tags.append(STREAK_WORDS[by.streak])
        self.give_xp(by, min(30 + t.xp // 4, 5000) + bonus)
        if tags and (not by.bot or by.streak >= 5 or t.streak >= 3):
            announce(by.name + " / " + " + ".join(tags) + (" +" + str(bonus) if bonus else ""), "streak")

    def build_cover(self):
        rng = random.Random(172)
        for k, (r, hp, count) in TERRAIN.items():
            for i in range(count):
                for _ in range(80):
                    x, y = rng.randrange(160, WORLD - 160), rng.randrange(160, WORLD - 160)
                    if in_rock(x, y, r + 45) or math.hypot(x - WORLD / 2, y - WORLD / 2) < 340:
                        continue
                    row = [(x + j * 2 * r, y) for j in range(3 if k in ("brick", "metal") else 1)]
                    if any(
                        u > WORLD - 100
                        or in_rock(u, v, r + 30)
                        or any(math.hypot(u - a, v - b) < r + rr + 65 for _, a, b, rr, _, _ in self.terrain)
                        for u, v in row
                    ):
                        continue
                    for u, v in row:
                        obj = [k, u, v, r, hp, 0]
                        self.terrain.append(obj)
                        for dx in (-1, 0, 1):
                            for dy in (-1, 0, 1):
                                self.grid.setdefault((u // CELL + dx, v // CELL + dy), []).append(obj)
                    break

    def nearby(self, x, y):
        return self.grid.get((int(x // CELL), int(y // CELL)), ())

    def blocked(self, x, y, pad):
        return any(
            hp and k in SOLID and (a - x) ** 2 + (b - y) ** 2 < (r + pad) ** 2
            for k, a, b, r, hp, _ in self.nearby(x, y)
        )

    def contact(self, t):
        for obj in self.nearby(t.x, t.y):
            k, x, y, r, hp, end = obj
            dx, dy = t.x - x, t.y - y
            if not hp or dx * dx + dy * dy >= (r + t.r) ** 2:
                continue
            if k in SOLID:
                d = math.hypot(dx, dy) or 1
                t.x = x + (dx or (1 if not dy else 0)) / d * (r + t.r)
                t.y = y + dy / d * (r + t.r)
            elif k == "repair" and end <= self.now and t.hp < t.mhp and not (t.boss or t.giant):
                t.hp = min(t.mhp, t.hp + 32)
                obj[5] = self.now + 25
            elif k == "mud" or (k == "bush" and not t.has("revealed") and not t.boss):
                t.fx[k] = self.now + 0.12

    def regenerate(self):
        for obj in self.terrain:
            k, x, y, r, hp, end = obj
            if (
                not hp
                and self.now >= end
                and all(not o.alive or math.hypot(o.x - x, o.y - y) > r + o.r + 10 for o in self.tanks)
            ):
                obj[4], obj[5] = TERRAIN[k][1], 0

    def cover_hit(self, b, owner):
        for obj in self.nearby(b.x, b.y):
            k, x, y, r, hp, end = obj
            dx, dy = b.x - x, b.y - y
            if k not in SOLID or not hp or dx * dx + dy * dy > (b.r + r) ** 2:
                continue
            if k == "mirror":
                d = math.hypot(dx, dy) or 1
                u, v = dx / d, dy / d
                dot = b.vx * u + b.vy * v
                b.x, b.y = x + u * (b.r + r + 1), y + v * (b.r + r + 1)
                if dot < 0:
                    b.vx, b.vy = b.vx - 2 * dot * u, b.vy - 2 * dot * v
                return False
            if hp > 0:
                obj[4] = max(0, hp - b.dmg)
                if not obj[4]:
                    obj[5] = self.now + 48
                    self.zone("impact", x, y, 65, 0.28)
                    if k == "barrel":
                        barrels = [obj] + [
                            a
                            for a in self.terrain
                            if a[0] == "barrel" and a[4] and math.hypot(a[1] - x, a[2] - y) < 200
                        ][:2]
                        for a in barrels:
                            a[4], a[5] = 0, self.now + 48
                            self.blast(a[1], a[2], 150, 21, owner)
                            if owner:
                                owner.barrels += 1
                                if owner.barrels >= 50:
                                    owner.unlock("Demolition Expert")
            self.splash(b, owner)
            return True

    def active(self, name):
        return self.mode == name and self.now >= self.starts

    def plan(self, name):
        self.mode = self.previous = name
        self.starts = self.now + WARNING
        self.pulse_at = self.starts
        self.ends = self.starts + (90 if name == HUNT else EVENT_DURATION)
        announce(name + " in " + str(WARNING) + "s", "boss")

    def finish_event(self):
        self.mode = ""
        self.event_at = self.now + random.randint(*EVENT_GAP)
        self.hazards.clear()
        self.volunteers.clear()
        self.carrier = None
        self.zones = [z for z in self.zones if z[0] not in ("meteor", "crate")]
        for t in self.tanks:
            t.fx.pop("portal", None)

    def drop_crown(self, t):
        if t is self.carrier:
            self.carrier = None
            self.hazards.append(["crown", t.x, t.y, self.ends])

    def events(self):
        now = self.now
        players = [t for t in self.tanks if t.alive and not t.bot]
        if not self.mode:
            if self.boss and players:
                self.move_hazards(players)
            if not self.boss and now >= self.event_at and len(players) >= 2:
                names = [n for n in MODES if n != self.previous]
                self.plan(
                    HUNT
                    if len(players) >= 5 and self.previous != HUNT and random.random() < 0.24
                    else random.choice(names)
                )
            return
        if self.giant and now >= self.ends:
            self.end_hunt("survived")
            return
        if now >= self.ends or not players:
            self.finish_event()
            return
        if now < self.starts:
            return
        if self.mode == HUNT:
            if not self.giant:
                self.begin_hunt(players)
            return
        if now >= self.pulse_at:
            first = self.pulse_at == self.starts
            self.pulse_at = now + 3
            if first:
                announce(self.mode + " live!", "streak")
            if self.mode == "Meteor Shower":
                for p in random.sample(players, min(5, len(players))):
                    self.zone("meteor", p.x + random.uniform(-100, 100), p.y + random.uniform(-100, 100), 130, 1.5)
            if self.mode == "Supply Drop" and first:
                for i in range(7):
                    self.zone("crate", *self.safe_spot(), 48, 2 + i * 4)
            if self.mode == "Gold Rush" and len(self.hazards) < 5:
                for _ in range(3):
                    self.hazards.append(["gold", *self.safe_spot(), self.ends])
            if self.mode == "Crown Hunt":
                if first:
                    self.hazards.append(["crown", *self.safe_spot(), self.ends])
                if self.carrier:
                    self.give_xp(self.carrier, 120)
            if self.mode == "Portal Storm" and first:
                for _ in range(4):
                    self.hazards.append(["portal", *self.safe_spot(), self.ends])
            if self.mode == "Alien Invasion" and len(self.hazards) < 8:
                self.hazards.append(["drone", *self.safe_spot(), now + 23])
        self.move_hazards(players)

    def move_hazards(self, players):
        for i, h in enumerate(self.hazards[:]):
            k, x, y, end = h
            if self.now >= end:
                self.hazards.remove(h)
                continue
            p = min(players, key=lambda t: (x - t.x) ** 2 + (y - t.y) ** 2)
            d = math.hypot(p.x - x, p.y - y) or 0.01
            if k in ("drone", "spider"):
                h[1] += (p.x - x) / d * 175 * TICK
                h[2] += (p.y - y) / d * 175 * TICK
                if d < 42:
                    self.hazards.remove(h)
                    self.hurt(p, 13, "Drone")
                    if k == "spider":
                        p.fx["cold"] = self.now + 2
            elif d < 62:
                if k == "portal" and not p.has("portal"):
                    p.x, p.y = self.hazards[i ^ 1][1:3]
                    p.fx["portal"] = self.now + 2
                elif k in ("gold", "crown"):
                    if k == "gold":
                        self.give_xp(p, 220)
                    else:
                        self.carrier = p
                    self.hazards.remove(h)

    def allies(self, a, b):
        return self.giant is not None and a is not self.giant and b is not self.giant

    def begin_hunt(self, players):
        willing = [p for p in players if p in self.volunteers]
        if len(players) < 5 or not willing:
            announce("Hunt cancelled / insufficient volunteers or players", "boss")
            self.finish_event()
            return
        b = self.giant = random.choice([p for p in willing if p.id not in self.recent] or willing)
        self.recent = (self.recent + [b.id])[-3:]
        self.restore = (b.hp / b.mhp, b.cool)
        b.giant = True
        b.boss_hp = b.hp = b.mhp = 400 + 200 * len(players)
        b.r = 68
        b.fx.clear()
        b.dmg_by = {}
        b.cool = self.now + 2
        b.reload = [0]
        b.inv = 0
        b.x, b.y = self.safe_spot(110)
        self.bullets.clear()
        self.zones.clear()
        announce(b.name + " is the Juggernaut!", "boss")

    def end_hunt(self, result):
        b = self.giant
        if result == "survived":
            b.unlock("Juggernaut")
            self.give_xp(b, 1600)
        elif result == "defeated":
            total = sum(b.dmg_by.values()) or 1
            for o in self.tanks:
                if o.id in b.dmg_by and not o.bot:
                    xp = int(300 + 4200 * b.dmg_by[o.id] / total)
                    if o.alive:
                        self.give_xp(o, xp)
                    else:
                        o.credit += xp
        announce(b.name + " / Juggernaut " + result, "boss")
        self.giant = None
        b.giant = False
        ratio, b.cool = self.restore
        b.r = radius_for(b.level)
        b.mhp = b.max_hp()
        b.hp = max(1, ratio * b.mhp)
        b.inv = 3
        b.reload = [0] * len(CLASSES[b.cls]["b"])
        self.bullets.clear()
        self.zones = [z for z in self.zones if z[5] is not b]
        self.finish_event()

    # ---------- damage ----------
    def hurt(self, t, dmg, by):
        if isinstance(by, Tank) and self.allies(t, by):
            return
        dmg *= 0.4 if t.has("iron") else 0.5 if t.has("brace") else 1
        if t.inv > 0 or not t.alive or t.has("shield"):
            return
        if t.has("burrow"):
            return
        if t.boss and t.name == "Titan":
            dmg *= 0.8
            if t.has("exposed") and isinstance(by, Tank):
                diff = math.atan2(by.y - t.y, by.x - t.x) - t.a
                if abs(math.sin(diff)) > 0.55:
                    dmg *= 2.5
        if (t.boss or t.giant) and isinstance(by, Tank):
            by.contrib += min(t.hp, dmg)
            t.dmg_by[by.id] = t.dmg_by.get(by.id, 0) + min(dmg, max(t.hp, 0))
        t.hp -= dmg
        if 0 < t.hp <= 1:
            t.unlock("Plot Armour")
        if t.hp < t.mhp * 0.13:
            t.critical = True
        t.last_hit = self.now
        if isinstance(by, Tank) and by is not t:
            by.confirm += 1
            if self.now - by.last_combat > 10:
                by.combat = 0
            by.last_combat = self.now
            t.attackers[by.id] = self.now
            t.incoming = math.atan2(by.y - t.y, by.x - t.x)
            t.grudge, t.grudge_t = by.id, self.now
        if t.hp <= 0:
            if t.giant:
                self.end_hunt("defeated")
            else:
                self.kill(t, by)

    def kill(self, t, by):
        self.drop_crown(t)
        t.alive = False
        t.died = self.now
        self.zone("wreck", t.x, t.y, t.r, 10, None, t.look[2])
        if t.boss:
            return self.boss_down(t)
        t.deaths += 1
        if isinstance(by, Tank):
            t.killer = by.name
            if by.alive and by is not t and not by.boss:
                self.elimination(by, t)
                if by.bot and random.random() < 0.3:
                    by.emo, by.emo_t = random.choice((1, 2, 5)), self.now + 2.5
        else:
            t.killer = by or "an accident"
        t.dead_info = {
            "by": t.killer,
            "score": int(t.xp),
            "lv": t.level,
            "cls": CLASSES[t.cls]["name"],
            "kills": t.kills,
            "secs": int(self.now - t.born),
        }
        EVENTS.append([t.killer, t.name, by.ecls() if isinstance(by, Tank) else "terrain", t.id])
        record_best(t)

    def shape_dead(self, s, by):
        s.hp = 0
        if isinstance(by, Tank):
            self.give_xp(by, SHAPES[s.k]["xp"])
        if s.k == 3:
            self.alpha_at = self.now + ALPHA_RESPAWN

    # ---------- simulation ----------
    def step(self, dt):
        self.packed.clear()
        self.now += dt
        now = CLOCK[0] = self.now
        self.events()
        self.resolve_zones()
        self.regenerate()
        tanks = [t for t in self.tanks if t.alive]
        byid = {t.id: t for t in self.tanks}

        for t in tanks:
            if t.boss:
                self.boss_think(t, tanks)
            elif t.bot:
                self.bot_think(t, tanks)
            if t.fx:
                t.fx = {k: v for k, v in t.fx.items() if v > now}
            t.heat = max(0,t.heat-dt*16)
            if now-t.last_combat<6:
                t.combat+=dt
                if t.combat>=90: t.unlock("Untouchable")
            # movement: ease toward the wanted velocity (recoil and knockback fade out naturally)
            self.contact(t)
            sp = t.speed() * (.66 if t.has("mud") or t.has("cold") else 1)
            if self.active("Overdrive"): sp*=1.2
            if t.has("repair"): t.hp=min(t.mhp,t.hp+dt*5)
            k = min(1.0, dt * (2.4 if self.active("Ice Age") else 6))
            t.vx += (t.mx * sp - t.vx) * k
            t.vy += (t.my * sp - t.vy) * k
            if t.has("anchor") or t.has("burrow"): t.vx=t.vy=0
            t.x = min(max(t.x + t.vx * dt, t.r), WORLD - t.r)
            t.y = min(max(t.y + t.vy * dt, t.r), WORLD - t.r)
            push_out(t, t.r)
            if t.inv > 0:
                t.inv -= dt
            rate = 0 if t.boss or t.giant else t.mhp * (.004 + .004 * t.stats[0]) * (5 if now - t.last_hit > 8 else 1)
            t.hp = min(t.mhp, t.hp + rate * dt)
            self.shoot(t, dt)

        # power-ups
        for t in tanks:
            if t.boss or t.giant or not t.alive:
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
            if b.kind=="missile":
                prey=min((o for o in tanks if o.id!=b.owner and not self.allies(byid.get(b.owner),o) and not self.hidden(o,b.x,b.y)),
                         key=lambda o:math.hypot(o.x-b.x,o.y-b.y),default=None)
                if prey:
                    a=math.atan2(b.vy,b.vx)
                    diff=(math.atan2(prey.y-b.y,prey.x-b.x)-a+math.pi)%(2*math.pi)-math.pi
                    a+=max(-dt*2,min(dt*2,diff))
                    b.vx,b.vy=375*math.cos(a),375*math.sin(a)
            if any(z[0]=="wall" and z[5].id!=b.owner and math.hypot(b.x-z[1],b.y-z[2])<z[3] for z in self.zones):
                continue
            b.x += b.vx * dt
            b.y += b.vy * dt
            if self.cover_hit(b,byid.get(b.owner)): continue
            if self.hazards and self.mode not in ("Portal Storm","Gold Rush","Crown Hunt"):
                hazard=next((h for h in self.hazards if h[0] in ("drone","spider") and
                             math.hypot(h[1]-b.x,h[2]-b.y)<b.r+20),None)
                if hazard and byid.get(b.owner) is not self.boss:
                    self.hazards.remove(hazard)
                    self.zone("impact",b.x,b.y,55,.28)
                    if b.owner in byid: self.give_xp(byid[b.owner],35)
                    continue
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
                            if self.giant and b.owner!=self.giant.id and o.owner!=self.giant.id: continue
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
                            self.splash(b,owner)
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
                if self.allies(owner,t) or t.id == b.owner or not t.alive or t.id in b.hit or t.has("burrow"):
                    continue
                rr = b.r + t.r
                dx, dy = t.x - b.x, t.y - b.y
                if dx * dx + dy * dy < rr * rr:
                    if t.has("magnet") and not t.inv:
                        b.vx,b.vy=-b.vx,-b.vy
                        b.owner,b.col=t.id,t.col
                        b.hit.append(t.id)
                        break
                    b.hit.append(t.id)
                    if t.inv <= 0:
                        spd = math.hypot(b.vx, b.vy) or 1
                        t.vx += b.vx / spd * 40
                        t.vy += b.vy / spd * 40
                    self.hurt(t, b.dmg, owner or "a stray bullet")
                    if b.kind=="cryo" and not t.inv and not t.has("shield"): t.fx["cold"]=now+1.4
                    if b.kind=="chain":
                        other=next((o for o in tanks if o!=owner and o!=t and o.alive and math.hypot(o.x-t.x,o.y-t.y)<250),None)
                        if other:
                            self.hurt(other,b.dmg*.6,owner)
                            self.zone("arc",t.x,t.y,math.hypot(other.x-t.x,other.y-t.y),.22,None,math.atan2(other.y-t.y,other.x-t.x))
                    self.splash(b,owner,t)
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
                if not (a.alive and b.alive) or a.has("burrow") or b.has("burrow"):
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
                    if a.inv<=0 and b.inv<=0:
                        self.hurt(b, da, a)
                        self.hurt(a, db, b)

        # shoves from ramming must not leave anything inside a stone
        for t in tanks:
            if t.alive:
                push_out(t, t.r)
                self.contact(t)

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
        elif self.boss is None and not self.mode and now >= self.boss_at and any(t.alive and not t.bot for t in self.tanks):
            self.spawn_boss()
        ld = self.leader()
        self.lead_id = ld.id if ld else 0
        if ld and ld.xp>0 and any(o.alive and o is not ld and not o.bot for o in self.tanks):
            ld.unlock("King of the Lab")

    def shoot(self, t, dt):
        cls = CLASSES[t.ecls()]
        firing = (t.fire or t.auto) and self.now>=t.jam and not t.has("charge")
        base = t.reload_time() * (.8 if self.active("Overdrive") else 1)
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
            t.shot += 1
            b = self.bullets[-1]
            b.kind = t.ecls()
            b.trail=t.look[1]
            if t.has("flame"):
                b.kind,b.life,b.r,b.hp="flame",.42,20,45
                b.dmg=min(9,b.dmg*.65)
                t.reload[i]*=.45
            elif t.has("chain"): b.kind="chain"
            elif t.has("cryo"): b.kind="cryo"
            if not t.boss: b.dmg=min(b.dmg,30 if t.ecls()=="destroyer" else 34)
            t.fx["revealed"]=self.now+1.2
            t.fx.pop("hide",None)
            t.fx.pop("ghost",None)
            if t.ecls()=="gunner" and not t.has("vent"):
                t.heat += 5
                if t.heat>=100:
                    t.jam=self.now+1.6
                    t.heat=65
                    break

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
            if o is not t and o.alive and not o.has("burrow") and not self.allies(t,o) and not self.hidden(o,t.x,t.y):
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
            if o is not b and o.alive and o.inv <= 0 and not self.hidden(o, b.x, b.y):
                d = math.hypot(o.x - b.x, o.y - b.y)
                if d < td:
                    target, td = o, d
        if self.now > b.strafe_t:
            b.strafe, b.strafe_t = random.choice((-1, 1)), self.now + random.uniform(2, 5)
        b.fire = False
        if target is None:
            b.a += 0.4 * TICK
            return self.steer(b, WORLD / 2 - b.x, WORLD / 2 - b.y)
        want = math.atan2(target.y - b.y, target.x - b.x)
        b.phase = 1 + int(b.hp < b.mhp * 0.65) + int(b.hp < b.mhp * 0.3)
        if b.has("burrow"):
            b.mx = b.my = 0
            return
        if self.now >= b.special:
            b.special = self.now + 7 - b.phase * (1.5 if b.name == "Reaper" else 1)
            x, y = target.x, target.y
            if b.name == "Titan":
                self.zone("slam", b.x, b.y, 270, 1.4, b)
                for i in range(-b.phase, b.phase + 1):
                    self.round(b, want + i * 0.32, "missile", 8, 375)
            elif b.name == "Sand Scorpion":
                b.fx["burrow"] = self.now + 1.6
                self.zone("emerge", x, y, 165, 1.6, b)
                for i in range(b.phase):
                    self.zone("tail", x + i * 150, y, 85, 0.85 + i * 0.2, b)
            elif b.name == "Reaper":
                self.zone("warp", x, y, 100, 0.9, b)
                self.zone("beam", b.x, b.y, 1300, 1.1, b, want)
                b.fx["charge"] = self.now + 1.2
            else:
                spider = b.name == "Spider Queen"
                for i in range(b.phase):
                    if len(self.hazards) < 10:
                        self.hazards.append(["spider" if spider else "drone", b.x + i * 25, b.y, self.now + 12])
                if spider:
                    self.zone("web", x, y, 190, 1.2, b)
                else:
                    self.zone("beam", b.x, b.y, 1400, 1.4, b, want)
            return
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
                # Overlapping viewports reuse the same immutable rows for this tick.
                cell = gx, gy
                if cell not in self.packed:
                    self.packed[cell] = (
                        [[s.id,s.k,int(s.x),int(s.y),round(s.rot,2),int(100*s.hp/SHAPES[s.k]["hp"])]
                         for s in self.sgrid.get(cell,()) if s.hp>0],
                        [[b.id,int(b.x),int(b.y),int(b.r),b.owner,b.col,b.kind,b.trail]
                         for b in self.bgrid.get(cell,()) if b.hp>0])
                shapes, shots = self.packed[cell]
                sh.extend(shapes)
                bu.extend(shots)
        now = self.now
        tk = [[o.id, int(o.x), int(o.y), round(o.a, 2), round(o.r, 1), CLS_INDEX[o.ecls()],
               int(100 * max(o.hp, 0) / o.mhp), o.name, o.level, 1 if o.inv > 0 else 0, o.col, o.dec,
               sum(1 << i for i, k in enumerate(("shield", "speed", "damage", "rapid", "overdrive")) if o.fx.get(k, 0) > now),
               o.say if o.say_t > now else "", o.emo if o.emo_t > now else -1, self.bounty(o),
               1 if o.id == self.lead_id else 0, o.shot, round(o.mhp),o.streak,o.look,o.has("burrow"),o.has("exposed"),o.has("hide") or o.has("ghost") or o.has("bush"),o.giant,o.has("repair"),o.has("magnet")]
              for o in self.tanks if o.alive and x0 < o.x < x1 and y0 < o.y < y1 and not self.hidden(o,cx,cy)]
        pu = [[p.id, p.k, int(p.x), int(p.y)] for p in self.pups if x0 < p.x < x1 and y0 < p.y < y1]
        msg = {"t": "s", "tick": tick, "v": [int(cx), int(cy), int(hh)], "k": tk, "h": sh, "b": bu, "u": pu}
        msg["zones"]=[[k,int(x),int(y),r,round(end-now,2),owner.id if owner else 0,a]
                      for k,x,y,r,end,owner,a in self.zones if x0-r<x<x1+r and y0-r<y<y1+r]
        if tick%5==0:
            msg["cover"]=[[k,x,y,r,round(hp,1),int(max(0,end-now))] for k,x,y,r,hp,end in self.terrain
                          if x0-120<x<x1+120 and y0-120<y<y1+120]
        msg["event"]=[self.mode,math.ceil(self.starts-now),math.ceil(self.ends-now),
                      self.carrier.id if self.carrier else 0, t in self.volunteers]
        msg["haz"]=[[k,int(x),int(y),round(end-now,1)] for k,x,y,end in self.hazards]
        if self.carrier: msg["crown"]=[int(self.carrier.x),int(self.carrier.y)]
        if t is not None:
            msg["me"] = {"id": t.id, "alive": t.alive, "xp": int(t.xp), "lv": t.level, "pts": t.points,
                         "cd":round(max(0,t.cool-now),1),"heat":int(t.heat),"jam":t.jam>now,
                         "st": t.stats[:], "cls": CLS_INDEX[t.ecls()], "ch": [CLS_INDEX[k] for k in t.choices()],
                         "hp": int(t.hp), "mhp": int(t.mhp), "kills": t.kills, "auto": t.auto,
                         "x": int(t.x), "y": int(t.y), "dead": t.dead_info, "col": t.col, "dec": t.dec,
                         "fx": [[k, round(v - now, 1)] for k, v in t.fx.items() if v > now and k in POWERUPS],
                         "active":[k for k,v in t.fx.items() if v>now and k not in POWERUPS],
                         "nt": t.notes, "streak": t.streak, "bounty": self.bounty(t),
                         "confirm":t.confirm, "incoming":round(t.incoming,2)}
            t.notes = []
            msg["me"].update(unlocks=t.notices, nemesis=t.last_killer if t.repeat>=3 else 0)
            t.notices=[]
        if tick % 10 == 0:
            ranked = sorted((o for o in self.tanks if o.alive and not o.boss), key=lambda o: -o.xp)
            ld = ranked[0] if ranked else None
            msg["lb"] = [[o.name, int(o.xp), o.id, CLS_INDEX[o.cls], o.col, o.level] for o in ranked[:10]]
            msg["board"]=[[o.name,CLS_INDEX[o.cls],o.level,o.total,o.deaths,o.assists,o.streak,
                           self.bounty(o),int(o.xp),o.id] for o in ranked]
            wanted=max(ranked,key=self.bounty,default=None)
            msg["wanted"]=[int(wanted.x),int(wanted.y)] if wanted and not self.hidden(wanted,cx,cy) and self.bounty(wanted) and now%8<2 else None
            if t:
                msg["career"]=[t.peak,t.total,round(t.contrib),t.revenge,dict(t.rivals),t.bosses,t.barrels]
            msg["tk"] = sorted({o.col for o in self.tanks if not o.bot and o is not t})
            msg["ld"] = [int(ld.x), int(ld.y), ld.id] if ld and not self.hidden(ld,cx,cy) else None
            msg["n"] = sum(1 for o in self.tanks if not o.bot)
            b = self.boss
            msg["boss"] = ([int(b.x), int(b.y), int(100 * max(b.hp, 0) / b.mhp), int(b.leave_at - now),b.name,b.phase]
                           if b is not None and b.alive else None)
            if self.giant:
                b=self.giant
                msg["boss"]=[int(b.x),int(b.y),int(100*b.hp/b.mhp),int(self.ends-now),b.name+" / Juggernaut",0]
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
        elif t=="quick" and c.p and c.p.alive and time.time()-c.last_emo>1.4:
            c.last_emo=time.time()
            c.p.say,c.p.say_t=QUICK[int(m.get("i",0))%len(QUICK)],ARENA.now+2.5
        elif t == "emo" and c.p is not None and c.p.alive:
            i = int(m.get("e", -1))
            now = time.time()
            if 0 <= i < EMOTES and now - c.last_emo > .8:
                c.last_emo = now
                c.p.emo, c.p.emo_t = i, ARENA.now + 2.5
        elif c.p is not None and c.p.alive:
            p = c.p
            if t=="volunteer" and ARENA.mode==HUNT and ARENA.now<ARENA.starts:
                if p in ARENA.volunteers: ARENA.volunteers.remove(p)
                else: ARENA.volunteers.add(p)
            elif t == "ability":
                ARENA.ability(p)
            elif t == "in":
                p.range = min(1050,max(40,float(m.get("range",400))))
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
    look=m.get("look")
    if isinstance(look,list) and len(look)==5:
        p.look=[v if type(v)==int and 0<=v<=limit else 0 for v,limit in zip(look,(4,3,3,11,3))]
    taken = {o.col for o in ARENA.tanks if not o.bot and o is not p}
    if 0 <= want < NCOL and want not in taken:
        p.col = want
    else:
        free = [i for i in range(NCOL) if i not in taken]
        p.col = free[0] if free else want % NCOL


def drop(c):
    p = c.p
    if p is not None:
        if p is ARENA.giant: ARENA.end_hunt("disconnected")
        ARENA.drop_crown(p)
        ARENA.volunteers.discard(p)
        if p.alive:
            record_best(p)
        if p in ARENA.tanks:
            ARENA.tanks.remove(p)
        c.p = None
    ARENA.balance_bots()
    if not any(not o.bot for o in ARENA.tanks):
        ARENA.first=True
        if ARENA.mode: ARENA.finish_event()
        if ARENA.boss: ARENA.remove_boss()


def config():
    return {"t": "cfg", "world": WORLD, "need": NEED, "stats": STAT_NAMES, "smax": STAT_MAX,
            "spec":[[c["skill"],c["desc"],c["hp"],c["speed"],sum(b["dm"] for b in c["b"]),c["b"][0]["rl"],c["cooldown"]] for c in CLASSES.values()],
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
def send_frames(c):
    while not c.dead:
        packet=c.frames.get()
        if packet is None: break
        c.send(packet)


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
    c.frames=queue.Queue(3)
    threading.Thread(target=send_frames,args=(c,),daemon=True).start()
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
            c.dead=True
            if not c.frames.full(): c.frames.put(None)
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
                        if c.dead or c.frames.full(): continue
                        msg = ARENA.view(c, tick)
                        if ev:
                            msg["ev"] = ev
                        if ann:
                            msg["ann"] = ann
                        c.frames.put_nowait(msg)
            except Exception:
                traceback.print_exc()
        d = nxt - time.time()
        if d > 0:
            time.sleep(d)
        else:
            nxt = time.time()


threading.Thread(target=_loop, daemon=True).start()
