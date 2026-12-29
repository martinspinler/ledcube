"""Games played in a terminal of the standard size"""
import fcntl
import os
import pty
import select
import signal
import struct
import sys
import termios
import time
import unittest

from emulator import ROOT, Emulator
from examples.dodge.__main__ import CZECH as DODGE
from examples.snake.__main__ import CZECH as SNAKE
from examples.tictactoe.__main__ import CZECH as TICTACTOE


# Food is always in front of the snake
SNAKE_SETUP = "m.random.choice = lambda free: [2, 3, 0] if [2, 3, 0] in free else [0, 0, 0]; " \
              "m.SnakeWindow.TICKS_PER_SECOND = 60; "


class Game:
    def __init__(self, name, *args, setup=""):
        code = f"import examples.{name}.__main__ as m; {setup}m.main()"
        self.output = ""
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            os.chdir(ROOT)
            os.environ["TERM"] = "xterm"
            signal.signal(signal.SIGINT, signal.default_int_handler)
            fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 80, 0, 0))
            os.execv(sys.executable, [sys.executable, "-c", code, *args])

    def send(self, keys):
        os.write(self.fd, keys)

    def wait_for(self, text, timeout=15):
        """Wait for the text in the output since the last call"""
        end = time.monotonic() + timeout
        while text not in self.output:
            if time.monotonic() > end or not self.read():
                raise AssertionError(f"{text!r} not found in {self.output[-2000:]!r}")
        self.output = self.output.split(text, 1)[1]

    def read(self):
        if select.select([self.fd], [], [], 0.1)[0]:
            try:
                self.output += os.read(self.fd, 65536).decode(errors="replace")
            except OSError:
                return False
        return True

    def quit(self):
        """Press Ctrl+C, returns exit code"""
        os.kill(self.pid, signal.SIGINT)
        while self.read():
            pass
        os.close(self.fd)
        return os.waitstatus_to_exitcode(os.waitpid(self.pid, 0)[1])


class TerminalTest(unittest.TestCase):
    def test_texts_fit(self):
        for texts in (SNAKE, DODGE, TICTACTOE):
            for english, czech in texts.items():
                self.assertLessEqual(max(len(english), len(czech)), 76)
                self.assertEqual(english.count("{"), czech.count("{"))

    def each_language(self):
        yield "en", lambda text: text
        yield "cs", lambda text: {**SNAKE, **DODGE, **TICTACTOE}[text]

    def test_snake(self):
        for lang, tr in self.each_language():
            with self.subTest(lang):
                game = Game("snake", "--port", "/dev/none", "--lang", lang, setup=SNAKE_SETUP)
                game.wait_for(tr("Playing 3D snake"))
                game.send(b"w")
                game.wait_for(tr("You are in TOP {}, enter your name:").format(5))
                game.send(b"Eva\r")
                game.wait_for("10: Eva")
                self.assertEqual(game.quit(), 0)

    def test_dodge(self):
        for lang, tr in self.each_language():
            with self.subTest(lang):
                game = Game("dodge", "--port", "/dev/none", "--lang", lang)
                game.wait_for(tr("Control: arrows or ASDW, quit Ctrl+C"))
                game.wait_for(tr("Hit! Press ENTER for a new game"), 40)
                self.assertEqual(game.quit(), 0)

    def test_tictactoe(self):
        for lang, tr in self.each_language():
            with self.subTest(lang):
                game = Game("tictactoe", "--port", "/dev/none", "--lang", lang)
                game.wait_for(tr("Player {} is on turn").format("X"))
                game.send(b"\r")
                game.wait_for("O")
                self.assertEqual(game.quit(), 0)

    def test_cube_is_dark_after_quit(self):
        for name in ("snake", "dodge", "tictactoe"):
            with self.subTest(name), Emulator() as emulator:
                game = Game(name, "--port", emulator.port, "--lang", "en")
                game.wait_for("Ctrl+C")
                self.assertTrue(any(emulator.record(0.3)[-1].leds))
                self.assertEqual(game.quit(), 0)
                self.assertFalse(any(emulator.state().leds))
