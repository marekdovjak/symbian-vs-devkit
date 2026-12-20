"""Tests of tools/gdb/rsp.py, the GDB remote protocol's framing."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "gdb"))
import rsp  # noqa: E402


class FramingTest(unittest.TestCase):
    def test_frame_has_checksum(self):
        self.assertEqual(rsp.frame("OK"), b"$OK#9a")

    def test_escape_round_trip(self):
        data = b"a#b$c}d*e"
        escaped = rsp.escape(data)
        self.assertNotIn(b"#", escaped)
        self.assertEqual(rsp.unescape(escaped), data)

    def test_le32(self):
        self.assertEqual(rsp.hex_le32(0x00400000), "00004000")
        self.assertEqual(rsp.parse_le32("00004000"), 0x00400000)


class ParserTest(unittest.TestCase):
    def test_packets_acks_and_interrupt(self):
        parser = rsp.Parser()
        parser.feed(b"+$qSupported#37+\x03$g#6")
        self.assertEqual(parser.take(), ("packet", "qSupported"))
        self.assertEqual(parser.take(), ("interrupt", None))
        self.assertIsNone(parser.take())          # "$g#6" is not complete
        parser.feed(b"7")
        self.assertEqual(parser.take(), ("packet", "g"))
        self.assertIsNone(parser.take())

    def test_bad_checksum(self):
        parser = rsp.Parser()
        parser.feed(b"$g#00")
        self.assertEqual(parser.take(), ("bad", None))

    def test_escaped_payload(self):
        parser = rsp.Parser()
        parser.feed(rsp.frame(b"X}#"))
        self.assertEqual(parser.take(), ("packet", "X}#"))


class ConnectionTest(unittest.TestCase):
    def test_close_lets_gdb_read_the_last_packet(self):
        import socket
        gdb, mine = socket.socketpair()
        connection = rsp.Connection(mine)
        connection.send("W00")
        gdb.sendall(b"+")                       # gdb's ack, unread by the server when it closes
        gdb.settimeout(1.0)
        connection.close(linger=0.2)
        self.assertEqual(gdb.recv(100), b"$W00#b7")
        gdb.close()


if __name__ == "__main__":
    unittest.main()
