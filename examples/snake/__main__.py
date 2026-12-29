"""3D snake for the LED cube, runs in 2D in the terminal when no cube is connected"""
import argparse
import curses
import random
import time
from curses.textpad import Textbox, rectangle

import ledcube
from examples import i18n


CZECH = {
    "Playing 3D snake": "Hrajete 3D hada!",
    "Instructions": "Instrukce",
    "Control the snake with:": "K ovládání hada lze použít:",
    "   Arrows (horizontal axes) + R / F (vertical axis)": "   Šipky (horizontální osy) + R / F (vertikální osa)",
    "   ASDW   (horizontal axes) + R / F (vertical axis)": "   ASDW  (horizontální osy) + R / F (vertikální osa)",
    "The snake starts with the first direction (its head is inside of the cube)":
        "Had se rozjede po udání počátečního směru (hlava je uprostřed 3D kostky)",
    "Blinking LED is food, it makes the snake longer (and the score higher)":
        "Blikající LED znamená potravu, kterou se had prodlouží (a zvýší skóre)",
    "Press Ctrl+C to quit": "Hra se ukončí pomocí Ctrl+C",
    "Top {} players": "Top {} hráčů",
    "SCORE": "SKÓRE",
    "You crashed! Your score is {}": "Narazil jsi! Tvé skóre je {}",
    "You are in TOP {}, enter your name:": "Jsi v TOP {}, zadej svoje jméno:",
    "Press ENTER to start the game": "Pro spuštění hry stiskni ENTER",
}


