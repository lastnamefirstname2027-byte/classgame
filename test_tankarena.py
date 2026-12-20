"""Offline gameplay and lifecycle tests. Never touch live scores."""

import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import tankarena as game


class ArenaTests(unittest.TestCase):
    def setUp(self):
        game.CLOCK[0] = 0
        self.a = game.Arena()
        self.enterContext(patch.object(game, "record_best"))
        self.enterContext(patch.object(game, "ARENA", self.a))
        self.addCleanup(game.EVENTS.clear)
        self.addCleanup(game.ANN.clear)

    def join(self, n=1):
        clients = []
        for i in range(n):
            c = SimpleNamespace(p=None, asp=1.78, last_emo=0)
            game.handle(c, dict(t="play", name=f"Test {i}"))
            clients.append(c)
        return clients

    def test_join_death_respawn(self):
        a, b = self.join(2)
        self.assertEqual(len(self.a.view(a, 10)["board"]), 2)
        json.dumps(self.a.view(b, 10))
        self.a.give_xp(a.p, 1000)
        self.a.hurt(a.p, 200, b.p)
        self.assertTrue(a.p.alive)
        a.p.fire = True
        self.a.shoot(a.p, game.TICK)
        self.a.hurt(a.p, 200, b.p)
        self.assertFalse(a.p.alive)
        self.a.now += 2
        game.handle(a, dict(t="play", name="Again"))
        self.assertEqual(a.p.xp, 250)
        self.assertTrue(a.p.inv)
        game.drop(a)
        self.assertEqual(len(self.a.tanks), 1)

    def test_classes(self):
        (a,) = self.join()
        p = a.p
        self.a.upgrade_class(p, "rail")
        self.assertEqual(p.cls, "basic")
        self.a.give_xp(p, game.NEED[10])
        branches = p.choices()
        self.assertEqual(len(branches), 4)
        self.a.give_xp(p, game.NEED[25])
        for key in branches:
            p.cls = "basic"
            self.a.upgrade_class(p, key)
            self.assertEqual(len(p.choices()), 2)
            for child in p.choices():
                p.cls = key
                self.a.upgrade_class(p, child)
                self.assertEqual(p.cls, child)
        for key in game.CLASSES:
            if key in ("boss", "giant"):
                continue
            p.cls, p.cool = key, 0
            self.a.ability(p)
            self.assertGreater(p.cool, 0)
            self.a.now += 0.25
            old = p.cool
            self.a.ability(p)
            self.assertEqual(p.cool, old)

    def test_kills(self):
        a, b, c = (s.p for s in self.join(3))
        for _ in range(3):
            b.inv = 0
            self.a.hurt(b, 3, c)
            self.a.hurt(b, 1000, a)
            self.a.spawn_tank(b)
        self.assertEqual(b.repeat, 3)
        self.assertEqual(a.streak, 2)
        self.assertEqual(c.assists, 3)
        a.inv = 0
        self.a.hurt(a, 1000, b)
        self.assertIn("Revenge Arc", b.awards)

    def test_cover(self):
        p = self.join()[0].p
        brick = next(t for t in self.a.terrain if t[0] == "brick")
        b = game.Bullet(p.id, *brick[1:3], 5, 0, 5, 100, 1, 1, 0)
        self.assertTrue(self.a.cover_hit(b, p))
        p.x, p.y = brick[1:3]
        self.a.now += 50
        self.a.regenerate()
        self.assertEqual(brick[4], 0)
        p.x = -100
        self.a.regenerate()
        self.assertGreater(brick[4], 0)

    def test_powerups(self):
        p = self.join()[0].p
        for i, name in enumerate(game.POWERUPS):
            self.a.pickup(p, game.PowerUp(i, p.x, p.y))
            self.assertLessEqual(len(set(p.fx).intersection(game.RARE)), 1)
            if i:
                self.assertTrue(p.has(name))
        self.a.now = 60
        self.a.step(game.TICK)
        self.assertFalse(set(p.fx).intersection(game.POWERUPS))

    def test_events(self):
        self.join(2)
        self.a.boss_at = float("inf")
        for name in game.MODES:
            self.a.plan(name)
            self.a.now = self.a.starts
            self.a.step(game.TICK)
            self.assertTrue(self.a.active(name))
            self.a.spawn_boss()
            self.assertIsNone(self.a.boss)
            self.a.now = self.a.ends
            self.a.step(game.TICK)
            self.assertFalse(self.a.mode or self.a.hazards or self.a.carrier)

    def test_crown_and_portals(self):
        a, b = self.join(2)
        self.a.plan("Crown Hunt")
        self.a.now = self.a.starts
        self.a.events()
        a.p.x, a.p.y = self.a.hazards[0][1:3]
        self.a.events()
        self.assertIs(self.a.carrier, a.p)
        self.a.now += 4
        self.a.events()
        self.assertGreater(a.p.xp, 0)
        self.a.kill(a.p, b.p)
        self.assertIsNone(self.a.carrier)
        self.assertEqual(self.a.hazards[0][0], "crown")
        self.a.finish_event()
        self.a.plan("Portal Storm")
        self.a.now = game.CLOCK[0] = self.a.starts
        self.a.events()
        b.p.x, b.p.y = self.a.hazards[0][1:3]
        self.a.events()
        self.assertEqual([b.p.x, b.p.y], self.a.hazards[1][1:3])

    def test_phantom_and_gunner(self):
        p = self.join()[0].p
        p.cls = "phantom"
        self.a.ability(p)
        self.assertTrue(self.a.hidden(p, p.x + 200, p.y))
        p.fire = True
        self.a.shoot(p, game.TICK)
        self.assertFalse(self.a.hidden(p, p.x + 200, p.y))
        p.cls = "gunner"
        for _ in range(120):
            self.a.shoot(p, game.TICK)
        self.assertGreater(p.jam, 0)
        p.cool = 0
        self.a.ability(p)
        self.assertFalse(p.jam or p.heat)

    def test_declined_hunt(self):
        self.join(5)
        self.a.plan(game.HUNT)
        self.a.now = self.a.starts
        self.a.events()
        self.assertFalse(self.a.giant or self.a.mode)

    def test_event_scheduler(self):
        self.join(2)
        self.a.event_at = 0
        self.a.spawn_boss()
        self.a.events()
        self.assertFalse(self.a.mode)
        self.a.remove_boss()
        self.a.events()
        previous = self.a.mode
        self.assertTrue(previous)
        self.a.finish_event()
        self.a.now = self.a.event_at
        self.a.events()
        self.assertNotEqual(previous, self.a.mode)

    def test_bosses(self):
        a, b = (s.p for s in self.join(2))
        for name in game.BOSSES:
            self.a.spawn_boss(name)
            boss = self.a.boss
            a.inv = 0
            a.x, a.y = boss.x + 220, boss.y
            self.a.now += 5
            self.a.boss_think(boss, self.a.tanks)
            self.assertTrue(any(z[5] is boss for z in self.a.zones))
            self.a.now += 2
            game.CLOCK[0] = self.a.now
            self.a.resolve_zones()
            a.hp = a.mhp
            self.a.hurt(boss, 500, a)
            self.a.hurt(boss, 10000, b)
            self.assertIsNone(self.a.boss)
        self.assertEqual(a.bosses, 5)
        self.assertIn("Boss Hunter", b.awards)
        self.assertGreater(b.xp, a.xp)

    def test_hunt(self):
        clients = self.join(5)
        b, p, q = [c.p for c in clients[:3]]
        b.cls = "scout"
        for result in ("defeat", "timeout", "disconnect"):
            self.a.plan(game.HUNT)
            game.handle(clients[0], {"t": "volunteer"})
            self.a.now = self.a.starts
            self.a.events()
            self.assertIs(self.a.giant, b)
            p.inv = 0
            hp = p.hp
            self.a.hurt(p, 20, q)
            self.assertEqual(p.hp, hp)
            if result == "defeat":
                self.a.hurt(b, 5000, p)
                self.assertGreater(p.xp, 0)
            elif result == "timeout":
                self.a.now = self.a.ends
                self.a.events()
                self.assertIn("Juggernaut", b.awards)
            else:
                game.drop(clients[0])
            self.assertFalse(b.giant or self.a.mode)
            self.assertEqual(b.cls, "scout")
