import time
from itertools import product

import serial


def hold(level, time_ms):
    """Step for ArduinoCube.play(): set brightness (0-1) and keep it"""
    return ("hold", level, time_ms)


def fade(level, time_ms):
    """Step for ArduinoCube.play(): change brightness smoothly to level (0-1)"""
    return ("fade", level, time_ms)


def delayed(wave, delay):
    """Steps for ArduinoCube.play(): periodic wave delayed by delay ms

    The wave is a list of (level, time_ms) fades. Sequences with the same wave
    and different delays make a moving light.
    """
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


class Cube:
    """Cube state in memory only, usable without hardware"""

    def __init__(self, dim=(5, 5, 5)):
        self.dim = list(dim)
        self._state = [0] * (self.dim[0] * self.dim[1] * self.dim[2])

    def _index(self, x, y, z):
        if not (0 <= x < self.dim[0] and 0 <= y < self.dim[1] and 0 <= z < self.dim[2]):
            raise IndexError(f"LED [{x}, {y}, {z}] is out of the cube")

        x = self.dim[0] - x - 1
        y = self.dim[1] - y - 1
        return x + y * self.dim[0] + z * self.dim[0] * self.dim[1]

    def _set(self, index, val):
        """Called for each changed LED"""

    def set(self, x, y, z, val):
        """Set LED value, coordinate -1 means all positions on the axis"""
        axes = [range(n) if v == -1 else (v,) for v, n in zip((x, y, z), self.dim)]
        for pt in product(*axes):
            index = self._index(*pt)
            if self._state[index] != val:
                self._set(index, val)
                self._state[index] = val

    def on(self, x, y, z):
        self.set(x, y, z, 1)

    def off(self, x, y, z):
        self.set(x, y, z, 0)

    def clear(self):
        self.off(-1, -1, -1)


class ArduinoCube(Cube):
    """Real cube connected over serial line"""

    PWM_STEPS = 112         # brightness levels in the firmware

    # Sequences run in the firmware, see README.md
    SEQ_COUNT = 16          # number of sequences
    SEQ_STEPS = 8           # steps in each sequence
    SEQ_VALUE = 0x80        # set() value of the first sequence
    SEQ_MAX_TIME = 0x3FFF   # maximal step time in ms
    SEQ_FULL = 0xE000       # sequence value for full LED brightness

    # Sequence step commands
    SEQ_GOTO = 0x00         # continue with step <value>
    SEQ_SET = 0x40          # set brightness to <value>
    SEQ_INC = 0x80          # add <value> to brightness every ms
    SEQ_DEC = 0xC0          # subtract <value> from brightness every ms

    def __init__(self, dim=(5, 5, 5), path="/dev/ttyACM0", connect_timeout=10):
        super().__init__(dim)
        self._last_code = None
        self.serial = serial.Serial(path, timeout=1)
        self._connect(connect_timeout)

    def _connect(self, timeout):
        self.serial.reset_input_buffer()
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self.serial.write(b"\x7f")
            if self.serial.in_waiting > 0 and self.serial.read() == b"\x7f":
                return
            time.sleep(0.1)

        self.serial.close()
        raise TimeoutError(f"No cube responds on {self.serial.port}")

    def _set(self, index, val):
        if 0 <= val <= 1:
            code = max(0, int(val * self.PWM_STEPS - 1))
        elif self.SEQ_VALUE <= val < self.SEQ_VALUE + self.SEQ_COUNT:
            code = self.PWM_STEPS + val - self.SEQ_VALUE
        else:
            raise ValueError("LED value must be 0-1 or a sequence from play()")

        # Firmware remembers the last value, send it only when changed
        if self._last_code != code:
            self.serial.write(bytes([0x80 + code]))
            self._last_code = code
        self.serial.write(bytes([index]))

    def play(self, seq, steps, loop=True, commit=True):
        """Upload and start sequence made of hold() and fade() steps

        With commit=False the start is postponed to the next call
        with commit=True, so more sequences can start at once.
        Returns value for set(), which assigns LED to the sequence.
        """
        self._check_seq(seq)
        # Full loop wraps around by itself, otherwise the last step is a jump
        limit = self.SEQ_STEPS if loop else self.SEQ_STEPS - 1
        if not 1 <= len(steps) <= limit:
            raise ValueError(f"Sequence must have 1-{limit} steps")
        if steps[0][0] != "hold":
            raise ValueError("The first step must be hold()")

        items = []
        current = 0
        for kind, level, time_ms in steps:
            if not 0 <= level <= 1:
                raise ValueError("Brightness must be 0-1")
            self._check_time(time_ms)
            target = round(level * self.SEQ_FULL)
            if kind == "hold":
                items.append((self.SEQ_SET, target, time_ms))
                current = target
            else:
                # Firmware changes the value (time_ms + 1) times
                change = round(abs(target - current) / (time_ms + 1))
                up = target >= current
                items.append((self.SEQ_INC if up else self.SEQ_DEC, change, time_ms))
                # Rounding can miss the target, next fade starts from real value
                current += (change if up else -change) * (time_ms + 1)
                current = min(0xFFFF, max(0, current))
        if len(items) < self.SEQ_STEPS:
            items.append((self.SEQ_GOTO, 0 if loop else len(items), 0))

        for step, item in enumerate(items):
            self.seq_item(seq, step, *item)
        self.seq_start(seq, commit=commit)
        return self.seq_value(seq)

    def seq_value(self, seq):
        """Value for set(), which assigns LED to the sequence"""
        self._check_seq(seq)
        return self.SEQ_VALUE + seq

    def seq_item(self, seq, step, cmd, value, time_ms):
        """Prepare one raw step of a sequence, it is not used until seq_start()"""
        self._check_seq(seq, step)
        self._check_time(time_ms)
        if cmd not in (self.SEQ_GOTO, self.SEQ_SET, self.SEQ_INC, self.SEQ_DEC):
            raise ValueError("Unknown sequence command")
        if not 0 <= value <= 0xFFFF:
            raise ValueError("Sequence value must be 0-0xFFFF")
        if cmd == self.SEQ_GOTO:
            self._check_seq(seq, value)

        self._command(0x7E, seq, step, value >> 8, value & 0xFF, cmd | (time_ms >> 8), time_ms & 0xFF)

    def seq_start(self, seq, step=0, commit=True):
        """Start prepared sequence from given step, see play() for commit"""
        self._check_seq(seq, step)
        self._command(0x7D, 1 if commit else 0, seq, step)

    def _command(self, code, *params):
        self.serial.write(bytes([code, *params]))
        # Skip other replies (e.g. list of started sequences)
        while True:
            reply = self.serial.read()
            if not reply:
                raise TimeoutError("Cube did not confirm the sequence command")
            if reply[0] == code:
                return

    def _check_seq(self, seq, step=0):
        if not 0 <= seq < self.SEQ_COUNT:
            raise ValueError(f"Sequence must be 0-{self.SEQ_COUNT - 1}")
        if not 0 <= step < self.SEQ_STEPS:
            raise ValueError(f"Sequence step must be 0-{self.SEQ_STEPS - 1}")

    def _check_time(self, time_ms):
        if not 0 <= time_ms <= self.SEQ_MAX_TIME:
            raise ValueError(f"Step time must be 0-{self.SEQ_MAX_TIME} ms")
