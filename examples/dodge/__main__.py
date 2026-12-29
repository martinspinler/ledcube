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
    # Falling steps with empty bottom layer between two waves
    PAUSE = 2

    # Level from which the block is used, its size (x, y, height)
    BLOCKS = [
        (1, (1, 1, 1)),
        (1, (2, 1, 1)),
        (2, (2, 2, 1)),
        (3, (1, 1, 2)),
        (3, (3, 1, 1)),
        (4, (2, 1, 2)),
        (5, (3, 2, 1)),
        (6, (2, 2, 2)),
    ]

    # Chance of a wall over the edge line where the player stays for more waves
    WALL_AFTER = 3
    WALL_CHANCE = 0.5

    def __init__(self, dim=(5, 5, 5)):
        self.dim = dim
        self.player = (dim[0] // 2, dim[1] // 2)
        self.waves = []         # [height of the bottom, {(x, y): block height}]
        self.countdown = 0      # steps to the next wave
        self.score = 0
        # Invisible runner, its position is always free so each wave can be dodged
        self.runner = self.player

        width, depth = dim[:2]
        self.edges = [
            [(x, 0) for x in range(width)],
            [(x, depth - 1) for x in range(width)],
            [(0, y) for y in range(depth)],
            [(width - 1, y) for y in range(depth)],
        ]
        self.edge_waves = [0] * len(self.edges)     # how long the player stays there

    @property
    def level(self):
        return self.score // 5 + 1

    @property
    def step_time(self):
        """Seconds for one falling step"""
        return max(0.2, 0.45 * 0.96 ** (self.level - 1))

    def obstacles(self):
        """All LEDs (x, y, z) occupied by the falling blocks"""
        return {(x, y, bottom + i)
                for bottom, blocks in self.waves
                for (x, y), height in blocks.items()
                for i in range(height) if 0 <= bottom + i < self.dim[2]}

    def is_hit(self):
        return (*self.player, 0) in self.obstacles()

    def move(self, dx, dy):
        x, y = self.player[0] + dx, self.player[1] + dy
        if 0 <= x < self.dim[0] and 0 <= y < self.dim[1]:
            self.player = (x, y)

    def step(self):
        """All obstacles fall by one layer"""
        for wave in self.waves:
            wave[0] -= 1
        if self.waves and self.waves[0][0] + max(self.waves[0][1].values()) <= 0:
            self.waves.pop(0)
            self.score += 1

        if self.countdown == 0:
            blocks = self.new_wave()
            self.waves.append([self.dim[2] - 1, blocks])
            self.countdown = max(blocks.values()) + self.PAUSE
        self.countdown -= 1

    def new_wave(self):
        wall = self.choose_wall()
        self.move_runner(wall)

        blocks = dict.fromkeys(wall, 1)
        # Always aim at the player, standing still is not a tactic
        if self.player != self.runner and self.player not in blocks:
            self.add_block(blocks, self.player)
        while len(blocks) < min(4 + self.level, self.dim[0] * self.dim[1] // 2):
            self.add_block(blocks)
        return blocks

    def choose_wall(self):
        """Edge line to be blocked, because the player moves only there"""
        wall = []
        for i, edge in enumerate(self.edges):
            self.edge_waves[i] = self.edge_waves[i] + 1 if self.player in edge else 0
            if not wall and self.edge_waves[i] >= self.WALL_AFTER and random.random() < self.WALL_CHANCE:
                self.edge_waves[i] = 0
                wall = edge
        return wall

    def move_runner(self, wall):
        x, y = self.runner
        near = [(x, y), (x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
        self.runner = random.choice([p for p in near if p not in wall and
                                     0 <= p[0] < self.dim[0] and 0 <= p[1] < self.dim[1]])

    def add_block(self, blocks, target=None):
        """Add random block out of the runner, optionally covering the target"""
        width, depth, height = random.choice([size for level, size in self.BLOCKS if level <= self.level])
        if random.random() < 0.5:
            width, depth = depth, width

        places = []
        for x0 in range(self.dim[0] - width + 1):
            for y0 in range(self.dim[1] - depth + 1):
                cells = [(x0 + x, y0 + y) for x in range(width) for y in range(depth)]
                if self.runner not in cells and (target is None or target in cells):
                    places.append(cells)
        # A big block next to the runner may not fit over the target
        for cell in random.choice(places) if places else [target]:
            blocks[cell] = max(height, blocks.get(cell, 0))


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
        self.obstacles = self.game.obstacles()
        leds = {pt: self.BRIGHTNESS[pt[2]] for pt in self.obstacles}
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
        return "#" if (x, y, z) in self.obstacles else ".", 0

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
