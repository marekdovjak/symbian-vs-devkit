#!/usr/bin/env python3
r"""coda-gdbserver: a GDB remote server that debugs a program on a Symbian phone through CODA (TCF over WLAN).

    python -I tools/coda/coda_gdbserver.py HOST:PORT PROGRAM.exe [ARG ...] [--install PACKAGE.sisx]
                                           [--listen ADDRESS:PORT] [-v]

It connects to CODA at HOST:PORT, installs PACKAGE.sisx when it changed since its last install on that phone from this
PC (a stamp PACKAGE.sisx.installed next to it: each phone's address with the SHA-256 it got), starts PROGRAM.exe under
CODA's debugger, waits
until the program's own code is loaded, then waits for one gdb on --listen (default 127.0.0.1:2222):

    arm-none-eabi-gdb PROGRAM.elf -ex "set remotetimeout 30" -ex "target remote localhost:2222"

gdb learns where the program's code runs from qOffsets (TextSeg/DataSeg), so its symbols need no add-symbol-file.
It reads and writes registers and memory, sets breakpoints (Z0), steps by instruction (CODA's step into), continues,
interrupts (Ctrl+C), lists the program's threads; the program's RDebug lines go to gdb's console. The session ends
with the program's end, with gdb's kill (the program is ended) or detach (the program runs on). -v prints every
packet. Its lines go to stdout; "waiting for gdb" tells an IDE (MIEngine's serverStarted) that gdb may connect.
Facts: .claude/docs/gdbserver.md.
"""

import base64
import hashlib
import json
import os
import select
import socket
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "gdb"))
import coda as C  # noqa: E402
import rsp  # noqa: E402

# Where symbian_add_exe links an EXE (cmake/Symbian.cmake: -Ttext 0x8000 -Tdata 0x400000).
TEXT_LINK = 0x8000
DATA_LINK = 0x400000

# gdb's register numbers in the target description below: r0-r12, sp, lr, pc, cpsr.
REGISTERS = ["R0", "R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8", "R9", "R10", "R11", "R12", "SP", "LR", "PC", "CPSR"]
PC, CPSR = 15, 16

TARGET_XML = """<?xml version="1.0"?>
<!DOCTYPE target SYSTEM "gdb-target.dtd">
<target version="1.0">
<architecture>arm</architecture>
<feature name="org.gnu.gdb.arm.core">
""" + "".join(f'<reg name="r{index}" bitsize="32" type="uint32"/>\n' for index in range(13)) + """\
<reg name="sp" bitsize="32" type="data_ptr"/>
<reg name="lr" bitsize="32"/>
<reg name="pc" bitsize="32" type="code_ptr"/>
<reg name="cpsr" bitsize="32"/>
</feature>
</target>
"""

SIGINT, SIGILL, SIGTRAP, SIGABRT, SIGSEGV = 2, 4, 5, 6, 11

# CODA's RunControl resume modes (.claude/docs/coda.md "Running and stepping on the 808").
RESUME, STEP_OVER, STEP_INTO = 0, 1, 2

# The system's code (ROM, the kernel) starts here: no breakpoint of the server's own is put there.
SYSTEM_CODE = 0x80000000


def sign_extend(value, bits):
    return value - (1 << bits) if value & (1 << (bits - 1)) else value


