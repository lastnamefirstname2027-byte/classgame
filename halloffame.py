"""All-time records for the Hall of fame on the home page.

Death Race (fastest lap on each track, race wins), Car Soccer (goals, match wins, demolitions) and
Rooftop Rumble (wins, head hits) are kept here, in hall.json next to the scores file. Tank Arena keeps its own best scores
(tanks_best.json); summary() adds those in. Only players who set a name count, not bots.
"""

import json
import os
import re
import threading

FILE = os.path.join(os.path.dirname(os.environ.get("DATA_FILE", "scores.json")) or ".", "hall.json")
LOCK = threading.Lock()
DEFAULT_NAME = re.compile(r"^(DRIVER \d+|PILOT|PLAYER|BOT|APEX BOT|ROOKIE BOT|ALLEY BOT|BOSS BOT)?$")


def _load():
    try:
        with open(FILE, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    if not isinstance(d, dict):
        d = {}
    d.setdefault("race", {}).setdefault("laps", {})
    d["race"].setdefault("wins", {})
    for board in ("goals", "wins", "demos"):
        d.setdefault("soccer", {}).setdefault(board, {})
    for board in ("wins", "bonks"):
        d.setdefault("rumble", {}).setdefault(board, {})
    return d


DATA = _load()


def _save():
    try:
        folder = os.path.dirname(FILE)
        if folder:
            os.makedirs(folder, exist_ok=True)
        tmp = FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(DATA, f)
        os.replace(tmp, FILE)
    except OSError:
        pass


def counts(name):
    return bool(name) and not DEFAULT_NAME.match(str(name))


def add(game, board, name, n=1):
    """Add to a counter, e.g. add("soccer", "goals", "VIBHU")."""
    if not counts(name):
        return
    with LOCK:
        b = DATA[game][board]
        b[name] = b.get(name, 0) + n
        _save()


def lap(track, name, secs):
    """Death Race: remember a player's fastest lap on a track."""
    if not counts(name) or secs <= 0:
        return
    with LOCK:
        b = DATA["race"]["laps"].setdefault(str(track), {})
        if secs < b.get(name, float("inf")):
            b[name] = round(secs, 2)
            _save()


def _top(board, n=5, low=False):
    return sorted(board.items(), key=lambda kv: (kv[1] if low else -kv[1], kv[0]))[:n]


def summary(tank_best):
    with LOCK:
        laps = {k: _top(v, 3, low=True) for k, v in DATA["race"]["laps"].items()}
        return {
            "tanks": tank_best,
            "race": {"laps": laps, "wins": _top(DATA["race"]["wins"])},
            "soccer": {b: _top(DATA["soccer"][b]) for b in ("goals", "wins", "demos")},
            "rumble": {b: _top(DATA["rumble"][b]) for b in ("wins", "bonks")},
        }
