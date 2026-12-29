"""LED cube emulator running the real firmware on a PC (Linux, needs g++)"""
import subprocess
import tempfile
import time
from collections import namedtuple
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
BINARY = ROOT / "build" / "emulator"
SOURCES = [ROOT / "emulator" / "main.cpp", ROOT / "emulator" / "arduino.h",
           ROOT / "arduino" / "ledcube" / "ledcube.ino"]

SEQ_COUNT = 16
PWM_STEPS = 112


class State(namedtuple("State", "time sequences leds")):
    """State of the cube: time in ms, raw sequence values and raw LED values"""

    def brightness(self, index):
        """Visible brightness of the LED (0-1)"""
        value = self.leds[index]
        if value >= PWM_STEPS:
            value = self.sequences[value - PWM_STEPS] >> 9
        return min(value, PWM_STEPS) / PWM_STEPS


def build():
    if BINARY.exists() and all(BINARY.stat().st_mtime > s.stat().st_mtime for s in SOURCES):
        return
    BINARY.parent.mkdir(exist_ok=True)
    subprocess.run(["g++", "-O1", "-Wall", "-o", BINARY, SOURCES[0]], check=True)


class Emulator:
    """Running emulator, use its port for ArduinoCube(path=...)"""

    def __init__(self):
        build()
        self._log = tempfile.NamedTemporaryFile("r", prefix="ledcube-", suffix=".log")
        self._process = subprocess.Popen([BINARY, self._log.name], stdout=subprocess.PIPE, text=True)
        self.port = self._process.stdout.readline().strip()
        if not self.port:
            self.close()
            raise RuntimeError("Emulator did not start")

    def record(self, seconds):
        """List of states in the following time"""
        self._log.seek(0, 2)
        self._log.readline()    # the last line may be incomplete
        time.sleep(seconds)
        states = []
        for line in self._log.read().splitlines(True):
            if line.endswith("\n"):
                values = [int(v) for v in line.split()]
                if len(values) == 1 + SEQ_COUNT + 125:
                    states.append(State(values[0], values[1:1 + SEQ_COUNT], values[1 + SEQ_COUNT:]))
        return states

    def state(self):
        """Current state"""
        return self.record(0.05)[-1]

    def close(self):
        self._process.kill()
        self._process.wait()
        self._process.stdout.close()
        self._log.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
