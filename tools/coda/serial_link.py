"""CODA over USB: the phone's serial port (Windows), with the socket methods coda.py uses.

In PC Suite mode a Symbian phone gives Windows (with Nokia's USB drivers) a serial port, "Nokia ... USB Serial Port
(COMn)"; CODA set to USB talks TCF on it in frames: 0x01, the protocol 0x92, the length (2 bytes, big-endian), then
the message. A message over 1022 bytes goes in chunks of 1 KB: the first starts 0xfe, the others 0x00, each with the
number of chunks still to come. The client starts with a ping (0xfc 0x1f), the phone answers with a pong (0xfc 0xf1
and its version), the client then says Locator Hello. Facts: Qt Creator 2.4.1's codadevice.cpp (LGPL, reference
only); .claude/docs/coda.md "Over USB".

The TCP transport ends each message with 03 01; this link takes and gives messages in that form, so coda.py's own
parsing is the same on both.
"""

import ctypes
import socket
import time
from ctypes import wintypes

END = b"\x03\x01"
PROTOCOL = 0x92
CHUNK = 0x400 - 2          # the payload of one frame of a long message (the USB router's 1 KB less the chunk header)
PING = b"\xfc\x1f"
PONG = b"\xfc\xf1"
HELLO = b'E\x00Locator\x00Hello\x00["Locator"]\x00'

GENERIC_READ, GENERIC_WRITE, OPEN_EXISTING = 0x80000000, 0x40000000, 3
SETDTR = 5
MAXDWORD = 0xFFFFFFFF
INVALID_HANDLE = ctypes.c_void_p(-1).value


class COMMTIMEOUTS(ctypes.Structure):
    _fields_ = [("ReadIntervalTimeout", wintypes.DWORD), ("ReadTotalTimeoutMultiplier", wintypes.DWORD),
                ("ReadTotalTimeoutConstant", wintypes.DWORD), ("WriteTotalTimeoutMultiplier", wintypes.DWORD),
                ("WriteTotalTimeoutConstant", wintypes.DWORD)]


def is_serial(address):
    return address.upper().startswith("COM") and address[3:].isdigit()


def frame(payload):
    return bytes((0x01, PROTOCOL)) + len(payload).to_bytes(2, "big") + payload


def encode(message):
    """A message as the frames that carry it."""
    if len(message) < CHUNK:
        return frame(message)
    pieces = [message[start:start + CHUNK] for start in range(0, len(message), CHUNK)]
    out = b""
    for index, piece in enumerate(pieces):
        out += frame(bytes((0xFE if index == 0 else 0x00, len(pieces) - 1 - index)) + piece)
    return out


class Decoder:
    """Takes the bytes read from the port; gives whole messages (chunks joined)."""

    def __init__(self):
        self.buffer = b""
        self.long = None
        self.skipped = 0

    def feed(self, data):
        self.buffer += data

    def take(self):
        while len(self.buffer) >= 4:
            if self.buffer[0] != 0x01 or not 0x90 <= self.buffer[1] <= 0x95:
                # Not a frame's start: skipped up to the next 0x01.
                start = self.buffer.find(b"\x01", 1)
                self.skipped += len(self.buffer) if start < 0 else start
                self.buffer = b"" if start < 0 else self.buffer[start:]
                continue
            length = int.from_bytes(self.buffer[2:4], "big")
            if len(self.buffer) < 4 + length:
                return None
            protocol, payload = self.buffer[1], self.buffer[4:4 + length]
            self.buffer = self.buffer[4 + length:]
            if protocol != PROTOCOL or not payload:
                continue                      # another protocol on the same port: not CODA's
            if len(payload) > 2 and payload[0] == 0xFE:
                self.long = payload[2:]
                if payload[1] == 0:
                    message, self.long = self.long, None
                    return message
                continue
            if len(payload) > 2 and payload[0] == 0x00 and self.long is not None:
                self.long += payload[2:]
                if payload[1] == 0:
                    message, self.long = self.long, None
                    return message
                continue
            return payload
        return None


