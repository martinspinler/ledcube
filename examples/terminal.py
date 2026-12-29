"""Common parts of the games controlled from the terminal"""
import curses

import ledcube


# Key -> movement (x, y, z)
MOVES = {
    ord('a'): (-1,  0,  0),
    ord('d'): ( 1,  0,  0),
    ord('w'): ( 0,  1,  0),
    ord('s'): ( 0, -1,  0),
    ord('r'): ( 0,  0,  1),
    ord('f'): ( 0,  0, -1),

    curses.KEY_LEFT:  (-1,  0,  0),
    curses.KEY_RIGHT: ( 1,  0,  0),
    curses.KEY_UP:    ( 0,  1,  0),
    curses.KEY_DOWN:  ( 0, -1,  0),
    curses.KEY_PPAGE: ( 0,  0,  1),
    curses.KEY_NPAGE: ( 0,  0, -1),
}

ENTER = (10, 13, curses.KEY_ENTER)


def connect(port):
    """Real cube, or a simulated one when it is not connected"""
    try:
        return ledcube.ArduinoCube(path=port)
    except OSError:
        return ledcube.Cube()


def is_real(cube):
    return isinstance(cube, ledcube.ArduinoCube)


def run(cube, game):
    """Call game(stdscr) until it ends or Ctrl+C is pressed"""
    def start(stdscr):
        curses.curs_set(False)
        stdscr.nodelay(True)
        game(stdscr)

    try:
        curses.wrapper(start)
    except KeyboardInterrupt:
        pass
    finally:
        cube.clear()


def keys(stdscr):
    """All keys pressed since the last call"""
    while (key := stdscr.getch()) != -1:
        yield key


def draw_layers(stdscr, top, left, dim, char):
    """Draw layers side by side from the bottom, char(x, y, z) returns (text, attribute)"""
    for z in range(dim[2]):
        x0 = left + z * (2 * dim[0] + 3)
        stdscr.addstr(top, x0, f"z = {z}")
        for y in range(dim[1]):
            for x in range(dim[0]):
                stdscr.addstr(top + dim[1] - y, x0 + 2 * x, *char(x, y, z))
