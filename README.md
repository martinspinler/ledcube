# 5×5×5 LED cube

LED cube firmware and a Python library controlling it over a serial line.

| Path | Content |
|---|---|
| `arduino/ledcube/` | firmware |
| `ledcube/` | Python library |
| `emulator/` | firmware running on a PC |
| `examples/sequences/` | animations played by the firmware |
| `examples/snake/` | 3D snake game |
| `examples/dodge/` | game with falling obstacles |
| `examples/tictactoe/` | 3D tic-tac-toe game |

## Firmware

The cube runs on Seeed Studio (Seeeduino) XIAO RP2040. The board and the core
version are defined in `arduino/ledcube/sketch.yaml`, only `arduino-cli` is needed:

```sh
arduino-cli compile arduino/ledcube                            # build only
arduino-cli compile --upload -p /dev/ttyACM0 arduino/ledcube   # build and upload
```

The first build downloads the RP2040 core (about 430 MB). Use `arduino-cli board list`
to find the real port. Quit all programs using the cube before the upload.

If the board does not appear as a port, hold the B (BOOT) button and shortly press
R (RESET). The board connects as a disk, copy the `ledcube.ino.uf2` file to it. The file
is created by `arduino-cli compile --output-dir build arduino/ledcube`.

## Examples

Run them from the repository root, so Python can find the library.
The games are in English or Czech according to the locale, `--lang en` or `--lang cs`
overrides it.

### Animations

```sh
python -m examples.sequences         # all animations in a loop, quit with Ctrl+C
python -m examples.sequences rain    # start one and exit, the cube keeps playing
```

| Animation | Description |
|---|---|
| `ripple` | spheres of light growing from the center |
| `rain` | falling drops with fading tails |
| `helix` | ribbon of light winding around the walls of the cube |
| `fireflies` | fireflies |
| `heart` | beating heart |

All of them use the same trick. 16 sequences play the same wave, each one delayed
by 1/16 of the period. The animation only decides which one belongs to each LED.

### Snake

```sh
python -m examples.snake                 # lightning runs through the body from head to tail
python -m examples.snake --flash wave    # smooth wave instead of the lightning
python -m examples.snake --flash off     # steady body
```

Without the cube it is played in 2D in the terminal (at least 80×24 characters).
The table of the best players is lost at the end of the program.

### Dodge

```sh
python -m examples.dodge
```

Dodge the obstacles falling to the bottom layer. The blocks get bigger and taller over
time and the game slowly speeds up. There is always a way through, but do not stay
at the edge for too long.
Without the cube the layers are drawn in the terminal.

### Tic-tac-toe

```sh
python -m examples.tictactoe               # two players at one keyboard
python -m examples.tictactoe --computer    # against the computer
```

Four in a row wins in any direction, even diagonally across the layers. One player
is steady, the other one is pulsing.
The layers are also drawn in the terminal, so the cube is not required.

## Emulator

Runs the real firmware on a PC, only the serial line is replaced by a pseudo terminal.
It needs Linux and `g++`. It has no display, it is meant for testing of the protocol
and programs:

```sh
python -m emulator                                # prints the port, for example /dev/pts/5
python -m examples.sequences --port /dev/pts/5    # in another terminal
```

State of the cube is available from Python:

```python
from emulator import Emulator
from ledcube import ArduinoCube

with Emulator() as emulator:
    c = ArduinoCube(path=emulator.port)
    c.set(1, 2, 3, 0.5)
    print(emulator.state().leds)
```

## Tests

The tests check the firmware, the library and the games on the emulator, they take
about half a minute:

```sh
python -m unittest
```

## Library

The only dependency is `pyserial`.

```python
from ledcube import ArduinoCube

c = ArduinoCube()      # 5×5×5 at /dev/ttyACM0, otherwise ArduinoCube(dim, path)

c.on(0, 0, 0)          # turn on one LED
c.set(1, 2, 3, 0.3)    # 30 % brightness
c.set(-1, -1, 0, 0.5)  # -1 = all positions on the axis, here the whole layer z = 0
c.clear()              # turn off the whole cube
```