def step_breakpoints(pc, thumb, code, registers, read_word):
    """Where a single step of a call or a return may end, as [(address, kind)] (kind 2 Thumb, 4 ARM), or None when
    the instruction is none of these and CODA's own single step does it.

    CODA's step of an instruction that changes the processor's mode (BLX into an import stub in ARM code) froze the
    E7 (.claude/docs/gdbserver.md "Stepping"): such instructions are run to a breakpoint instead, at the call's or
    return's target and at the next instruction (a conditional ARM call may not be taken). No breakpoint goes into
    the system's code: a target there is left out (the program then stops at the next instruction after the call;
    for a jump into the system, an import stub's `ldr pc`, at the return address in lr; for a return into the system
    at the next breakpoint)."""
    points = []

    def at(address, next_address, next_kind, back_by_lr=False):
        if address & 1:
            target = (address & ~1, 2)
        else:
            target = (address & ~3, 4)
        if target[0] < SYSTEM_CODE:
            points.append(target)
        elif back_by_lr and registers[14] < SYSTEM_CODE:
            points.append((registers[14] & ~1, 2) if registers[14] & 1 else (registers[14] & ~3, 4))
        if next_address is not None:
            points.append((next_address, next_kind))
        return points

    if thumb:
        first = int.from_bytes(code[0:2], "little")
        second = int.from_bytes(code[2:4], "little") if len(code) >= 4 else 0
        if first & 0xF800 == 0xF000 and second & 0xE800 == 0xE800:
            # BL / BLX with an immediate: two halfwords (ARMv5T).
            offset = sign_extend(((first & 0x7FF) << 12) | ((second & 0x7FF) << 1), 23)
            target = pc + 4 + offset
            if second & 0xF800 == 0xE800:      # BLX: into ARM code
                return at(target & ~3, pc + 4, 2)
            return at(target | 1, pc + 4, 2)
        if first & 0xFF87 == 0x4780:           # BLX register
            return at(registers[(first >> 3) & 0xF], pc + 2, 2)
        if first & 0xFF87 == 0x4700:           # BX register (a return or a jump)
            return at(registers[(first >> 3) & 0xF], None, 2)
        if first & 0xFF00 == 0xBD00:           # POP {..., pc}
            count = bin(first & 0xFF).count("1")
            return at(read_word(registers[13] + 4 * count), None, 2)
        return None
    word = int.from_bytes(code[0:4], "little")
    condition = word >> 28
    if word & 0xFE000000 == 0xFA000000:        # BLX with an immediate: into Thumb code
        target = pc + 8 + (sign_extend(word & 0xFFFFFF, 24) << 2) + ((word >> 23) & 2)
        return at(target | 1, pc + 4, 4)
    if condition != 0xF and word & 0x0F000000 == 0x0B000000:     # BL
        target = pc + 8 + (sign_extend(word & 0xFFFFFF, 24) << 2)
        return at(target & ~3, pc + 4, 4)
    if condition != 0xF and word & 0x0FFFFFF0 == 0x012FFF30:     # BLX register
        return at(registers[word & 0xF], pc + 4, 4)
    if condition != 0xF and word & 0x0FFFFFF0 == 0x012FFF10:     # BX register
        return at(registers[word & 0xF], pc + 4 if condition != 0xE else None, 4)
    if condition == 0xE and word & 0x0F7FF000 == 0x051FF000:     # LDR pc, [pc, #+-imm]: an import stub
        offset = word & 0xFFF
        address = pc + 8 + (offset if word & 0x00800000 else -offset)
        return at(read_word(address), None, 4, back_by_lr=True)
    return None


