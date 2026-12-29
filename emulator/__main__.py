"""Run the emulator until Ctrl+C"""
import subprocess

from emulator import BINARY, build


build()
print("Emulated cube is connected to this port, use it as --port:", flush=True)
try:
    subprocess.run([BINARY])
except KeyboardInterrupt:
    pass