- `ArduinoCube` waits until the cube responds (10 s at most, then `TimeoutError`).
  The cube turns off all LEDs at that moment.
- `Cube` has the same methods, but it only keeps the state in memory. It is useful
  for simulation without the cube.
- Brightness is 0 to 1. Coordinates out of the cube raise `IndexError`.

## Sequences

A sequence is a short brightness program played by the firmware itself. The computer
only uploads and starts it. The animation is then smooth, does not load the serial line
and continues even after the script ends.

There are 16 sequences with 8 steps each. All LEDs assigned to the same sequence have
the same brightness.

```python
from ledcube import ArduinoCube, hold, fade

c = ArduinoCube()
pulse = c.play(0, [hold(0, 0), fade(1, 800), fade(0, 800)])
c.set(2, 2, 2, pulse)          # LED driven by sequence 0
```

### `play(seq, steps, loop=True, commit=True)`

Uploads and starts sequence `seq`, returns the value for `set()`.

| Step | Meaning |
|---|---|
| `hold(level, time_ms)` | set brightness 0–1 and keep it |
| `fade(level, time_ms)` | change brightness smoothly to 0–1 |

- The first step must be `hold()`, so the initial brightness is known.
- There can be 8 steps at most, or 7 with `loop=False`.
- `loop=False` plays the steps once and keeps the last brightness.
- Step time is 0–16383 ms.
- The brightness change per 1 ms is an integer, so `fade()` slightly misses its target:
  by 1 % of full brightness at most for times up to 1 s, by about 14 % for the longest
  ones. The next `hold()` corrects it.
- With `commit=False` the start is postponed to the next call with `commit=True`.
  This way more sequences start at exactly the same time.
- A new connection turns off the LEDs, but the sequences keep running in the cube.
- Invalid range raises `ValueError`. `TimeoutError` is raised when the cube does not
  confirm a command within 1 s.
- Only `ArduinoCube` supports sequences, `Cube` does not simulate them.

### Moving light: `delayed(wave, delay)`

When more sequences play the same wave and each one is slightly delayed, the light
seems to move. `delayed()` makes steps for `play()` from a wave defined as a list of
`(brightness, time in ms)`:

```python
from ledcube import ArduinoCube, delayed

c = ArduinoCube()
wave = [(1, 100), (0, 300), (0, 600)]      # light up, fade out, wait
for i in range(5):                         # light running along one row
    c.set(i, 0, 0, c.play(i, delayed(wave, i * 100), commit=i == 4))
```

The wave can have 6 parts at most, the delay needs the remaining two steps.

### Low-level control

`play()` uses the following methods. They are needed directly only for unusual programs,
such as a jump into the middle of a sequence.

```python
c.seq_item(0, 0, c.SEQ_SET,  0x0000, 0)     # start from dark
c.seq_item(0, 1, c.SEQ_INC,  0x0040, 800)   # light up for 800 ms
c.seq_item(0, 2, c.SEQ_DEC,  0x0040, 800)   # fade out for 800 ms
c.seq_item(0, 3, c.SEQ_GOTO, 1, 0)          # repeat from step 1
c.seq_start(0)
c.set(2, 2, 2, c.seq_value(0))
```

- `seq_item(seq, step, cmd, value, time_ms)` prepares one step. It does not change
  the running sequence.
- `seq_start(seq, step=0, commit=True)` starts the prepared sequence from `step`.
- `seq_value(seq)` returns the value for `set()`.