class Target:
    """The program on the phone, through CODA. Registers come and go as big-endian bytes."""

    def __init__(self, coda, executable, log=lambda line: None):
        self.coda = coda
        self.executable = executable
        self.log = log
        self.process = None
        self.code_base = None
        self.data_base = None
        self.threads = []            # CODA thread contexts, in the order they were added
        self.register_ids = {}       # thread -> CODA register ids in REGISTERS' order
        self.breakpoints = {}        # (address, kind) -> CODA breakpoint id
        self.counter = 0

    # The start.
    def start(self, arguments, timeout=60.0):
        """Starts the program under the debugger; returns the thread stopped where the program's code was loaded."""
        C.check(self.coda.command("Logging", "addListener", "ProgramOutputConsoleLogger"), "the log listener")
        values = C.check(self.coda.command("Processes", "start", "", self.executable, list(arguments), [], True),
                         f"start {self.executable} for debugging")
        self.process = values[1]["ID"]
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            event = self.next_event(1.0)
            if event is None:
                continue
            kind, data = event
            if kind == "suspended" and data["reason"] == "Shared Library":
                info = data["info"]
                if str(info.get("Name", "")).lower() == self.executable.lower():
                    self.code_base = info.get("CodeAddress") or 0
                    self.data_base = info.get("DataAddress") or 0
                    return data["thread"]
                self.resume(data["thread"])
            elif kind == "exited":
                raise C.CodaError(f"{self.executable} ended before its code was loaded")
        raise C.CodaError(f"{self.executable}: its code was not loaded in {timeout} s")

    # Events.
    def has_pending(self):
        return bool(self.coda.events) or C.END in self.coda.buffer

    def fileno(self):
        return self.coda.socket.fileno()

    def next_event(self, wait):
        """The next event of this program, translated: ("suspended", {thread, pc, reason, info}), ("log", text),
        ("os_exit", {kind, category, reason}), ("exited", code), ("other", None); None when none came in `wait` s."""
        coda = self.coda
        if coda.events:
            service, name, values = coda.events.pop(0)
        else:
            coda.socket.settimeout(wait)
            try:
                message = coda.receive()
            except socket.timeout:
                return None
            finally:
                coda.socket.settimeout(coda.timeout)
            if message[:1] != b"E":
                return ("other", None)
            service, name, values = coda.handle_event(message)
            coda.events.remove((service, name, values))
        return self.translate(service, name, values)

    def translate(self, service, name, values):
        mine = lambda context: str(context) == self.process or str(context).startswith(f"{self.process}.")  # noqa: E731
        if service == "Logging" and name == "writeln" and len(values) > 1:
            return ("log", str(values[1]))
        if service == "RunControl" and name == "contextAdded" and values:
            for context in values[0] or []:
                identifier = str(context.get("ID", ""))
                if context.get("ParentID") == self.process and identifier not in self.threads:
                    self.threads.append(identifier)
            return ("other", None)
        if service == "RunControl" and name == "contextRemoved" and values:
            for identifier in values[0] or []:
                if identifier in self.threads:
                    self.threads.remove(identifier)
                self.register_ids.pop(identifier, None)
            return ("other", None)
        if service == "RunControl" and name == "contextSuspended" and values and mine(values[0]):
            thread = str(values[0])
            if thread == self.process:
                thread = self.threads[0] if self.threads else thread
            elif thread not in self.threads:
                self.threads.append(thread)
            return ("suspended", {
                "thread": thread,
                "pc": (values[1] if len(values) > 1 and isinstance(values[1], int) else 0) & 0xFFFFFFFF,
                "reason": values[2] if len(values) > 2 else "",
                "info": values[3] if len(values) > 3 and isinstance(values[3], dict) else {},
            })
        if service == "SymbianOSData" and name == "processExited" and values and values[0] == self.process:
            kind, category, reason = (list(values[1:4]) + ["", "", ""])[:3]
            return ("os_exit", {"kind": kind, "category": category, "reason": reason})
        if service == "Processes" and name == "exited" and values and values[0] == self.process:
            return ("exited", values[1] if len(values) > 1 and isinstance(values[1], int) else 0)
        return ("other", None)

    # Run control.
    def resume(self, thread):
        C.check(self.coda.command("RunControl", "resume", thread, RESUME, 1), f"resume {thread}")

    def step(self, thread):
        C.check(self.coda.command("RunControl", "resume", thread, STEP_INTO, 1), f"step {thread}")

    def suspend(self):
        C.check(self.coda.command("RunControl", "suspend", self.process), f"suspend {self.process}")

    def terminate(self):
        C.check(self.coda.command("Processes", "terminate", self.process), f"terminate {self.process}")

    # Registers.
    def ids(self, thread):
        if thread not in self.register_ids:
            groups = C.check(self.coda.command("Registers", "getChildren", thread), "registers")[1] or []
            if not groups:
                raise C.CodaError(f"{thread}: no registers")
            children = C.check(self.coda.command("Registers", "getChildren", groups[0]), "registers")[1] or []
            by_name = {child.rsplit(".r", 1)[-1].upper(): child for child in children}
            missing = [name for name in REGISTERS if name not in by_name]
            if missing:
                raise C.CodaError(f"{thread}: CODA has no register {', '.join(missing)}")
            self.register_ids[thread] = [by_name[name] for name in REGISTERS]
        return self.register_ids[thread]

    def read_registers(self, thread):
        ids = self.ids(thread)
        values = self.coda.command("Registers", "getm", [[register, 0, 4] for register in ids])
        if values and values[0] is None and len(values) > 1 and values[1]:
            raw = base64.b64decode(values[1])
            if len(raw) == 4 * len(ids):
                return [int.from_bytes(raw[index:index + 4], "big") for index in range(0, len(raw), 4)]
        raise C.CodaError(f"{thread}: registers not read ({values})")

    def write_register(self, thread, index, value):
        raw = (value & 0xFFFFFFFF).to_bytes(4, "big")
        C.check(self.coda.command("Registers", "set", self.ids(thread)[index], base64.b64encode(raw).decode()),
                f"write {REGISTERS[index]}")

    # Memory.
    def read_memory(self, address, size):
        """Up to `size` bytes from `address`, until the first piece that cannot be read."""
        data = b""
        while len(data) < size:
            piece = min(256, size - len(data))
            values = self.coda.command("Memory", "get", self.process, address + len(data), 1, piece, 0)
            if not values or values[1] is not None or not values[0]:
                break
            chunk = base64.b64decode(values[0])
            data += chunk
            if len(chunk) < piece:
                break
        return data

    def write_memory(self, address, data):
        values = self.coda.command("Memory", "set", self.process, address, 1, len(data), 0,
                                   base64.b64encode(data).decode())
        if not values or values[0] is not None:
            raise C.CodaError(f"write 0x{address:08x}: {values}")

    # Breakpoints.
    def add_breakpoint(self, address, kind):
        self.counter += 1
        identifier = f"svd{self.counter}"
        # A Thumb breakpoint (kind 2 or 3) is set at its address with the lowest bit on.
        location = address | 1 if kind in (2, 3) else address
        C.check(self.coda.command("Breakpoints", "add", {"ID": identifier, "Enabled": True, "Location": str(location),
                                                         "ContextIds": [self.process]}),
                f"break 0x{address:08x}")
        self.breakpoints[(address, kind)] = identifier

    def remove_breakpoint(self, address, kind):
        identifier = self.breakpoints.pop((address, kind), None)
        if identifier is not None:
            C.check(self.coda.command("Breakpoints", "remove", [identifier]), f"remove 0x{address:08x}")

    def remove_all_breakpoints(self):
        for key in list(self.breakpoints):
            self.remove_breakpoint(*key)

    def add_temporary(self, address, kind):
        """A breakpoint of the server's own (a step); returns its CODA id."""
        self.counter += 1
        identifier = f"svdstep{self.counter}"
        location = address | 1 if kind in (2, 3) else address
        C.check(self.coda.command("Breakpoints", "add", {"ID": identifier, "Enabled": True, "Location": str(location),
                                                         "ContextIds": [self.process]}),
                f"step break 0x{address:08x}")
        return identifier

    def remove_temporary(self, identifiers):
        if identifiers:
            C.check(self.coda.command("Breakpoints", "remove", list(identifiers)), "remove the step's breakpoints")


