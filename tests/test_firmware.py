"""Raw serial protocol of the firmware"""
import re
import unittest

import serial

from emulator import ROOT, Emulator


GOTO, SET, INC, DEC = 0x0000, 0x4000, 0x8000, 0xC000


class FirmwareTest(unittest.TestCase):
    def setUp(self):
        self.emulator = Emulator()
        self.addCleanup(self.emulator.close)
        self.serial = serial.Serial(self.emulator.port, timeout=0.1)
        self.addCleanup(self.serial.close)

    def send(self, text):
        """Send hexadecimal bytes, returns the response in the same format"""
        self.serial.write(bytes.fromhex(text))
        return self.serial.read(100).hex(" ").upper()

    def item(self, seq, step, cmd, value, time_ms):
        data = bytes([0x7E, seq, step]) + value.to_bytes(2, "big") + (cmd + time_ms).to_bytes(2, "big")
        self.assertEqual(self.send(data.hex()), "7E")

    def test_init_turns_off_leds(self):
        self.send("FF 00 7C")
        self.assertEqual(sum(v > 0 for v in self.emulator.state().leds), 2)
        self.assertEqual(self.send("7F"), "7F 05")
        self.assertFalse(any(self.emulator.state().leds))

    def test_value_is_remembered(self):
        self.assertEqual(self.send("A0 58 59 5A 80 59"), "")
        self.assertEqual(self.emulator.state().leds[0x58:0x5B], [0x20, 0, 0x20])

    def test_readme_example(self):
        readme = (ROOT / "README.md").read_text()
        example = readme.split("#### Complete example")[1].split("```")[1]
        commands = re.findall(r"^((?:[0-9A-F]{2} )+) {2,}", example, re.MULTILINE)
        self.assertEqual([self.send(c) for c in commands], ["7E"] * 4 + ["7D 20", ""])

        states = self.emulator.record(1.7)
        self.assertEqual(states[-1].leds[0x58], 112)
        values = [s.sequences[0] for s in states]
        self.assertGreater(max(values), 0xC000)
        self.assertLess(min(values), 0x0200)

    def test_all_sequences_are_independent(self):
        for seq in range(16):
            self.item(seq, 0, SET, 0x100 * (seq + 1), 10)
        for seq in range(15):
            self.assertEqual(self.send(f"7D 00 {seq:02X} 00"), "7D")
        self.assertFalse(any(self.emulator.state().sequences))
        started = " ".join(f"{0x20 + seq:02X}" for seq in range(16))
        self.assertEqual(self.send("7D 01 0F 00"), "7D " + started)
        self.assertEqual(self.emulator.state().sequences, [0x100 * (seq + 1) for seq in range(16)])

    def test_brightness_stops_at_the_limits(self):
        for seq, cmd, first in ((0, INC, 0xF000), (1, DEC, 0x1000)):
            self.item(seq, 0, SET, first, 1)
            self.item(seq, 1, cmd, 0x0300, 50)
            self.item(seq, 2, GOTO, 2, 0)
            self.send(f"7D 01 {seq:02X} 00")
        self.assertEqual(self.emulator.state().sequences[:2], [0xFFFF, 0])