Brightness `value` is 0–0xFFFF here. The commands are described in the
[protocol](#preparing-a-step-7e).

## Serial protocol

This is for those who want to control the cube without the library. The line runs at
115200 Bd, single bytes are sent and all bytes below are hexadecimal.

The value of a byte determines its meaning:

| Byte | Meaning | Following bytes |
|---|---|---|
| `00`–`7C` | set the LED with this number to the remembered value | – |
| `7D` | start a sequence | 3 |
| `7E` | prepare a step of a sequence | 6 |
| `7F` | begin communication | – |
| `80`–`FF` | remember value 0–127 (the byte minus `80`) | – |

### Beginning of communication

```
computer → 7F
cube     → 7F 05
```

The cube turns off all LEDs and responds with its size (5). Send `7F` repeatedly until
it responds, the cube may need a while to start. Running sequences are not stopped.

### Setting an LED

Send the value first, then the LED number. The cube does not respond.

```
A0 58           LED number 58 to brightness 20 (about 30 %)
A0 58 59 5A     the same brightness for three LEDs, the value is sent only once
80 58           turn off LED number 58
```

**Value** (decimal):

| Value | Byte sent | Meaning |
|---|---|---|
| 0 | `80` | off |
| 1–111 | `81`–`EF` | brightness, 111 is the maximum |
| 112–127 | `F0`–`FF` | LED is driven by sequence 0–15 |

**LED number** is computed from coordinates 0–4:

```
number = (4 - x) + 5 * (4 - y) + 25 * z
```

LED at x=1, y=2, z=3 has number 3 + 10 + 75 = 88, which is `58`.

### Sequences

A sequence is a program with 8 steps, which changes brightness over time. The cube has 16
of them and plays them on its own. There are three things to do:

1. prepare the steps (`7E`),
2. start the sequence (`7D`),
3. assign LEDs to it (value `F0`–`FF`, see above).

#### Preparing a step: `7E`

```
7E  sequence  step  value(2 bytes)  command+time(2 bytes)      response: 7E
```

- `sequence` is 0–15, `step` is 0–7.
- `value` is sent with the high byte first. Its meaning depends on the command.
- `command+time` is the sum of the command code and the time in ms (3FFF at most,
  which is 16383), also with the high byte first.

| Command | Code | Meaning |
|---|---|---|
| `GOTO` | `0000` | wait for the given time and continue with step number `value` |
| `SET` | `4000` | set brightness to `value` and keep it for the given time |
| `INC` | `8000` | add `value` to brightness every ms for the given time |
| `DEC` | `C000` | subtract `value` from brightness every ms for the given time |

Brightness in a sequence has a finer scale than a single LED: 0 is dark and E000 is full
brightness. `INC` and `DEC` stop at the end of the range.

Preparing does not change the sequence which is currently running.

#### Start: `7D`

```
7D  commit  sequence  step      response: 7D, then 20 + number of each started sequence
```

- `step` is the step to start from, usually 0.
- `commit` = 1 starts this sequence and all postponed ones at exactly the same time.
- `commit` = 0 only postpones the start. The cube responds with `7D` only.

#### Complete example

LED number 58 will light up for 800 ms and fade out for 800 ms in a loop (800 = `0320`):

```
7E 00 00 00 00 40 00     step 0: SET, brightness 0, time 0
7E 00 01 00 40 83 20     step 1: INC by 0040 every ms, 800 ms
7E 00 02 00 40 C3 20     step 2: DEC by 0040 every ms, 800 ms
7E 00 03 00 01 00 00     step 3: GOTO step 1
7D 01 00 00              start sequence 0 from step 0
F0 58                    LED 58 is driven by sequence 0
```

The cube confirms each step with `7E` and the start with `7D 20`.

#### Things to watch out for

- Step 7 is followed by step 0. End a shorter sequence with `GOTO`, a jump to the same
  step stops it at the last brightness.
- The start does not reset the brightness. The first step should be `SET`, otherwise
  the sequence continues from the previous value.
- `INC` and `DEC` make one more change than the given time in ms.
- An unfinished `7D` or `7E` command consumes the following bytes, even if there is `7F`
  among them.
