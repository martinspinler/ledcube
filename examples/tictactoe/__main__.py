"""3D tic-tac-toe, four in a row wins"""
import argparse
import curses
import random
import time
from itertools import product

from examples import i18n, terminal
from ledcube import fade, hold


CZECH = {
    "3D tic-tac-toe": "3D piškvorky",
    "{} in a row wins in any direction, even diagonally across the layers.":
        "Vyhrává {} v řadě v libovolném směru, i šikmo mezi vrstvami.",
    "Move: arrows or ASDW, up / down R / F, place ENTER, quit Ctrl+C":
        "Pohyb: šipky nebo ASDW, nahoru / dolů R / F, položit ENTER, konec Ctrl+C",
    "On the cube: X is steady, O is pulsing, cursor blinks fast":
        "Na kostce: X svítí stále, O pulzuje, kurzor rychle bliká",
    "Wins X: {}   O: {}": "Výhry X: {}   O: {}",
    "Player {} won! Press ENTER for the next game": "Vyhrál hráč {}! Další hru spustíš klávesou ENTER",
    "Draw! Press ENTER for the next game": "Remíza! Další hru spustíš klávesou ENTER",
    "Player {} is on turn": "Na tahu je hráč {}",
}


class TicTacToe:
    LENGTH = 4

    def __init__(self, dim=(5, 5, 5), player=0):
        self.dim = dim
        self.player = player    # player on turn, 0 or 1
        self.board = {}         # (x, y, z) -> player
        self.winning = None     # winning line
        self.points = list(product(*map(range, dim)))

        # All possible winning lines
        self.lines = []
        directions = [d for d in product((-1, 0, 1), repeat=3) if d > (0, 0, 0)]
        for start, direction in product(self.points, directions):
            line = [tuple(s + i * d for s, d in zip(start, direction)) for i in range(self.LENGTH)]
            if all(0 <= p < n for p, n in zip(line[-1], dim)):
                self.lines.append(line)

    @property
    def finished(self):
        return self.winning is not None or len(self.board) == len(self.points)

    def place(self, pt):
        """Place mark of the current player, returns False when it is not possible"""
        if self.finished or pt in self.board:
            return False
        self.board[pt] = self.player
        for line in self.lines:
            if pt in line and all(self.board.get(p) == self.player for p in line):
                self.winning = line
                return True
        self.player = 1 - self.player
        return True

    def best_move(self):
        """Move for the computer: prefer lines close to be finished by anyone"""
        rating = {pt: 0 for pt in self.points if pt not in self.board}
        for line in self.lines:
            marks = [self.board[p] for p in line if p in self.board]
            if len(set(marks)) > 1:
                continue    # nobody can win here
            value = 10 ** (2 * len(marks))
            if marks and marks[0] == self.player:
                value *= 5  # own win is better than defense
            for p in line:
                if p in rating:
                    rating[p] += value
        best = max(rating.values())
        return random.choice([p for p, value in rating.items() if value == best])


class TicTacToeWindow:
    MARKS = "XO"

    def __init__(self, cube, tr, computer):
        self.cube = cube
        self.tr = tr
        self.computer = computer
        self.wins = [0, 0]

        # LED values, players must be different at the first sight
        self.values = [0.25, 0.25]
        self.cursor_value = self.win_value = 1
        if terminal.is_real(cube):
            self.values[1] = cube.play(0, [hold(0.02, 0), fade(0.7, 500), fade(0.02, 500)])
            self.cursor_value = cube.play(1, [hold(1, 80), hold(0, 80)])
            self.win_value = cube.play(2, [hold(1, 250), hold(0, 250)])

    def __call__(self, stdscr):
        self.stdscr = stdscr
        first = 0
        while True:
            self.play(first)
            first = 1 - first

    def play(self, first):
        self.game = TicTacToe(self.cube.dim, first)
        self.cursor = tuple(n // 2 for n in self.cube.dim)
        self.stdscr.erase()
        while True:
            if self.computer and self.game.player == 1 and not self.game.finished:
                self.cursor = self.game.best_move()
                self.place()

            self.draw()
            for key in terminal.keys(self.stdscr):
                if key in terminal.MOVES:
                    self.move(terminal.MOVES[key])
                elif key in terminal.ENTER or key == ord(' '):
                    if self.game.finished:
                        return
                    self.place()
                    break
            time.sleep(1 / 30)

    def move(self, direction):
        pt = tuple(c + d for c, d in zip(self.cursor, direction))
        if pt in self.game.points and not self.game.finished:
            self.cursor = pt

    def place(self):
        self.game.place(self.cursor)
        if self.game.winning:
            self.wins[self.game.player] += 1

    def draw(self):
        game, tr = self.game, self.tr
        for pt in game.points:
            value = self.values[game.board[pt]] if pt in game.board else 0
            if game.winning:
                value = self.win_value if pt in game.winning else value
            elif pt == self.cursor:
                value = self.cursor_value
            self.cube.set(*pt, value)

        mark = self.MARKS[game.player]
        if game.winning:
            status = tr("Player {} won! Press ENTER for the next game").format(mark)
        elif game.finished:
            status = tr("Draw! Press ENTER for the next game")
        else:
            status = tr("Player {} is on turn").format(mark)

        scr = self.stdscr
        scr.addstr(1, 3, tr("3D tic-tac-toe"))
        scr.addstr(3, 3, tr("{} in a row wins in any direction, even diagonally across the layers.").format(game.LENGTH))
        scr.addstr(4, 3, tr("Move: arrows or ASDW, up / down R / F, place ENTER, quit Ctrl+C"))
        scr.addstr(5, 3, tr("On the cube: X is steady, O is pulsing, cursor blinks fast"))
        scr.addstr(7, 3, tr("Wins X: {}   O: {}").format(*self.wins))
        scr.move(8, 0)
        scr.clrtoeol()
        scr.addstr(8, 3, status, curses.A_BOLD)
        terminal.draw_layers(scr, 11, 3, self.cube.dim, self.char)
        scr.refresh()

    def char(self, x, y, z):
        pt = (x, y, z)
        text = self.MARKS[self.game.board[pt]] if pt in self.game.board else "."
        marked = pt in self.game.winning if self.game.winning else pt == self.cursor
        return text, curses.A_REVERSE if marked else 0


def main():
    parser = argparse.ArgumentParser(prog="python -m examples.tictactoe", description="3D tic-tac-toe")
    parser.add_argument("--computer", action="store_true", help="play against the computer")
    parser.add_argument("--port", default="/dev/ttyACM0")
    i18n.add_argument(parser)
    args = parser.parse_args()
    tr = i18n.translator(args.lang, CZECH)

    cube = terminal.connect(args.port)
    terminal.run(cube, TicTacToeWindow(cube, tr, args.computer))


if __name__ == "__main__":
    main()
