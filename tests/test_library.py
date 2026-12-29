import os
import pty
import tty
import unittest

from emulator import Emulator
from examples.sequences.__main__ import EFFECTS, PHASES, show
from ledcube import ArduinoCube, Cube, delayed, fade, hold


class CubeTest(unittest.TestCase):
    def test_set(self):
        cube = Cube()
        cube.set(-1, -1, 2, 0.5)
        cube.off(0, 0, 2)
        self.assertEqual(sum(v == 0.5 for v in cube._state), 24)
        cube.clear()
        self.assertFalse(any(cube._state))

    def test_out_of_cube(self):
        for pt in ((5, 0, 0), (0, -2, 0), (0, 0, 5)):
            with self.assertRaises(IndexError):
                Cube().on(*pt)

    def test_no_response(self):
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        tty.setraw(slave)
        with self.assertRaises(TimeoutError):
            ArduinoCube(path=os.ttyname(slave), connect_timeout=0.3)


class ArduinoCubeTest(unittest.TestCase):
    def setUp(self):
        self.emulator = Emulator()
        self.addCleanup(self.emulator.close)
        self.cube = ArduinoCube(path=self.emulator.port)
        self.addCleanup(self.cube.serial.close)

    def test_set(self):
        self.cube.set(-1, 0, 0, 0.5)
        self.cube.on(1, 2, 3)
        self.cube.on(4, 4, 4)
        self.cube.off(4, 4, 4)
        expected = [0] * 125
        for x in range(5):
            expected[(4 - x) + 5 * 4] = 55
        expected[88] = 111
        self.assertEqual(self.emulator.state().leds, expected)

    def test_play_once(self):
        value = self.cube.play(9, [hold(0.2, 50), fade(0.8, 150)], loop=False)
        self.cube.set(1, 2, 3, value)
        last = self.emulator.record(0.5)[-1]
        self.assertAlmostEqual(last.brightness(88), 0.8, delta=0.02)

    def test_play_loop(self):
        self.cube.play(0, [hold(0, 0), fade(1, 200), fade(0, 200)])
        values = [(s.time, s.sequences[0]) for s in self.emulator.record(1.2)]
        top = max(v for _, v in values)
        peaks = [t for t, v in values if v == top]
        periods = [b - a for a, b in zip(peaks, peaks[1:]) if b - a > 20]
        self.assertTrue(periods)
        for period in periods:
            self.assertAlmostEqual(period, 400, delta=10)

    def test_invalid_values(self):
        cube = self.cube
        for call in (
            lambda: cube.set(0, 0, 0, 2),
            lambda: cube.set(0, 0, 0, 0x90),
            lambda: cube.play(16, [hold(1, 1)]),
            lambda: cube.play(0, []),
            lambda: cube.play(0, [hold(1, 1)] * 9),
            lambda: cube.play(0, [hold(1, 1)] * 8, loop=False),
            lambda: cube.play(0, [fade(1, 1)]),
            lambda: cube.play(0, [hold(1.1, 1)]),
            lambda: cube.play(0, [hold(1, 16384)]),
            lambda: cube.seq_item(0, 8, cube.SEQ_SET, 0, 0),
            lambda: cube.seq_item(0, 0, 1, 0, 0),
            lambda: cube.seq_item(0, 0, cube.SEQ_GOTO, 8, 0),
        ):
            with self.assertRaises(ValueError):
                call()


def level(wave, time):
    """Ideal brightness of the periodic wave"""
    time %= sum(ms for _, ms in wave)
    previous = wave[-1][0]
    for target, ms in wave:
        if time < ms:
            return previous + (target - previous) * time / ms
        time -= ms
        previous = target


class DelayedTest(unittest.TestCase):
    def test_steps(self):
        wave = [(1, 100), (0, 300), (0, 600)]
        for delay in range(0, 1000, 50):
            steps = delayed(wave, delay)
            self.assertLessEqual(len(steps), 5)
            self.assertEqual(sum(ms for *_, ms in steps), 1000)
            self.assertAlmostEqual(steps[0][1], level(wave, -delay))

    def test_effects(self):
        """All 16 sequences play the wave of the effect with the right delays"""
        for name, effect in EFFECTS.items():
            with self.subTest(name), Emulator() as emulator:
                cube = ArduinoCube(path=emulator.port)
                show(cube, effect)
                states = emulator.record(1)[::60]
                cube.serial.close()

                wave = effect()[0]
                period = sum(ms for _, ms in wave)

                def error(start):
                    return max(abs(s.sequences[i] / 0xE000 - level(wave, s.time - start - i * period // PHASES))
                               for s in states for i in range(PHASES))
                # Time of the start is not known, find the best one
                self.assertLess(min(map(error, range(0, period, 5))), 0.12)
                self.assertTrue(any(v >= 112 for v in states[-1].leds))