class Snake:
    # Opposite directions differ only in sign
    FORWARD = 1
    BACKWARD = -1
    LEFT = 2
    RIGHT = -2
    UP = 3
    DOWN = -3

    VECTORS = {
        LEFT:     (-1,  0,  0),
        RIGHT:    ( 1,  0,  0),
        FORWARD:  ( 0,  1,  0),
        BACKWARD: ( 0, -1,  0),
        UP:       ( 0,  0,  1),
        DOWN:     ( 0,  0, -1),
    }

    # LED brightness of the snake parts
    HEAD = 1
    BODY = 0.3
    TAIL = 0.15

    # Light running through the body from head to tail: (level, time_ms)
    # Neighbouring parts are delayed by 1/16 of the whole time
    FLASHES = {
        "lightning": [(0.8, 40), (0.2, 220), (0.2, 860)],
        "wave": [(0.7, 500), (0.1, 700)],
        "off": None,
    }

    # Number of update() calls for one move
    CYCLES = 8

    def __init__(self, cube, flash="lightning"):
        self.cube = cube
        self.dim = cube.dim
        self.last_score = 0
        self.wave = self.FLASHES[flash]
        if not isinstance(cube, ledcube.ArduinoCube):
            self.wave = None    # sequences need the real cube
        self.body = self.start_flash() if self.wave else [self.BODY]
        self.reset()

    def start_flash(self):
        """Returns LED values for the body parts, used periodically"""
        count = self.cube.SEQ_COUNT
        period = sum(time_ms for _, time_ms in self.wave)
        return [self.cube.play(i, ledcube.delayed(self.wave, i * period // count), commit=i == count - 1)
                for i in range(count)]

    def reset(self):
        self.cycle = 0
        self.moves = 0
        self.dir = None
        self.dir_prev = self.FORWARD
        x = self.dim[0] // 2
        z = self.dim[2] // 2
        self.snake = [[x, 2, z], [x, 1, z], [x, 0, z]]

        self.cube.clear()
        self.generate_food()
        self.draw()

    def draw(self):
        self.cube.set(*self.snake[0], self.HEAD)
        # Each position keeps its sequence while the snake moves through it
        for i, pt in enumerate(self.snake[1:], 1):
            self.cube.set(*pt, self.body[(i - self.moves) % len(self.body)])
        if not self.wave:
            self.cube.set(*self.snake[-1], self.TAIL)

    def generate_food(self):
        """Place new food, returns False when the cube is full"""
        free = [[x, y, z]
                for x in range(self.dim[0])
                for y in range(self.dim[1])
                for z in range(self.dim[2])
                if [x, y, z] not in self.snake]
        if not free:
            return False
        self.food = random.choice(free)
        self.cube.on(*self.food)
        return True

    def set_direction(self, direction):
        if direction != -self.dir_prev:
            self.dir = direction

    def move(self):
        """Move by one position, returns False at the end of the game"""
        if self.dir is None:
            return True

        self.dir_prev = self.dir
        head = [p + v for p, v in zip(self.snake[0], self.VECTORS[self.dir])]
        if any(not 0 <= p < n for p, n in zip(head, self.dim)):
            return False
        # The tail moves away, so its position is free
        if head in self.snake[:-1]:
            return False

        self.snake.insert(0, head)
        self.moves += 1
        if head == self.food:
            if not self.generate_food():
                return False
        else:
            self.cube.off(*self.snake.pop())
        self.draw()
        return True

    @property
    def score(self):
        return (len(self.snake) - 3) * 10

    def update(self):
        """One tick of the game, returns False after crash"""
        alive = True
        if self.cycle == 0:
            self.cube.on(*self.food)
            alive = self.move()
        elif self.cycle == self.CYCLES // 2:
            self.cube.off(*self.food)
        self.cycle = (self.cycle + 1) % self.CYCLES

        if not alive:
            self.last_score = self.score
            self.reset()
        return alive


class SnakeWindow:
    KEYMAP = {
        ord('a'): Snake.LEFT,
        ord('d'): Snake.RIGHT,
        ord('w'): Snake.FORWARD,
        ord('s'): Snake.BACKWARD,
        ord('r'): Snake.UP,
        ord('f'): Snake.DOWN,

        curses.KEY_LEFT:  Snake.LEFT,
        curses.KEY_RIGHT: Snake.RIGHT,
        curses.KEY_UP:    Snake.FORWARD,
        curses.KEY_DOWN:  Snake.BACKWARD,
        curses.KEY_PPAGE: Snake.UP,
        curses.KEY_NPAGE: Snake.DOWN,
    }

    TICKS_PER_SECOND = 15
    TOP_COUNT = 5
    NAME_LENGTH = 12

    # Bottom left corner of the 2D field
    FIELD_X = 40
    FIELD_Y = 19

    def __init__(self, stdscr, cube, tr, flash):
        self.stdscr = stdscr
        self.cube = cube
        self.tr = tr
        self.simulator = not isinstance(cube, ledcube.ArduinoCube)
        self.snake = Snake(cube, flash)
        self.top = []

    def run(self):
        curses.curs_set(False)
        self.stdscr.nodelay(True)
        while True:
            self.draw()
            time.sleep(1 / self.TICKS_PER_SECOND)
            self.handle_keys()
            if not self.snake.update():
                self.on_crash(self.snake.last_score)

    def handle_keys(self):
        while (key := self.stdscr.getch()) != -1:
            if key in self.KEYMAP:
                self.snake.set_direction(self.KEYMAP[key])

    def draw(self):
        scr, tr = self.stdscr, self.tr
        scr.addstr(1, 10, tr("Playing 3D snake"))
        scr.addstr(2, 10, "~~~~~~~~~~~~~~~>")

        scr.addstr(4, 3, tr("Instructions"), curses.A_UNDERLINE)
        scr.addstr(5, 3, tr("Control the snake with:"))
        scr.addstr(6, 3, tr("   Arrows (horizontal axes) + R / F (vertical axis)"))
        scr.addstr(7, 3, tr("   ASDW   (horizontal axes) + R / F (vertical axis)"))
        scr.addstr(8, 3, tr("The snake starts with the first direction (its head is inside of the cube)"))
        scr.addstr(9, 3, tr("Blinking LED is food, it makes the snake longer (and the score higher)"))
        scr.addstr(10, 3, tr("Press Ctrl+C to quit"))

        scr.addstr(12, 3, tr("Top {} players").format(self.TOP_COUNT), curses.A_UNDERLINE)
        for i, (score, name) in enumerate(self.top):
            scr.addstr(13 + i, 3, f"{score:4d}: {name}")

        rectangle(scr, 19, 3, 21, 16)
        scr.addstr(20, 5, f"{tr('SCORE')}: {self.snake.score:4d}")

        if self.simulator:
            self.draw_field()
        scr.refresh()

    def draw_field(self):
        width, height = self.cube.dim[:2]
        left, bottom = self.FIELD_X, self.FIELD_Y
        rectangle(self.stdscr, bottom - height, left - 1, bottom + 1, left + width)
        for y in range(height):
            self.stdscr.addstr(bottom - y, left, " " * width)

        x, y, _ = self.snake.food
        self.stdscr.addstr(bottom - y, left + x, "x")
        for x, y, _ in self.snake.snake:
            self.stdscr.addstr(bottom - y, left + x, "o")

    def on_crash(self, score):
        self.stdscr.erase()
        self.stdscr.addstr(0, 0, self.tr("You crashed! Your score is {}").format(score))

        if score > 0 and (len(self.top) < self.TOP_COUNT or score > self.top[-1][0]):
            name = self.prompt(self.tr("You are in TOP {}, enter your name:").format(self.TOP_COUNT))
            self.top.append((score, name[:self.NAME_LENGTH]))
            self.top.sort(key=lambda item: item[0], reverse=True)
            del self.top[self.TOP_COUNT:]
        else:
            self.prompt(self.tr("Press ENTER to start the game"))

        self.stdscr.erase()
        curses.flushinp()

    def prompt(self, text):
        self.stdscr.addstr(1, 0, text)
        self.stdscr.refresh()

        curses.curs_set(True)
        box = Textbox(curses.newwin(1, 30, 3, 1), insert_mode=True)
        # Textbox is confirmed by Ctrl+G, translate ENTER to it
        box.edit(lambda key: 7 if key in (10, 13) else key)
        curses.curs_set(False)
        return box.gather().strip()


def main():
    parser = argparse.ArgumentParser(prog="python -m examples.snake", description="3D snake")
    parser.add_argument("--flash", choices=Snake.FLASHES, default="lightning",
                        help="light running through the body (default: %(default)s)")
    parser.add_argument("--port", default="/dev/ttyACM0")
    i18n.add_argument(parser)
    args = parser.parse_args()
    tr = i18n.translator(args.lang, CZECH)

    try:
        cube = ledcube.ArduinoCube(path=args.port)
    except OSError:
        # No cube connected, play in 2D
        cube = ledcube.Cube((5, 5, 1))

    try:
        curses.wrapper(lambda stdscr: SnakeWindow(stdscr, cube, tr, args.flash).run())
    except KeyboardInterrupt:
        pass
    finally:
        cube.clear()


if __name__ == "__main__":
    main()
