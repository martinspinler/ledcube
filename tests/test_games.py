"""Rules of the games without the terminal"""
import random
import unittest

from emulator import Emulator
from examples.dodge.__main__ import Dodge
from examples.snake.__main__ import Snake
from examples.tictactoe.__main__ import TicTacToe
from ledcube import ArduinoCube, Cube


class SnakeTest(unittest.TestCase):
    def test_leds_match_the_snake(self):
        for seed in range(100):
            random.seed(seed)
            cube = Cube()
            snake = Snake(cube)
            for _ in range(200):
                snake.set_direction(random.choice(list(Snake.VECTORS)))
                if not snake.move():
                    break
                expected = {tuple(pt): Snake.BODY for pt in snake.snake}
                expected[tuple(snake.snake[-1])] = Snake.TAIL
                expected[tuple(snake.snake[0])] = Snake.HEAD
                expected[tuple(snake.food)] = 1
                state = [0] * 125
                for pt, value in expected.items():
                    state[cube._index(*pt)] = value
                self.assertEqual(cube._state, state)

    def test_eating_and_crash(self):
        snake = Snake(Cube())
        snake.food = [2, 3, 2]
        snake.set_direction(Snake.BACKWARD)     # not possible to turn back
        self.assertTrue(snake.move())
        self.assertEqual(snake.score, 0)
        snake.set_direction(Snake.FORWARD)
        self.assertTrue(snake.move())
        self.assertEqual(snake.score, 10)
        snake.food = [0, 0, 0]
        self.assertTrue(snake.move())
        self.assertFalse(snake.move())

    def test_light_keeps_position_during_move(self):
        with Emulator() as emulator:
            cube = ArduinoCube(path=emulator.port)
            snake = Snake(cube, "lightning")
            cube.clear()
            snake.food = [4, 4, 4]
            snake.snake = [[x if y % 2 else 4 - x, y, 2] for y in range(4) for x in range(5)][::-1]
            snake.draw()
            before = emulator.state().leds
            snake.dir = Snake.UP
            self.assertTrue(snake.move())
            after = emulator.state().leds
            cube.serial.close()

        body = [cube._index(*pt) for pt in snake.snake[1:]]
        self.assertEqual([after[i] for i in body[1:]], [before[i] for i in body[1:]])
        for a, b in zip(body, body[1:]):
            self.assertEqual((after[b] - after[a]) % 16, 1)


class DodgeTest(unittest.TestCase):
    def test_every_wave_is_passable(self):
        """The invisible runner moves by one position and is never hit"""
        for seed in range(100):
            random.seed(seed)
            game = Dodge()
            route = []
            while game.score < 100:
                runner, new_wave = game.runner, game.countdown == 0
                game.step()
                if new_wave:
                    distance = sum(abs(a - b) for a, b in zip(runner, game.runner))
                    self.assertLessEqual(distance, 1)
                    route.append(game.runner)
                if not any(z == 0 for *_, z in game.obstacles()):
                    game.player = route[game.score]
                self.assertFalse(game.is_hit(), (seed, game.score))

    def test_standing_still_loses(self):
        for seed in range(100):
            random.seed(seed)
            game = Dodge()
            while not game.is_hit():
                game.step()
            self.assertLess(game.score, 15)

    def test_wall_on_the_edge(self):
        random.seed(1)
        game = Dodge()
        edge = {(x, 0) for x in range(5)}
        game.player = (2, 0)
        for _ in range(100):
            game.step()
            if any(edge <= set(blocks) for _, blocks in game.waves):
                return
        self.fail("No wall")


class TicTacToeTest(unittest.TestCase):
    def test_lines(self):
        lines = {frozenset(line) for line in TicTacToe().lines}
        # Axes, diagonals of faces and of the cube
        self.assertEqual(len(lines), 3 * 25 * 2 + 6 * 5 * 4 + 4 * 8)
        self.assertEqual(len(TicTacToe().lines), len(lines))

    def test_win(self):
        for line in TicTacToe().lines[::5]:
            game = TicTacToe()
            others = [pt for pt in game.points if pt not in line]
            for i in range(3):
                self.assertTrue(game.place(line[i]))
                self.assertFalse(game.place(line[i]))
                self.assertTrue(game.place(others[i * 17]))
            self.assertFalse(game.finished)
            self.assertTrue(game.place(line[3]))
            self.assertEqual(set(game.winning), set(line))
            self.assertEqual(game.player, 0)

    def test_computer_blocks_and_wins(self):
        game = TicTacToe()
        game.board = {(0, 0, 0): 0, (1, 0, 0): 0, (2, 0, 0): 0, (0, 4, 4): 1, (0, 3, 4): 1}
        game.player = 1
        self.assertEqual(game.best_move(), (3, 0, 0))
        game.board[(0, 2, 4)] = 1
        self.assertEqual(game.best_move(), (0, 1, 4))
