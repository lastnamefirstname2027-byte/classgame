"""Run with python -B -m unittest test_deathrace."""

import unittest
from unittest.mock import patch
import deathrace as d


def game(k=0, n=2):
    r = d.Race()
    r.players = [d.Racer(i) for i in range(n)]
    for p in r.players:
        p.vote = k
    r.start()
    return r


class TestRace(unittest.TestCase):
    def test_multiplayer_bot(self):
        r = d.Race()
        r.players = [d.Racer(i) for i in range(2)]
        p, q = r.players
        p.ready = True
        r.set_bot(True)
        r.set_bot(True)
        self.assertEqual(len(r.players), 3)
        self.assertEqual(r.count, 0)
        q.ready = True
        r.ready()
        r.step()
        r.set_bot(False)
        self.assertEqual(r.players, [p, q])
        r.set_bot(True)
        self.assertEqual(r.count, 599)
        bot = r.players[-1]
        r.start()
        for _ in range(120):
            r.step()
        self.assertGreater(bot.v, 0)
        r.set_bot(False)
        self.assertIn(bot, r.players)

    def test_eighth_human_replaces_bot(self):
        from types import SimpleNamespace
        r = d.Race()
        r.players = [d.Racer(i) for i in range(7)]
        r.set_bot(True)
        with patch.object(d, "race", r):
            d.seat(SimpleNamespace(p=None))
            self.assertEqual(d.live()["lobby"], 8)
        self.assertEqual(len({p.id for p in r.players}), 8)
        r.set_bot(True)
        self.assertEqual(len(r.players), 8)

    def test_blast_damage(self):
        for key, item, amount in [("q", -1, 68), ("e", 7, 66), ("e", 6, 64)]:
            r = game(n=6)
            p, q, shield, protected, distant, weak = r.players
            p.car, p.item, r.t = 3, item, 4
            shield.shield = protected.guard = 1
            distant.x += 1000
            weak.hp = 1
            r.action(p, key)
            self.assertAlmostEqual(q.hp, 100 - amount * .968)
            self.assertAlmostEqual(p.damage, 1 + amount * .968)
            self.assertEqual((weak.deaths, p.kills), (1, 1))
            self.assertTrue(all(a.hp == 100 for a in (shield, protected, distant, p)))

    def test_solo_lobby(self):
        r = d.Race()
        human = d.Racer(0)
        r.players.append(human)
        r.solo(human)
        r.solo(human)
        self.assertEqual((len(r.players), r.count), (2, 600))
        human.ready = False
        r.ready()
        self.assertEqual(r.players, [human])
        self.assertEqual(r.count, 0)
        r.solo(human)
        friend = d.Racer(2)
        r.players.append(friend)
        r.ready()
        self.assertEqual(r.players, [human, friend])
        self.assertEqual(r.count, 0)

    def test_solo_finish(self):
        for k in range(3):
            r = d.Race()
            human = d.Racer(0)
            r.players.append(human)
            r.solo(human)
            bot = r.players[1]
            human.vote = k
            r.start()
            for _ in range(60 * 270):
                r.step()
                if bot.finish:
                    break
            self.assertEqual(bot.lap, 3)
            human.online = False
            for _ in range(610):
                r.step()
            self.assertEqual(r.phase, "lobby")
            self.assertFalse(r.players)

    def test_lobby(self):
        r = d.Race()
        r.players = [d.Racer(i) for i in range(8)]
        p, q, *_ = r.players
        p.ready = True
        r.ready()
        self.assertFalse(r.count)
        q.ready = True
        r.ready()
        r.step()
        r.ready()
        self.assertEqual(r.count, 599)
        q.ready = False
        r.ready()
        self.assertFalse(r.count)
        q.ready = True
        r.ready()
        q.vote = 0
        p.vote = 2
        with patch.object(d.random, "choice", return_value=2) as pick:
            for _ in range(600):
                r.step()
            pick.assert_called_once_with([0, 2])
        self.assertEqual(r.phase, "race")
        self.assertEqual(r.map, 2)

    def test_drive(self):
        for m, c in enumerate(d.CIRCUITS):
            times = []
            for k in range(5):
                p = d.Racer(0)
                p.car = k
                p.start(c, 0)
                # Test-only lookahead controller using normal binary driving inputs.
                for i in range(6000):
                    x, y, _ = c.at(round(p.s) + 11, -82)
                    error = d.angle(d.atan2(y - p.y, x - p.x) - p.a)
                    p.keys = {"w"}
                    if abs(error) > 0.021:
                        p.keys.add("d" if error > 0 else "a")
                    if p.drive(c):
                        break
                self.assertEqual(p.gate, 8)
                times.append(round(i / 60, 2))
            print("Map", m, "lap seconds", times)
            self.assertLess(max(times) / min(times), 1.16)

    def test_reverse(self):
        c = d.CIRCUITS[0]
        p = d.Racer(0)
        p.start(c, 0)
        for key in "wsws":
            p.keys = {key}
            for i in range(100):
                self.assertFalse(p.drive(c))

    def test_alternate(self):
        for c in d.CIRCUITS:
            p = d.Racer(0)
            p.start(c, 1)
            for _ in range(1200):
                i = round(p.s) + 9
                x, y, _ = c.at(i, 94 + c.offsets[i])
                error = d.angle(d.atan2(y - p.y, x - p.x) - p.a)
                p.keys = {"w", "d" if error > 0 else "a"}
                p.drive(c)
                if c.island(p.s):
                    lateral, _ = c.project(p)
                    self.assertGreater(lateral, c.offset(p.s))
                if p.gate:
                    break
            self.assertEqual(p.gate, 1)

    def test_grace(self):
        r = game()
        for p in r.players:
            p.online = False
        for _ in range(610):
            r.step()
        self.assertEqual(r.phase, "lobby")
        self.assertFalse(r.players)

    def test_performance(self):
        c = d.CIRCUITS[0]
        for k in range(5):
            p = d.Racer(0)
            p.car = k
            p.start(c, 0)
            p.keys = {"w"}
            for _ in range(60):
                p.drive(c)
            first = p.v
            for _ in range(70):
                p.drive(c)
            top = p.v
            p.keys.add("d")
            before = p.a
            p.drive(c)
            print(
                k,
                "1s speed, top speed, turn rate:",
                round(first),
                round(top),
                round((p.a - before) / d.DT, 2),
            )
            self.assertTrue(550 < top < 610)

    def test_weapons_at_racing_speed(self):
        for item, gap, base in [(2, -9, 70), (0, 60, 68)]:
            with self.subTest(item=item):
                r = game()
                r.t = 4
                attacker, target = r.players
                for car, s in [(attacker, 12), (target, 12 + gap)]:
                    car.s = s
                    car.x, car.y, car.a = r.c.at(s, -70)
                    car.v = 580
                    car.keys = {"w"}
                attacker.item = item
                r.action(attacker, "e")
                for _ in range(216):
                    r.step()
                    if not r.objects:
                        break
                self.assertAlmostEqual(attacker.damage, base * .968)
                self.assertAlmostEqual(target.hp, 100 - attacker.damage)

    def test_items(self):
        for k in range(8):
            r = game()
            p, q = r.players
            p.item = k
            r.action(p, "e")
            self.assertEqual(p.item, k)
            r.t = 4
            p.hp = p.fuel = 60
            q.s = p.s + (8 if k == 0 else -2)
            q.x, q.y, q.a = r.c.at(q.s, -65)
            r.action(p, "e")
            self.assertEqual(p.item, -1)
            for i in range(41):
                r.step()
            if k in (0, 1, 2, 6, 7):
                self.assertLess(q.hp, 100)
            self.assertTrue(
                [
                    q.hp < 80,
                    q.oil,
                    q.hp < 80,
                    p.hp == 95,
                    p.shield,
                    p.fuel == 100,
                    q.emp,
                    abs(q.px) > 0,
                ][k],
                k,
            )

    def test_power_and_recovery(self):
        for k in range(5):
            r = game()
            p, q = r.players
            r.t = 5
            p.car = k
            r.action(p, "q")
            self.assertEqual(p.active, d.DURATION[k])
            if k == 3:
                self.assertNotEqual(q.py, 0)
            r.damage(q, p, 40)
            self.assertTrue(p.hp > 85 if k == 1 else p.hp < 85)
            p.hp = 1
            r.damage(q, p, 20)
            self.assertEqual(p.dead, .5)
            for _ in range(30):
                r.step()
            self.assertTrue(p.guard and p.cd and p.hp == 100)
            p.fuel = 47
            r.action(p, "r")
            for _ in range(47):
                r.step()
            self.assertLessEqual(p.fuel, 54)

    def test_two_hits_and_exact_respawn(self):
        for car in range(5):
            for damage in (d.OIL_DAMAGE, d.MISSILE_DAMAGE, d.MINE_DAMAGE,
                           d.EMP_DAMAGE, d.REPULSOR_DAMAGE, d.SHOCKWAVE_DAMAGE):
                r = game()
                p, q = r.players
                q.car, q.v = car, 430
                r.damage(p, q, damage)
                self.assertTrue(0 < q.hp <= 50)
                r.damage(p, q, damage)
                self.assertEqual((q.hp, p.kills, q.deaths), (0, 1, 1))
                location = (q.x, q.y, q.s, q.a)
                for _ in range(29):
                    r.step()
                self.assertTrue(q.dead)
                r.step()
                self.assertEqual((q.dead, q.hp, q.guard), (0, 100, 2))
                self.assertEqual((q.x, q.y, q.s, q.a), location)

    def test_shared_box(self):
        r = game()
        p, q = r.players
        p.x, p.y = r.c.boxes[0]
        p.s = 24
        r.step()
        self.assertGreaterEqual(p.item, 0)
        self.assertIn(0, r.state()["used"])
        p.x, p.y, p.s = q.x, q.y, q.s
        q.x, q.y = r.c.boxes[0]
        q.s = 24
        for _ in range(479):
            r.step()
        self.assertEqual(q.item, -1)
        r.step()
        r.step()
        self.assertGreaterEqual(q.item, 0)

    def test_no_wasted_blast(self):
        r = game()
        p, q = r.players
        r.t, p.car, p.item, q.shield = 4, 3, 7, 1
        r.action(p, "q")
        r.action(p, "e")
        self.assertEqual((p.cd, p.item, q.hp), (0, 7, 100))
        q.shield = 0
        r.action(p, "q")
        r.action(p, "e")
        self.assertEqual((q.dead, p.kills), (.5, 1))

    def test_nitro(self):
        p = d.Racer(0)
        c = d.CIRCUITS[0]
        p.start(c, 0)
        p.keys = {"n", "w"}
        for _ in range(240):
            p.drive(c)
        self.assertAlmostEqual(p.fuel, 0)
        p.keys.clear()
        for _ in range(840):
            p.drive(c)
        self.assertGreater(p.fuel, 99)

    def test_finish(self):
        r = game()
        p, q = r.players
        p.s = 3 * r.c.n - 0.2
        p.x, p.y, p.a = r.c.at(0, -65)
        p.gate, p.lap, p.v = 23, 2, 300
        r.step()
        self.assertTrue(p.finish)
        for _ in range(1802):
            r.step()
        self.assertEqual(r.phase, "results")
        self.assertFalse(q.finish)
        r.lobby()
        r.start()
        self.assertFalse(p.finish or p.lap)
