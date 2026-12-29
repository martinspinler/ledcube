"""Dodge falling obstacles in the bottom layer of the cube"""
import argparse
import math
import random
import time

from examples import i18n, terminal
from ledcube import hold


CZECH = {
    "Dodge": "Vyhýbání",
    "Dodge the falling obstacles in the bottom layer, closer ones are brighter.":
        "Uhýbej ve spodní vrstvě padajícím překážkám, čím níž jsou, tím víc svítí.",
    "Control: arrows or ASDW, quit Ctrl+C": "Ovládání: šipky nebo ASDW, konec Ctrl+C",
    "Score: {:3d}   Level: {:2d}   Best: {:3d}": "Skóre: {:3d}   Úroveň: {:2d}   Rekord: {:3d}",
    "Hit! Press ENTER for a new game": "Zásah! Novou hru spustíš klávesou ENTER",
}


class Dodge:
    # Falling steps between two waves of obstacles
    GAP = 3

    def __init__(self, dim=(5, 5, 5)):
        self.dim = dim
        self.player = (dim[0] // 2, dim[1] // 2)
        self.waves = []         # [height, set of (x, y)], the lowest is the first
        self.score = 0
        self.steps = 0
        # Invisible runner, its position is always free so each wave can be dodged
        self.runner = self.player

    @property
    def level(self):
        return self.score // 5 + 1

    @property
    def step_time(self):
        """Seconds for one falling step"""
        return max(0.15, 0.45 * 0.92 ** (self.level - 1))

    def is_hit(self):
        return any(z == 0 and self.player in cells for z, cells in self.waves)

    def move(self, dx, dy):
        x, y = self.player[0] + dx, self.player[1] + dy
        if 0 <= x < self.dim[0] and 0 <= y < self.dim[1]:
            self.player = (x, y)

    def step(self):
        """All obstacles fall by one layer"""
        for wave in self.waves:
            wave[0] -= 1
        if self.waves and self.waves[0][0] < 0:
            self.waves.pop(0)
            self.score += 1

        if self.steps % self.GAP == 0:
            self.waves.append([self.dim[2] - 1, self.new_wave()])
        self.steps += 1

    def new_wave(self):
        x, y = self.runner
        near = [(x, y), (x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
        self.runner = random.choice([p for p in near if 0 <= p[0] < self.dim[0] and 0 <= p[1] < self.dim[1]])

        free = [(x, y) for x in range(self.dim[0]) for y in range(self.dim[1]) if (x, y) != self.runner]
        count = min(3 + self.level, len(free) // 2)
        cells = set(random.sample(free, count))
        # Always aim at the player, standing still is not a tactic
        if self.player != self.runner:
            cells.add(self.player)
        return cells


class DodgeWindow:
    FPS = 30

    # Obstacle brightness by height, closer is brighter
    BRIGHTNESS = [0.6, 0.4, 0.27, 0.18, 0.12]

    def __init__(self, cube, tr):
        self.cube = cube
        self.tr = tr
        self.best = 0
        self.player_value = 1
        if terminal.is_real(cube):
            self.player_value = cube.play(0, [hold(1, 100), hold(0.3, 100)])

    def __call__(self, stdscr):
        self.stdscr = stdscr
        while True:
            self.play()
            self.wait_for_enter()

    def play(self):
        self.game = Dodge(self.cube.dim)
        self.stdscr.erase()
        next_step = time.monotonic() + 1
        while True:
            for key in terminal.keys(self.stdscr):
                dx, dy, dz = terminal.MOVES.get(key, (0, 0, 0))
                if dz == 0:
                    self.game.move(dx, dy)
                if self.game.is_hit():
                    break
            if not self.game.is_hit() and time.monotonic() >= next_step:
                self.game.step()
                next_step = time.monotonic() + self.game.step_time

            self.draw()
            if self.game.is_hit():
                break
            time.sleep(1 / self.FPS)

        self.best = max(self.best, self.game.score)
        self.explode()

    def draw(self):
        leds = {(x, y, z): self.BRIGHTNESS[z] for z, cells in self.game.waves for x, y in cells}
        leds[(*self.game.player, 0)] = self.player_value
        self.show(leds)

        scr, tr = self.stdscr, self.tr
        scr.addstr(1, 3, tr("Dodge"))
        scr.addstr(3, 3, tr("Dodge the falling obstacles in the bottom layer, closer ones are brighter."))
        scr.addstr(4, 3, tr("Control: arrows or ASDW, quit Ctrl+C"))
        scr.addstr(6, 3, tr("Score: {:3d}   Level: {:2d}   Best: {:3d}").format(
            self.game.score, self.game.level, self.best))
        if not terminal.is_real(self.cube):
            terminal.draw_layers(scr, 9, 3, self.cube.dim, self.char)
        scr.refresh()

    def char(self, x, y, z):
        if z == 0 and (x, y) == self.game.player:
            return "O", 0
        if any(height == z and (x, y) in cells for height, cells in self.game.waves):
            return "#", 0
        return ".", 0

    def show(self, leds):
        for x in range(self.cube.dim[0]):
            for y in range(self.cube.dim[1]):
                for z in range(self.cube.dim[2]):
                    self.cube.set(x, y, z, leds.get((x, y, z), 0))

    def explode(self):
        """Sphere of light growing from the player"""
        center = (*self.game.player, 0)
        points = [(x, y, z) for x in range(self.cube.dim[0])
                  for y in range(self.cube.dim[1]) for z in range(self.cube.dim[2])]
        for radius in range(9):
            self.show({p: 1 for p in points if round(math.dist(p, center)) == radius})
            time.sleep(0.07)

    def wait_for_enter(self):
        self.stdscr.addstr(7, 3, self.tr("Hit! Press ENTER for a new game"))
        self.stdscr.refresh()
        # Ignore keys pressed before the end of the game
        list(terminal.keys(self.stdscr))
        while not any(key in terminal.ENTER for key in terminal.keys(self.stdscr)):
            time.sleep(1 / self.FPS)


def main():
    parser = argparse.ArgumentParser(prog="python -m examples.dodge", description="Dodge falling obstacles")
    parser.add_argument("--port", default="/dev/ttyACM0")
    i18n.add_argument(parser)
    args = parser.parse_args()
    tr = i18n.translator(args.lang, CZECH)

    cube = terminal.connect(args.port)
    terminal.run(cube, DodgeWindow(cube, tr))


if __name__ == "__main__":
    main()