class SerialLink:
    """A Windows serial port with the socket methods coda.Coda uses: sendall, recv, settimeout, close."""

    def __init__(self, port, timeout=20.0):
        self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self.kernel.CreateFileW.restype = wintypes.HANDLE
        self.kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                                            wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        self.kernel.ReadFile.argtypes = [wintypes.HANDLE, wintypes.LPVOID, wintypes.DWORD,
                                         ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID]
        self.kernel.WriteFile.argtypes = [wintypes.HANDLE, wintypes.LPCVOID, wintypes.DWORD,
                                          ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID]
        self.kernel.SetCommTimeouts.argtypes = [wintypes.HANDLE, ctypes.POINTER(COMMTIMEOUTS)]
        self.kernel.EscapeCommFunction.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        self.kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        self.handle = self.kernel.CreateFileW("\\\\.\\" + port.upper(), GENERIC_READ | GENERIC_WRITE, 0, None,
                                              OPEN_EXISTING, 0, None)
        if self.handle in (None, INVALID_HANDLE):
            error = ctypes.get_last_error()
            raise OSError(error, f"{port}: cannot open the port ({ctypes.FormatError(error).strip()})")
        self.kernel.EscapeCommFunction(self.handle, SETDTR)
        self.decoder = Decoder()
        self.timeout = None
        self.version = None
        self.settimeout(timeout)
        try:
            self.greet(timeout)
        except BaseException:
            self.close()
            raise

    def greet(self, timeout):
        """The ping, the phone's pong (its version), then the client's Locator Hello."""
        self.write(frame(PING))
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            message = self.read_message(deadline)
            if message is not None and message.startswith(PONG):
                self.version = message[len(PONG):].decode("latin-1", "replace").strip("\x00")
                self.write(encode(HELLO))
                return
        raise socket.timeout(f"no answer to the ping on the serial port: is CODA set to USB?")

    def settimeout(self, timeout):
        self.timeout = timeout

    def set_read_wait(self, seconds):
        """ReadFile returns as soon as a byte is there, or after `seconds` with none."""
        milliseconds = max(1, min(int(seconds * 1000), 0xFFFFFFFE))
        timeouts = COMMTIMEOUTS(MAXDWORD, MAXDWORD, milliseconds, 0, 5000)
        if not self.kernel.SetCommTimeouts(self.handle, ctypes.byref(timeouts)):
            raise OSError(ctypes.get_last_error(), "SetCommTimeouts failed")

    def read_some(self, seconds):
        self.set_read_wait(seconds)
        buffer = ctypes.create_string_buffer(65536)
        count = wintypes.DWORD(0)
        if not self.kernel.ReadFile(self.handle, buffer, len(buffer), ctypes.byref(count), None):
            raise OSError(ctypes.get_last_error(), "reading the serial port failed (the phone unplugged?)")
        return buffer.raw[:count.value]

    def read_message(self, deadline):
        while True:
            message = self.decoder.take()
            if message is not None:
                return message
            left = None if deadline is None else deadline - time.monotonic()
            if left is not None and left <= 0:
                return None
            self.decoder.feed(self.read_some(1.0 if left is None else min(left, 1.0)))

    def write(self, data):
        written = wintypes.DWORD(0)
        if not self.kernel.WriteFile(self.handle, data, len(data), ctypes.byref(written), None) or \
                written.value != len(data):
            raise OSError(ctypes.get_last_error(), "writing the serial port failed")

    # The socket methods coda.Coda uses.
    def sendall(self, data):
        if data.endswith(END):
            data = data[:-len(END)]
        self.write(encode(data))

    def recv(self, size):
        """One whole message with 03 01 after it (as over TCP); socket.timeout when none came in time."""
        deadline = None if self.timeout is None else time.monotonic() + self.timeout
        message = self.read_message(deadline)
        if message is None:
            raise socket.timeout("timed out")
        return message + END

    def fileno(self):
        raise OSError("a serial port cannot be waited on with select")

    def close(self):
        if self.handle not in (None, INVALID_HANDLE):
            self.kernel.CloseHandle(self.handle)
            self.handle = None
