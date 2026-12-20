"""The GDB Remote Serial Protocol's framing, for the servers of this project (coda_gdbserver, later the EKA2L1 proxy).

A packet is `$data#cc`: cc is the sum of the data's bytes modulo 256 in two hex digits. The receiver answers `+`
(received) or `-` (send it again). In the data, `#`, `$`, `}` and `*` are escaped as `}` followed by the byte XOR
0x20. A lone byte 0x03 from gdb, outside a packet, asks to stop the running program. Facts: .claude/docs/gdbserver.md.
"""

import socket

INTERRUPT = "\x03"
ESCAPED = b"#$}*"


def checksum(data: bytes) -> int:
    return sum(data) & 0xFF


def escape(data: bytes) -> bytes:
    out = bytearray()
    for byte in data:
        if byte in ESCAPED:
            out += bytes((0x7D, byte ^ 0x20))
        else:
            out.append(byte)
    return bytes(out)


def unescape(data: bytes) -> bytes:
    out = bytearray()
    index = 0
    while index < len(data):
        byte = data[index]
        if byte == 0x7D and index + 1 < len(data):
            out.append(data[index + 1] ^ 0x20)
            index += 2
        else:
            out.append(byte)
            index += 1
    return bytes(out)


def frame(data: str | bytes) -> bytes:
    if isinstance(data, str):
        data = data.encode("latin-1")
    body = escape(data)
    return b"$" + body + b"#" + f"{checksum(body):02x}".encode()


def hex_bytes(data: bytes) -> str:
    return data.hex()


def hex_le32(value: int) -> str:
    """A 32-bit register as gdb wants it from a little-endian target: its bytes, lowest first."""
    return (value & 0xFFFFFFFF).to_bytes(4, "little").hex()


def parse_le32(text: str) -> int:
    return int.from_bytes(bytes.fromhex(text), "little")


class Parser:
    """Splits what gdb sends into packets (str, unescaped), interrupts (INTERRUPT) and acks (skipped).

    Feed it bytes; take what is complete with `take()`. A packet with a wrong checksum is answered `-` by the
    connection and not returned."""

    def __init__(self):
        self.buffer = b""

    def feed(self, data: bytes):
        self.buffer += data

    def take(self):
        """Returns (kind, payload): ("packet", text), ("bad", None), ("interrupt", None), or None when nothing is
        complete yet."""
        while self.buffer:
            first = self.buffer[:1]
            if first in (b"+", b"-"):
                self.buffer = self.buffer[1:]
                continue
            if first == b"\x03":
                self.buffer = self.buffer[1:]
                return ("interrupt", None)
            if first != b"$":
                # Noise between packets: skipped up to the next packet start.
                start = self.buffer.find(b"$")
                self.buffer = b"" if start < 0 else self.buffer[start:]
                continue
            end = self.buffer.find(b"#")
            if end < 0 or len(self.buffer) < end + 3:
                return None
            body = self.buffer[1:end]
            given = self.buffer[end + 1:end + 3]
            self.buffer = self.buffer[end + 3:]
            try:
                good = int(given, 16) == checksum(body)
            except ValueError:
                good = False
            if not good:
                return ("bad", None)
            return ("packet", unescape(body).decode("latin-1"))
        return None


class Connection:
    """One gdb client on a TCP socket."""

    def __init__(self, sock: socket.socket, log=None):
        self.socket = sock
        self.parser = Parser()
        self.log = log
        self.closed = False

    def fileno(self):
        return self.socket.fileno()

    def receive(self, timeout=None):
        """The next packet or interrupt: ("packet", text) or ("interrupt", None); None at a timeout; raises EOFError
        when gdb closed the connection."""
        while True:
            item = self.parser.take()
            while item is not None and item[0] == "bad":
                self.socket.sendall(b"-")
                item = self.parser.take()
            if item is not None:
                if item[0] == "packet":
                    self.socket.sendall(b"+")
                    if self.log:
                        self.log(f"<- {item[1][:200]}")
                return item
            self.socket.settimeout(timeout)
            try:
                data = self.socket.recv(65536)
            except socket.timeout:
                return None
            except (ConnectionResetError, ConnectionAbortedError):
                data = b""      # gdb ended without closing (killed): the same as a close
            if not data:
                self.closed = True
                raise EOFError("gdb closed the connection")
            self.parser.feed(data)

    def has_buffered(self):
        return bool(self.parser.buffer)

    def send(self, data: str | bytes):
        if self.log:
            text = data if isinstance(data, str) else data.decode("latin-1")
            self.log(f"-> {text[:200]}")
        # The ack gdb sends back is skipped by the parser; a `-` (resend) is not expected on TCP.
        try:
            self.socket.sendall(frame(data))
        except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError):
            self.closed = True
            raise EOFError("gdb closed the connection")

    def close(self, linger=2.0):
        """Closes after gdb has read what was sent: on Windows a socket closed with gdb's ack still unread resets the
        connection, and gdb loses the last packet (the program's end). So: no more sending, then what gdb still
        sends is read until it closes its side or `linger` s pass."""
        try:
            if not self.closed:
                self.socket.shutdown(socket.SHUT_WR)
                self.socket.settimeout(linger)
                while self.socket.recv(4096):
                    pass
        except OSError:
            pass
        finally:
            self.socket.close()
            self.closed = True
