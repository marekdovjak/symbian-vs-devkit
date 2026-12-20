"""Tests of tools/coda/serial_link.py's framing of CODA over USB (no port needed)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "coda"))
import serial_link as L  # noqa: E402


class FramingTest(unittest.TestCase):
    def test_ping_frame(self):
        self.assertEqual(L.frame(L.PING), b"\x01\x92\x00\x02\xfc\x1f")

    def test_short_message_round_trip(self):
        decoder = L.Decoder()
        decoder.feed(L.encode(L.HELLO))
        self.assertEqual(decoder.take(), L.HELLO)
        self.assertIsNone(decoder.take())

    def test_long_message_in_chunks(self):
        message = bytes(range(256)) * 20          # 5120 bytes: 6 frames
        encoded = L.encode(message)
        self.assertEqual(encoded[4], 0xFE)
        self.assertEqual(encoded[5], 5)           # chunks still to come after the first
        decoder = L.Decoder()
        for index in range(0, len(encoded), 100):  # as the port gives it, in pieces
            self.assertIsNone(decoder.take()) if index == 0 else None
            decoder.feed(encoded[index:index + 100])
        self.assertEqual(decoder.take(), message)

    def test_noise_and_other_protocols_are_skipped(self):
        decoder = L.Decoder()
        decoder.feed(b"\x55\x55" + bytes((0x01, 0x90, 0x00, 0x01, 0x07)) + L.frame(b"pong"))
        self.assertEqual(decoder.take(), b"pong")
        self.assertEqual(decoder.skipped, 2)

    def test_addresses(self):
        self.assertTrue(L.is_serial("COM3"))
        self.assertTrue(L.is_serial("com12"))
        self.assertFalse(L.is_serial("192.168.1.174:1534"))
        self.assertFalse(L.is_serial("COMPUTER:1534"))


if __name__ == "__main__":
    unittest.main()
