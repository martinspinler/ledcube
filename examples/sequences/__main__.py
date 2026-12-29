"""Animations played by the cube firmware itself

All effects use the same trick: 16 sequences play the same periodic wave,
each one delayed by 1/16 of the period. The effect only decides which delay
(phase 0-15) belongs to each LED, None keeps the LED dark.

    python -m examples.sequences          show all effects around
    python -m examples.sequences rain     start one effect and exit
"""
import argparse
import math
import random
import time

from ledcube import ArduinoCube, fade, hold


PHASES = ArduinoCube.SEQ_COUNT
SIZE = 5
CENTER = SIZE // 2

HEART = [
    ".#.#.",
    "#####",
    "#####",
    ".###.",
    "..#..",
]


def ripple():
    """Spheres of light growing from the center"""
    def phase(x, y, z):
        return round(2 * math.dist((x, y, z), (CENTER,) * 3))
    return [(1, 200), (0, 600), (0, 800)], phase


def rain():
    """Drops with fading tails falling in random columns"""
    start = {(x, y): random.randrange(PHASES) for x in range(SIZE) for y in range(SIZE)}

    def phase(x, y, z):
        return start[x, y] + SIZE - 1 - z
    return [(1, 60), (0.1, 230), (0, 290), (0, 1720)], phase


def helix():
    """Ribbon winding around the walls of the cube"""
    # One layer has 16 LEDs around, exactly one for each phase
    last = SIZE - 1
    ring = [(i, 0) for i in range(last)] + [(last, i) for i in range(last)]
    ring += [(last - i, last) for i in range(last)] + [(0, last - i) for i in range(last)]

    def phase(x, y, z):
        return ring.index((x, y)) + 3 * z if (x, y) in ring else None
    return [(1, 60), (1, 180), (0, 160), (0, 1520)], phase


def fireflies():
    """Lonely lights slowly glowing in the dark"""
    def phase(x, y, z):
        return random.randrange(PHASES) if random.random() < 0.3 else None
    return [(0.7, 600), (0.2, 300), (0.5, 300), (0, 800), (0, 2800)], phase


def heart():
    """Beating heart, the beat spreads from the middle layer"""
    def phase(x, y, z):
        if HEART[SIZE - 1 - z][x] != "#" or abs(y - CENTER) > 1:
            return None
        return abs(y - CENTER)
    return [(1, 90), (0.2, 160), (0.8, 90), (0.05, 300), (0.05, 460)], phase


EFFECTS = {f.__name__: f for f in (ripple, rain, helix, fireflies, heart)}


def delayed(wave, delay):
    """Steps for play(): periodic wave of (level, time_ms) fades delayed by delay ms"""
    pos = -delay % sum(time_ms for _, time_ms in wave)
    i = 0
    while pos >= wave[i][1]:
        pos -= wave[i][1]
        i += 1

    # The sequence starts inside of i-th fade and ends at the same place
    level, time_ms = wave[i]
    previous = wave[i - 1][0]
    first = previous + (level - previous) * pos / time_ms
    steps = [hold(first, 0), fade(level, time_ms - pos)]
    steps += [fade(*step) for step in wave[i + 1:] + wave[:i]]
    if pos:
        steps.append(fade(first, pos))
    return steps


def show(cube, effect):
    wave, phase = effect()
    period = sum(time_ms for _, time_ms in wave)

    cube.clear()
    for seq in range(PHASES):
        # The last call starts all sequences at once
        cube.play(seq, delayed(wave, seq * period // PHASES), commit=seq == PHASES - 1)

    for x in range(SIZE):
        for y in range(SIZE):
            for z in range(SIZE):
                p = phase(x, y, z)
                if p is not None:
                    cube.set(x, y, z, cube.seq_value(p % PHASES))


def main():
    parser = argparse.ArgumentParser(prog="python -m examples.sequences", description="LED cube animations")
    parser.add_argument("effect", nargs="?", choices=EFFECTS, help="start only this effect and exit")
    parser.add_argument("--port", default="/dev/ttyACM0")
    parser.add_argument("--time", type=float, default=10, help="seconds for each effect")
    args = parser.parse_args()

    cube = ArduinoCube(path=args.port)
    if args.effect:
        show(cube, EFFECTS[args.effect])
        return

    try:
        while True:
            for name, effect in EFFECTS.items():
                print(f"{name}: {effect.__doc__}")
                show(cube, effect)
                time.sleep(args.time)
    except KeyboardInterrupt:
        cube.clear()


if __name__ == "__main__":
    main()