def thread_number(context):
    """gdb's thread id for a CODA thread context ("p937.t938" -> 938)."""
    tail = str(context).rsplit(".t", 1)[-1]
    return int(tail) if tail.isdigit() else 1


class Server:
    """Answers one gdb's packets for one program. `target` has Target's methods (a fake one in the tests)."""

    def __init__(self, target, connection, out=lambda line: print(line, file=sys.stderr)):
        self.target = target
        self.connection = connection
        self.out = out
        self.thread = None           # the thread that stopped last (gdb's current one unless Hg says otherwise)
        self.g_thread = None
        self.registers = {}          # thread -> REGISTERS' values, read once per stop
        self.stop_reply = None
        self.logs = []               # RDebug lines met while the program was stopped
        self.panic = None
        self.fault = False           # the last stop was a CPU exception: running on would only repeat it
        self.interrupting = False
        self.finished = False

    # The first stop.
    def stopped_at_start(self, thread):
        self.stop(thread, SIGTRAP)

    def stop(self, thread, signal):
        self.thread = thread
        self.g_thread = thread
        self.registers = {}
        reply = f"T{signal:02x}"
        try:
            values = self.regs(thread)
            reply += f"{PC:02x}:{rsp.hex_le32(values[PC])};{CPSR:02x}:{rsp.hex_le32(values[CPSR])};"
        except C.CodaError as error:
            self.out(f"warning: {error}")
        reply += f"thread:{thread_number(thread):x};"
        self.stop_reply = reply

    def regs(self, thread):
        if thread not in self.registers:
            self.registers[thread] = self.target.read_registers(thread)
        return self.registers[thread]

    def context(self, number):
        """The CODA thread for gdb's thread id (0 or -1: the current one)."""
        if number in (0, -1):
            return self.thread
        for context in self.target.threads:
            if thread_number(context) == number:
                return context
        return None

    # The session.
    def serve(self):
        """Answers gdb until the session ends; gdb gone without a kill or detach leaves the program to main()'s kill."""
        try:
            while not self.finished:
                item = self.connection.receive(None)
                if item is None or item[0] == "interrupt":
                    continue
                reply = self.handle(item[1])
                if reply is not None:
                    self.connection.send(reply)
        except EOFError:
            self.out("gdb closed the connection")

    def handle(self, packet):
        """The reply to one packet, or None when the packet has none (k) or the reply came already (c, s)."""
        try:
            return self.dispatch(packet)
        except C.CodaError as error:
            self.out(f"error: {packet[:40]}: {error}")
            return "E01"

    def dispatch(self, packet):
        command = packet[:1]
        if packet.startswith("qSupported"):
            return "PacketSize=4000;qXfer:features:read+"
        if packet.startswith("qXfer:features:read:target.xml:"):
            offset, length = (int(part, 16) for part in packet.rsplit(":", 1)[1].split(","))
            chunk = TARGET_XML[offset:offset + length]
            return ("l" if offset + length >= len(TARGET_XML) else "m") + chunk
        if packet == "qOffsets":
            reply = f"TextSeg={self.target.code_base:x}"
            if self.target.data_base:
                reply += f";DataSeg={self.target.data_base:x}"
            return reply
        if packet == "qAttached":
            return "1"
        if packet == "qC":
            return f"QC{thread_number(self.thread):x}"
        if packet == "qfThreadInfo":
            threads = self.target.threads or [self.thread]
            return "m" + ",".join(f"{thread_number(context):x}" for context in threads)
        if packet == "qsThreadInfo":
            return "l"
        if packet.startswith("qThreadExtraInfo,"):
            return b"".hex()
        if command == "?":
            return self.stop_reply
        if command == "H":
            number = int(packet[2:], 16) if packet[2:] not in ("", "-1") else -1
            context = self.context(number)
            if context is None:
                return "E01"
            if packet[1] == "g":
                self.g_thread = context
            return "OK"
        if command == "T":
            return "OK" if self.context(int(packet[1:], 16)) else "E01"
        if command == "g":
            return "".join(rsp.hex_le32(value) for value in self.regs(self.g_thread))
        if command == "p":
            index = int(packet[1:], 16)
            if index >= len(REGISTERS):
                return "E01"
            return rsp.hex_le32(self.regs(self.g_thread)[index])
        if command == "P":
            number, value = packet[1:].split("=")
            index = int(number, 16)
            if index >= len(REGISTERS):
                return "E01"
            self.write_register(index, rsp.parse_le32(value))
            return "OK"
        if command == "G":
            data = packet[1:]
            for index in range(min(len(REGISTERS), len(data) // 8)):
                value = rsp.parse_le32(data[8 * index:8 * index + 8])
                if value != self.regs(self.g_thread)[index]:
                    self.write_register(index, value)
            return "OK"
        if command == "m":
            address, length = (int(part, 16) for part in packet[1:].split(","))
            data = self.target.read_memory(address, length)
            return data.hex() if data else "E01"
        if command == "M":
            where, data = packet[1:].split(":", 1)
            address, length = (int(part, 16) for part in where.split(","))
            self.target.write_memory(address, bytes.fromhex(data)[:length])
            return "OK"
        if command in ("Z", "z"):
            kind_of_point, address, kind = packet[1:].split(";")[0].split(",")
            if kind_of_point != "0":
                return ""    # hardware breakpoints and watchpoints: not offered
            if command == "Z":
                self.target.add_breakpoint(int(address, 16), int(kind, 16))
            else:
                self.target.remove_breakpoint(int(address, 16), int(kind, 16))
            return "OK"
        if command in ("c", "C") and (len(packet) == 1 or command == "C"):
            # C<signal>: continue with a signal; Symbian has none to deliver, so the same as c.
            return self.run(step=False)
        if command in ("s", "S") and (len(packet) == 1 or command == "S"):
            return self.run(step=True)
        if command == "k":
            self.kill()
            return None
        if command == "D":
            self.detach()
            return "OK"
        return ""

    def write_register(self, index, value):
        self.target.write_register(self.g_thread, index, value)
        self.registers.pop(self.g_thread, None)

    # Running.
    def run(self, step):
        thread = self.thread
        if self.fault and not step:
            # Resuming after a CPU exception runs the faulting instruction again; without a debugger the system
            # would end the thread. So the program is ended, as killed by the signal.
            for line in self.logs + ["the program is ended after its CPU exception"]:
                self.console(line)
            self.logs = []
            self.kill()
            return f"X{SIGSEGV:02x}"
        points = self.step_points(thread) if step else None
        self.registers = {}
        temporary = []
        try:
            if points is not None:
                # A call or a return: run to breakpoints at where it may go (step_breakpoints).
                for address, kind in dict.fromkeys(points):
                    temporary.append(self.target.add_temporary(address, kind))
                self.out(f"step by breakpoints: {', '.join(f'0x{address:08x}' for address, _ in points) or 'none'}")
                self.target.resume(thread)
            elif step:
                self.target.step(thread)
            else:
                self.target.resume(thread)
            for line in self.logs:
                self.console(line)
            self.logs = []
            return self.wait()
        finally:
            if temporary and not self.finished:
                self.target.remove_temporary(temporary)

    def step_points(self, thread):
        values = self.regs(thread)
        pc = values[PC]
        thumb = bool(values[CPSR] & 0x20)
        code = self.target.read_memory(pc, 4)
        if len(code) < (2 if thumb else 4):
            return None
        read_word = lambda address: int.from_bytes(self.target.read_memory(address, 4).ljust(4, b"\0"), "little")  # noqa: E731
        return step_breakpoints(pc, thumb, code, values, read_word)

    def console(self, line):
        self.out(f"log: {line}")
        self.connection.send("O" + (line + "\n").encode("utf-8", "replace").hex())

    def wait(self):
        """Follows the running program until it stops or ends; returns the stop reply."""
        while True:
            if not self.target.has_pending() and not self.connection.has_buffered():
                ready, _, _ = select.select([self.target, self.connection], [], [], 1.0)
                if not ready:
                    continue
            if self.connection.has_buffered() or self.readable(self.connection):
                item = self.connection.receive(0.01)
                if item is not None and item[0] == "interrupt" and not self.interrupting:
                    self.interrupting = True
                    self.target.suspend()
            if not (self.target.has_pending() or self.readable(self.target)):
                continue
            event = self.target.next_event(0)
            if event is None:
                continue
            kind, data = event
            if kind == "log":
                self.console(data)
            elif kind == "suspended":
                reason = data["reason"]
                if reason == "Shared Library":
                    self.target.resume(data["thread"])
                    continue
                signal = SIGTRAP
                self.fault = False
                if reason == "Exception":
                    signal = SIGSEGV
                    self.fault = True
                    # In gdb's console (Visual Studio's Output) too: what the system says about it.
                    self.console(f"CPU exception: {data['info'].get('message', '')}")
                elif reason == "Error":
                    signal = SIGABRT
                    self.console(f"panic: {data['info'].get('message', '')}")
                elif self.interrupting and reason not in ("Breakpoint", "Step"):
                    signal = SIGINT
                self.interrupting = False
                self.stop(data["thread"], signal)
                return self.stop_reply
            elif kind == "os_exit":
                if data["kind"] == "panic":
                    self.panic = data
                    self.console(f"panic {data['category']} {data['reason']}")
            elif kind == "exited":
                self.finished = True
                self.drain()
                if self.panic is not None:
                    return f"X{SIGABRT:02x}"
                return f"W{data & 0xFF:02x}"

    EXIT_GRACE = 1.5    # after the program's end, how long its last RDebug lines and panic details may take

    def drain(self):
        """CODA sends the program's last RDebug lines (and a panic's details) after its end: they are passed on."""
        deadline = time.monotonic() + self.EXIT_GRACE
        while time.monotonic() < deadline:
            event = self.target.next_event(0.2)
            if event is None:
                continue
            kind, data = event
            if kind == "log":
                self.console(data)
            elif kind == "os_exit" and data["kind"] == "panic" and self.panic is None:
                self.panic = data
                self.console(f"panic {data['category']} {data['reason']}")

    @staticmethod
    def readable(item):
        ready, _, _ = select.select([item], [], [], 0)
        return bool(ready)

    # The end.
    def kill(self):
        self.out("kill: the program is ended")
        try:
            self.target.terminate()
        except C.CodaError as error:
            self.out(f"warning: {error}")
        self.finished = True

    def detach(self):
        self.out("detach: the program runs on")
        self.target.remove_all_breakpoints()
        self.target.resume(self.thread)
        self.finished = True


def install_if_changed(coda, package, phone, out):
    """Installs the package unless the same one was installed on this phone from here last time."""
    with open(package, "rb") as file:
        digest = hashlib.sha256(file.read()).hexdigest()
    stamp = package + ".installed"
    phones = {}
    try:
        with open(stamp, encoding="utf-8") as file:
            phones = json.load(file)
        if not isinstance(phones, dict) or "sha256" in phones:
            phones = {}    # the stamp of an older server: one phone only
    except (OSError, ValueError):
        pass
    if phones.get(phone) == digest:
        out(f"{os.path.basename(package)}: installed already")
        return False
    started = time.monotonic()
    C.install(coda, package)
    phones[phone] = digest
    with open(stamp, "w", encoding="utf-8") as file:
        json.dump(phones, file, indent=1)
    out(f"{os.path.basename(package)}: installed in {time.monotonic() - started:.1f} s")
    return True


def options(arguments):
    listen = "127.0.0.1:2222"
    verbose = False
    package = None
    rest = []
    index = 0
    while index < len(arguments):
        argument = arguments[index]
        if argument in ("--listen", "--install"):
            if index + 1 >= len(arguments):
                raise C.CodaError(f"{argument} needs a value")
            if argument == "--listen":
                listen = arguments[index + 1]
            else:
                package = arguments[index + 1]
                if not os.path.isfile(package):
                    raise C.CodaError(f"--install {package}: no such file")
            index += 2
            continue
        if argument == "-v":
            verbose = True
        else:
            rest.append(argument)
        index += 1
    if len(rest) < 2:
        raise C.CodaError("usage: coda_gdbserver.py HOST:PORT PROGRAM.exe [ARG ...] [--install PACKAGE.sisx] "
                          "[--listen ADDRESS:PORT] [-v]")
    return rest[0], rest[1], rest[2:], package, listen, verbose


def main(arguments):
    phone, executable, program_arguments, package, listen, verbose = options(arguments)
    out = lambda line: print(line, flush=True)  # noqa: E731
    host, port = listen.rsplit(":", 1)
    listener = socket.create_server((host, int(port)))
    coda = C.Coda(phone)
    if package:
        install_if_changed(coda, package, phone, out)
    target = Target(coda, executable, out)
    thread = target.start(program_arguments)
    out(f"{executable} started as {target.process}, its code at 0x{target.code_base:08x}; waiting for gdb on {listen}")
    try:
        sock, peer = listener.accept()
    except KeyboardInterrupt:
        target.terminate()
        out("stopped: the program is ended")
        return 1
    listener.close()
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    out(f"gdb connected from {peer[0]}:{peer[1]}")
    connection = rsp.Connection(sock, out if verbose else None)
    server = Server(target, connection, out)
    server.stopped_at_start(thread)
    try:
        server.serve()
    except KeyboardInterrupt:
        server.kill()
    finally:
        if not server.finished:
            # gdb went away with the program stopped: it is ended, not left stopped on the phone.
            server.kill()
        connection.close()
        coda.close()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (C.CodaError, OSError) as error:
        print("coda-gdbserver:", error, file=sys.stderr)
        sys.exit(1)
