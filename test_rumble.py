import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import rumble as game


def client(k):
    messages = []
    return SimpleNamespace(name="PLAYER", room=None, critter=k, messages=messages, out_put=messages.append)


class RumbleTest(unittest.TestCase):
    def setUp(self):
        self.hall = patch.object(game.halloffame, "add").start()
        self.addCleanup(patch.stopall)
        game.LOCK.acquire()
        self.addCleanup(game.LOCK.release)
        self.addCleanup(game.ROOMS.clear)
        self.a, self.b = client(0), client(3)

    def pair(self, venue="city"):
        game.handle(self.a, dict(t="join", map=venue))
        game.handle(self.b, dict(t="join", map="random"))
        r = self.a.room
        self.assertIs(r, self.b.room)
        self.assertEqual(r.phase, "intro")
        r.step(r.deadline)
        return r

    def test_venues(self):
        for venue in (*game.MAPS, "random", "bogus"):
            r = self.pair(venue)
            self.assertEqual(r.view(0)["map"], r.view(1)["map"])
            self.assertIn(r.map, game.MAPS if venue not in game.MAPS else (venue,))
            game.leave(self.a)
            game.leave(self.b)

    def test_events_and_rematch(self):
        r = self.pair()
        events = set()
        for _ in range(14):
            n = r.turns
            while not r.event:
                r.end_turn()
                self.assertLessEqual(r.turns-n, 6)
            self.assertGreaterEqual(r.turns-n, 4)
            events.add(r.event)
            self.assertEqual(r.view(0)["event"], r.view(1)["event"])
            r.step(r.event_end)
            self.assertIsNone(r.event)
        self.assertEqual(events, set(game.UNIVERSAL + game.SPECIALS[0] + game.SPECIALS[3]))
        r.chaos()
        r.players[0]["stats"]["hits"] = 2
        r.finish(0)
        self.hall.assert_called_with("rumble", "wins", "PLAYER")
        game.handle(self.a, dict(t="again", map="moon"))
        game.handle(self.b, dict(t="again"))
        self.assertEqual((r.round, r.map, r.turns, r.event), (2, "moon", 0, None))
        self.assertFalse(any(r.players[0]["stats"].values()))

    def test_reactions_and_turns(self):
        r = self.pair()
        other = r.players[1-r.turn]["c"]
        game.handle(other, dict(t="use", item="shield"))
        game.handle(other, dict(t="throw"))
        self.assertFalse(r.players[1-r.turn]["shield"])
        self.assertEqual(r.phase, "aim")
        for i in (-1, 4, True, None, 2, 0):
            game.handle(other, dict(t="emote", i=i))
        game.handle(other, dict(t="taunt", i=2))
        for c in (self.a, self.b):
            self.assertEqual([m["i"] for m in c.messages if m["t"] in ("emote","taunt")], [2])
        r.step(r.deadline)
        self.assertEqual(r.players[1-r.turn]["stats"]["timeouts"], 1)

    def test_scoring(self):
        r = self.pair()
        r.turn = 0
        r.pending = [dict(kind="brick", gone=[[0, 1]])]*2 + [dict(kind="head", who=1, dmg=33)]
        r.land()
        stats = r.players[0]["stats"]
        self.assertEqual((stats["hits"], stats["bonks"], stats["bricks"]), (1, 1, 1))

    def test_bots(self):
        other = self.pair()
        for level in game.LEVELS:
            c = client(2)
            game.handle(c, dict(t="join", bot=level, map="chai"))
            r = c.room
            self.assertEqual(r.map, "chai")
            r.turn = 1
            r.start_turn()
            r.step(time.monotonic()+3)
            r.search.result(timeout=5)
            r.step(time.monotonic()+3)
            self.assertEqual(r.phase, "flight")
            self.assertEqual(other.phase, "aim")
            self.assertEqual(r.players[1]["stats"]["throws"], 1)
            game.leave(c)

    def test_duplicate_fighters_and_vote_split(self):
        self.b.critter = self.a.critter
        game.handle(self.a, dict(t="join", map="hall"))
        game.handle(self.b, dict(t="join", map="beach"))
        room = self.a.room
        self.assertIn(room.map, ("hall", "beach"))
        for _ in range(12):
            room.chaos()
        self.assertEqual(room.seen, set(game.UNIVERSAL + game.SPECIALS[0]))
        game.handle(self.a, dict(t="event", event="bear"))
        self.assertNotEqual(room.event, "bear")

    def test_rematch_map_and_validated_input(self):
        game.handle(self.a, dict(t="hello", critter=-1, name="Player"))
        self.assertEqual(self.a.critter, 0)
        room = self.pair("world")
        current = room.players[room.turn]["c"]
        game.handle(current, dict(t="throw", a="nan"))
        game.handle(current, dict(t="throw", p="inf"))
        self.assertEqual(room.phase, "aim")
        game.handle(current, dict(t="taunt", i=5))
        self.assertEqual(self.b.messages[-1]["i"], 5)
        room.finish(0)
        for c in [self.a, self.b]:
            game.handle(c, dict(t="again"))
        self.assertEqual(room.map, "world")
        self.assertEqual(room.phase, "intro")

    def test_hall_compatibility(self):
        from unittest.mock import mock_open
        hall = game.halloffame
        record = '{"rumble":{"wins":{"VETERAN":7},"bonks":{"ACE":4}}}'
        with patch("builtins.open", mock_open(read_data=record)), patch.object(hall, "DATA", hall._load()):
            self.assertEqual(hall.summary([])["rumble"], {"wins": [("VETERAN", 7)], "bonks": [("ACE", 4)]})
