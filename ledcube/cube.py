import time
from itertools import product

import serial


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
        else:
            raise ValueError("LED value must be 0-1")

        # Firmware remembers the last value, send it only when changed
        if self._last_code != code:
            self.serial.write(bytes([0x80 + code]))
            self._last_code = code
        self.serial.write(bytes([index]))
