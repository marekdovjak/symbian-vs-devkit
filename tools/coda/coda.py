#!/usr/bin/env python3
r"""A small console client for CODA, the debug agent on Symbian Belle phones, over WLAN (TCP).

CODA speaks TCF: each message is fields separated by NUL and ends with the bytes 03 01. A command is
"C", token, service, command, then each argument as JSON; the answer is "R", token, then JSON values; events are
"E", service, event, JSON values. The phone greets with the event Locator Hello and the list of its services; the
client answers with its own Hello. Facts: .claude/docs/coda.md. Taken from su27-flanker-reborn (MIT, same author).

    python coda.py HOST:PORT hello                                 the phone's services
    (HOST:PORT: CODA over WLAN; COMn instead: CODA over USB, the phone's serial port in PC Suite mode)
    python coda.py HOST:PORT put LOCAL PHONE_PATH [--skip-same-size]
                                                                   copy a file to the phone (its folders made); with
                                                                   the option not when one of its size is there
    python coda.py HOST:PORT size PHONE_PATH                       a file's size on the phone, or "missing"
    python coda.py HOST:PORT get PHONE_PATH [LOCAL]                copy a file from the phone (or print it)
    python coda.py HOST:PORT remove PHONE_PATH [--missing-ok]      delete a file on the phone
    python coda.py HOST:PORT install PACKAGE.sisx [DRIVE]          copy to C:\Data and install, no questions asked
    python coda.py HOST:PORT run EXE [ARG ...] [--timeout S] [--after S] [--poll S]
                                                                   start a program in \sys\bin, wait for its end
                                                                   (asks nothing for --after s, then every --poll s)
    python coda.py HOST:PORT debug EXE [ARG ...] [--symbols ELF] [--break FUNCTION ...] [--timeout S] [--stack N]
                                                                   run a program under the debugger: its RDebug lines,
                                                                   breakpoints, a crash's registers and stack, its end
    python coda.py HOST:PORT call SERVICE COMMAND [JSON ...]      one raw command, its answer and events printed

The address is the one CODA shows on the phone when its connection is WLAN. Add -v to see every message.
"""

import base64
import json
import math
import os
import socket
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from symbols import Symbols  # noqa: E402
from serial_link import SerialLink, is_serial  # noqa: E402

END = b"\x03\x01"


class CodaError(Exception):
    pass


class Coda:
    def __init__(self, address, timeout=20.0, verbose=False):
        self.serial = is_serial(address)
        if self.serial:
            # Over USB the link itself pings the phone and says Hello (serial_link.py).
            self.socket = SerialLink(address, timeout)
        else:
            host, port = address.rsplit(":", 1)
            self.socket = socket.create_connection((host, int(port)), timeout=timeout)
        self.socket.settimeout(timeout)
        self.timeout = timeout
        self.buffer = b""
        self.token = 0
        self.events = []
        self.verbose = verbose
        self.services = []
        try:
            hello = self.wait_event(lambda service, name, values: service == "Locator" and name == "Hello",
                                    5.0 if self.serial else None)
            self.services = hello[2][0] if hello[2] else []
        except CodaError:
            if not self.serial:
                raise
        if not self.serial:
            self.send(b"E\x00Locator\x00Hello\x00" + json.dumps(["Locator"]).encode() + b"\x00")

    def close(self):
        self.socket.close()

    def send(self, body):
        if self.verbose:
            print("send", body.replace(b"\x00", b"|")[:300], file=sys.stderr)
        self.socket.sendall(body + END)

    def receive(self):
        while END not in self.buffer:
            data = self.socket.recv(65536)
            if not data:
                raise CodaError("the phone closed the connection")
            self.buffer += data
        message, self.buffer = self.buffer.split(END, 1)
        if self.verbose:
            print("recv", message.replace(b"\x00", b"|")[:300], file=sys.stderr)
        # 03 02: the phone could not read the last message; it closes the connection after this.
        if message[:2] == b"\x03\x02":
            raise CodaError("the phone rejected the message: " + message[2:].rstrip(b"\x00").decode("utf-8", "replace"))
        return message

    @staticmethod
    def fields(message):
        parts = message.split(b"\x00")
        if parts and parts[-1] == b"":
            parts.pop()
        return parts

    @staticmethod
    def decode(field):
        if field == b"":
            return None
        try:
            return json.loads(field.decode("utf-8", "replace"))
        except ValueError:
            return field.decode("utf-8", "replace")

    def handle_event(self, message):
        parts = self.fields(message)
        service = parts[1].decode() if len(parts) > 1 else ""
        name = parts[2].decode() if len(parts) > 2 else ""
        values = [self.decode(field) for field in parts[3:]]
        event = (service, name, values)
        self.events.append(event)
        return event

    def wait_event(self, wanted, timeout=None):
        for event in self.events:
            if wanted(*event):
                self.events.remove(event)
                return event
        deadline = None if timeout is None else time.monotonic() + timeout
        while True:
            if deadline is not None:
                left = deadline - time.monotonic()
                if left <= 0:
                    raise CodaError("no such event in time")
                self.socket.settimeout(left)
            try:
                message = self.receive()
            except socket.timeout:
                raise CodaError("no such event in time")
            if message[:1] == b"E":
                event = self.handle_event(message)
                if wanted(*event):
                    self.events.remove(event)
                    return event

    def command(self, service, name, *arguments):
        """Sends one command and returns its answer's values; events met on the way are kept in self.events."""
        self.token += 1
        token = str(self.token).encode()
        body = b"C\x00" + token + b"\x00" + service.encode() + b"\x00" + name.encode() + b"\x00"
        # Compact JSON: CODA's parser rejects the space json.dumps puts after a comma ("JSON syntax error").
        body += b"".join(json.dumps(argument, separators=(",", ":")).encode() + b"\x00" for argument in arguments)
        self.socket.settimeout(self.timeout)
        self.send(body)
        while True:
            message = self.receive()
            kind = message[:1]
            if kind == b"E":
                self.handle_event(message)
                continue
            parts = self.fields(message)
            # Only "R" (the answer) and "N" (unknown command) end a command; "P" (progress) and "F" (flow control)
            # do not.
            if kind not in (b"R", b"N") or len(parts) < 2 or parts[1] != token:
                continue
            if kind == b"N":
                raise CodaError(f"{service} {name}: the phone does not know this command")
            return [self.decode(field) for field in parts[2:]]

    @staticmethod
    def error_of(value):
        if isinstance(value, dict) and ("Code" in value or "Format" in value):
            return value
        return None


# TCF FileSystem open flags.
READ, WRITE, CREATE, TRUNCATE = 0x01, 0x02, 0x08, 0x10
CHUNK = 32 * 1024


def check(values, what):
    error = Coda.error_of(values[0]) if values else None
    if error:
        raise CodaError(f"{what}: {error.get('Format', error)}")
    return values


def put(coda, local, remote):
    data = open(local, "rb").read()
    handle = check(coda.command("FileSystem", "open", remote, WRITE | CREATE | TRUNCATE, {}), f"open {remote}")[1]
    try:
        for offset in range(0, len(data), CHUNK):
            chunk = base64.b64encode(data[offset:offset + CHUNK]).decode()
            check(coda.command("FileSystem", "write", handle, offset, chunk), f"write {remote}")
    except BaseException:
        coda.command("FileSystem", "close", handle)
        raise
    check(coda.command("FileSystem", "close", handle), f"close {remote}")
    return len(data)


def size(coda, remote):
    """A file's size on the phone, None when it cannot be opened (missing)."""
    values = coda.command("FileSystem", "open", remote, READ, {})
    if Coda.error_of(values[0]) or len(values) < 2:
        return None
    try:
        attributes = check(coda.command("FileSystem", "fstat", values[1]), f"fstat {remote}")[1] or {}
    finally:
        coda.command("FileSystem", "close", values[1])
    return attributes.get("Size")


def get(coda, remote):
    handle = check(coda.command("FileSystem", "open", remote, READ, {}), f"open {remote}")[1]
    data = b""
    try:
        while True:
            # The answer is data (base64), error, end of file.
            values = coda.command("FileSystem", "read", handle, len(data), CHUNK)
            if len(values) < 3:
                raise CodaError(f"read {remote}: an answer of {len(values)} values")
            error = Coda.error_of(values[1])
            if error:
                raise CodaError(f"read {remote}: {error.get('Format', error)}")
            if values[0]:
                data += base64.b64decode(values[0])
            if values[2] or not values[0]:
                break
    finally:
        coda.command("FileSystem", "close", handle)
    return data


def remove(coda, remote, missing_ok=False):
    """Deletes a file on the phone; with missing_ok a file that is not there is no error."""
    error = Coda.error_of(coda.command("FileSystem", "remove", remote)[0])
    # Symbian's KErrNotFound (-1) comes as AltCode 0xFFFFFFFF, KErrPathNotFound (-12, no such folder) as 0xFFFFFFF4.
    if error and not (missing_ok and error.get("AltCode") in (-1, -12, 0xFFFFFFFF, 0xFFFFFFF4)):
        raise CodaError(f"remove {remote}: {error.get('Format', error)}")


def install(coda, package, drive="C"):
    name = package.replace("\\", "/").rsplit("/", 1)[-1]
    remote = "C:\\Data\\" + name
    put(coda, package, remote)
    try:
        check(coda.command("SymbianInstall", "install", remote, drive), f"install {name}")
    finally:
        remove(coda, remote, missing_ok=True)
    return remote


def run(coda, executable, arguments, timeout=60.0, after=0.0, poll=2.0):
    """Starts a program and waits for its end; returns (process id, True when it ended, False on timeout).

    CODA sends no "exited" event for a process it does not debug, and keeps an ended process's context while the
    connection that started it is open; so the client asks for the system's threads (SymbianOSData getThreads)
    until none belongs to the process. The exit code is not known this way. Asking stalls the phone for tens of
    milliseconds, which shows in a program's timing: nothing is asked for the first `after` seconds, then every `poll`
    seconds."""
    values = check(coda.command("Processes", "start", "", executable, arguments, [], False), f"start {executable}")
    process = values[1]["ID"]
    os_id = int(values[1]["OSID"])
    deadline = time.monotonic() + timeout
    time.sleep(min(after, timeout))
    # Asks right after the quiet time (also when it reached the deadline), then every `poll` seconds.
    while True:
        threads = check(coda.command("SymbianOSData", "getThreads"), "getThreads")[1] or []
        if not any(thread.get("p_os_id") == os_id for thread in threads):
            return process, True
        left = deadline - time.monotonic()
        if left <= 0:
            return process, False
        time.sleep(min(poll, left))


REGISTER_NAMES = ["R0", "R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8", "R9", "R10", "R11", "R12", "SP", "LR", "PC",
                  "CPSR"]


class Debugger:
    """One program run under CODA's debugger. CODA stops the program at its start and at each module it loads (the
    program's own tells where its code is), at breakpoints, at a CPU exception (a data abort, an undefined
    instruction, a division by zero) and at a panic. Registers come as big-endian bytes. Resuming after an exception
    runs the faulting instruction again, so the debugger ends the program there itself."""

    EXIT_GRACE = 2.0    # after Processes exited, how long SymbianOSData processExited (the panic's details) may take

    def __init__(self, coda, executable, symbols=None, out=print):
        self.coda = coda
        self.executable = executable
        self.symbols = symbols
        self.out = out
        self.process = None
        self.code_base = None
        self.breakpoints = []

    def where(self, address):
        if self.code_base is None or self.symbols is None:
            return f"0x{address:08x}"
        offset = address - self.code_base
        if 0 <= offset < self.symbols.text_size:
            name = self.symbols.name(self.symbols.text_start + offset)
            return f"0x{address:08x} {name or '(no function)'}"
        return f"0x{address:08x} (outside the program)"

    def registers(self, thread):
        """The thread's registers by name; a register that could not be read is left out."""
        groups = check(self.coda.command("Registers", "getChildren", thread), "registers")[1] or []
        if not groups:
            return {}
        ids = check(self.coda.command("Registers", "getChildren", groups[0]), "registers")[1] or []
        words = None
        values = self.coda.command("Registers", "getm", [[register, 0, 4] for register in ids])
        if values and values[0] is None and len(values) > 1 and values[1]:
            raw = base64.b64decode(values[1])
            if len(raw) == 4 * len(ids):
                words = [int.from_bytes(raw[index:index + 4], "big") for index in range(0, len(raw), 4)]
        result = {}
        for index, register in enumerate(ids):
            name = register.rsplit(".r", 1)[-1]
            if words is not None:
                result[name] = words[index]
                continue
            value = self.coda.command("Registers", "get", register)
            if value and value[0] is None and len(value) > 1 and value[1]:
                raw = base64.b64decode(value[1])
                if len(raw) == 4:
                    result[name] = int.from_bytes(raw, "big")
        return result

    def memory(self, address, size):
        """Up to `size` bytes from `address`, in pieces of 256, until the first that cannot be read."""
        data = b""
        while len(data) < size:
            values = self.coda.command("Memory", "get", self.process, address + len(data), 1, min(256, size - len(data)), 0)
            if not values or values[1] is not None or not values[0]:
                break
            data += base64.b64decode(values[0])
        return data

    def report_stop(self, thread, stack_bytes):
        registers = self.registers(thread)
        if not registers:
            self.out("  (no registers)")
            return
        for row in range(0, len(REGISTER_NAMES), 6):
            names = [name for name in REGISTER_NAMES[row:row + 6] if name in registers]
            if names:
                self.out("  " + "  ".join(f"{name}={registers[name]:08x}" for name in names))
        for name in ("PC", "LR"):
            self.out(f"  {name.lower()} " + (self.where(registers[name]) if name in registers else "not read"))
        if self.code_base is None or self.symbols is None or stack_bytes <= 0 or "SP" not in registers:
            return
        # A guess at the callers: the words on the stack that point into the program's functions (not to their first
        # instruction, which is a function's address, not a return address).
        stack = self.memory(registers["SP"], stack_bytes)
        shown = 0
        for index in range(0, len(stack) - 3, 4):
            word = int.from_bytes(stack[index:index + 4], "little")
            offset = word - self.code_base
            if not 0 < offset < self.symbols.text_size:
                continue
            name = self.symbols.name(self.symbols.text_start + offset)
            if name is None or "+0x" not in name:
                continue
            if shown == 0:
                self.out(f"  return addresses on the stack (the callers, as a guess; {len(stack)} bytes read):")
            self.out(f"    sp+0x{index:03x} {self.where(word)}")
            shown += 1

    def set_breakpoints(self, names):
        for name in names:
            address = self.symbols.find(name) if self.symbols else None
            if address is None:
                self.out(f"break {name}: no such function in the program's symbols")
                continue
            identifier = f"reborn{len(self.breakpoints) + 1}"
            # A Thumb function's breakpoint is set at its address with the lowest bit on (the ELF's own convention).
            location = self.code_base - self.symbols.text_start + address
            check(self.coda.command("Breakpoints", "add", {"ID": identifier, "Enabled": True, "Location": str(location),
                                                           "ContextIds": [self.process]}), f"break {name}")
            self.breakpoints.append(identifier)
            self.out(f"break {name} at {self.where(location & ~1)}")

    def resume(self, thread):
        check(self.coda.command("RunControl", "resume", thread, 0, 1), f"resume {thread}")

    def terminate(self):
        # Just after its start CODA may not know the process yet ("Invalid context ID"): asked once more a second later.
        try:
            check(self.coda.command("Processes", "terminate", self.process), f"terminate {self.process}")
        except CodaError:
            time.sleep(1.0)
            check(self.coda.command("Processes", "terminate", self.process), f"terminate {self.process}")

    def run(self, arguments, breaks=(), timeout=60.0, stack_bytes=512):
        """Runs the program to its end (or the timeout); returns how it ended, as a line."""
        coda = self.coda
        # The program's RDebug output, as Logging writeln events.
        check(coda.command("Logging", "addListener", "ProgramOutputConsoleLogger"), "the log listener")
        values = check(coda.command("Processes", "start", "", self.executable, arguments, [], True),
                       f"start {self.executable} for debugging")
        self.process = values[1]["ID"]
        self.out(f"started {self.process}")
        try:
            ending = self.follow(breaks, time.monotonic() + timeout, timeout, stack_bytes)
        except BaseException:
            # Leaves nothing stopped behind: the program is ended (a failed command, Ctrl+C).
            try:
                self.terminate()
                self.out("ended by the debugger after an error of its own")
            except (CodaError, OSError):
                pass
            raise
        finally:
            for identifier in self.breakpoints:
                try:
                    check(coda.command("Breakpoints", "remove", [identifier]), f"remove {identifier}")
                except (CodaError, OSError) as error:
                    self.out(f"warning: {error}")
        self.out(f"end: {ending}")
        return ending

    def follow(self, breaks, deadline, timeout, stack_bytes):
        terminated = False
        exited_at = None       # when Processes exited came; the details may still follow
        exit_code = None
        while True:
            now = time.monotonic()
            if exited_at is not None and now - exited_at >= self.EXIT_GRACE:
                return "ended by the debugger" if terminated else f"exit code {exit_code}"
            if now >= deadline and exited_at is None:
                # The program's end may already wait among the events.
                event = self.next_event(0.2)
                if event is None:
                    self.out(f"still running after {timeout} s: ended by the debugger")
                    self.terminate()
                    return "timeout"
            else:
                event = self.next_event(0.5 if exited_at is not None else min(max(deadline - now, 0.1), 1.0))
            if event is None:
                continue
            service, name, values = event
            if service == "Logging" and name == "writeln" and len(values) > 1:
                self.out(f"log: {values[1]}")
            elif service == "RunControl" and name == "contextSuspended" and values:
                thread = str(values[0])
                if not thread.startswith(self.process + "."):
                    continue    # another process's thread: not this run's to resume
                pc = (values[1] if len(values) > 1 and isinstance(values[1], int) else 0) & 0xFFFFFFFF
                reason = values[2] if len(values) > 2 else ""
                info = values[3] if len(values) > 3 and isinstance(values[3], dict) else {}
                if reason == "Shared Library":
                    module = str(info.get("Name", ""))
                    if module.lower() == self.executable.lower() and self.code_base is None:
                        self.code_base = info.get("CodeAddress")
                        self.out(f"loaded {module}: code at 0x{self.code_base:08x}")
                        self.set_breakpoints(breaks)
                elif reason == "Breakpoint":
                    self.out(f"stopped at a breakpoint in {thread}:")
                    self.report_stop(thread, stack_bytes)
                elif reason == "Exception":
                    self.out(f"exception in {thread}: {info.get('message', '')}")
                    self.report_stop(thread, stack_bytes)
                    self.terminate()
                    terminated = True
                    self.out("ended by the debugger (without it, the system would end the thread with a panic)")
                    continue
                elif reason == "Error":
                    # A panic: the thread stops in the kernel's code; resuming lets the system end it.
                    self.out(f"error in {thread}: {info.get('message', '')}")
                    self.report_stop(thread, stack_bytes)
                else:
                    self.out(f"stopped in {thread}: {reason} {json.dumps(info)} at {self.where(pc)}")
                self.resume(thread)
            elif service == "SymbianOSData" and name == "processExited" and values and values[0] == self.process:
                kind, category, reason = (list(values[1:4]) + ["", "", ""])[:3]
                if kind == "panic":
                    return f"panic {category} {reason}"
                if terminated:
                    return "ended by the debugger"
                if kind == "kill":
                    return f"exit code {reason}"
                return f"{kind} {category} {reason}".replace("  ", " ").strip()
            elif service == "Processes" and name == "exited" and values and values[0] == self.process:
                exited_at = time.monotonic()
                exit_code = values[1] if len(values) > 1 else None

    def next_event(self, wait):
        coda = self.coda
        if coda.events:
            return coda.events.pop(0)
        coda.socket.settimeout(wait)
        try:
            message = coda.receive()
        except socket.timeout:
            return None
        finally:
            coda.socket.settimeout(coda.timeout)
        if message[:1] != b"E":
            return None
        event = coda.handle_event(message)
        coda.events.remove(event)
        return event


def debug_options(rest):
    """Takes the debug command's options out of `rest` (what is left are the program's arguments)."""
    options = {"--symbols": None, "--timeout": 60.0, "--stack": 512, "--break": []}
    seen = set()
    index = 0
    while index < len(rest):
        name = rest[index]
        if name not in options:
            index += 1
            continue
        if index + 1 >= len(rest) or rest[index + 1].startswith("--"):
            raise CodaError(f"{name} needs a value")
        value = rest[index + 1]
        del rest[index:index + 2]
        if name == "--break":
            options[name].append(value)
            continue
        if name in seen:
            raise CodaError(f"{name} given twice")
        seen.add(name)
        if name == "--symbols":
            options[name] = value
        elif name == "--timeout":
            try:
                options[name] = float(value)
            except ValueError:
                raise CodaError(f"--timeout {value}: not a number")
            if not (math.isfinite(options[name]) and options[name] > 0):
                raise CodaError("--timeout must be a positive number")
        else:
            if not value.isascii() or not value.isdigit() or not 0 <= int(value) <= 4096:
                raise CodaError("--stack must be a whole number of bytes, 0 to 4096")
            options[name] = int(value)
    if options["--break"] and options["--symbols"] is None:
        raise CodaError("--break needs --symbols")
    return options


def main(arguments):
    if len(arguments) < 2:
        print(__doc__)
        return 2
    coda = Coda(arguments[0], verbose="-v" in arguments)
    arguments = [argument for argument in arguments if argument != "-v"]
    action = arguments[1]
    if action == "hello":
        print("services:", ", ".join(coda.services))
    elif action == "put":
        if "--skip-same-size" in arguments[4:] and size(coda, arguments[3]) == os.path.getsize(arguments[2]):
            print("the same size already there:", arguments[3])
        else:
            print(put(coda, arguments[2], arguments[3]), "bytes written")
    elif action == "size":
        found = size(coda, arguments[2])
        print("missing" if found is None else found)
    elif action == "remove":
        missing_ok = "--missing-ok" in arguments
        remove(coda, arguments[2], missing_ok)
        print("removed", arguments[2])
    elif action == "get":
        data = get(coda, arguments[2])
        if len(arguments) > 3:
            open(arguments[3], "wb").write(data)
            print(len(data), "bytes read")
        else:
            sys.stdout.write(data.decode("latin-1"))
    elif action == "install":
        print("installed", install(coda, arguments[2], arguments[3] if len(arguments) > 3 else "C"))
    elif action == "run":
        rest = arguments[3:]
        options = {"--timeout": 60.0, "--after": 0.0, "--poll": 2.0}
        for option in options:
            if rest.count(option) > 1:
                raise CodaError(f"{option} given twice")
            if option in rest:
                index = rest.index(option)
                if index + 1 >= len(rest):
                    raise CodaError(f"{option} needs a number of seconds")
                try:
                    options[option] = float(rest[index + 1])
                except ValueError:
                    raise CodaError(f"{option} {rest[index + 1]}: not a number")
                del rest[index:index + 2]
        # Checked before anything starts on the phone.
        if not (math.isfinite(options["--timeout"]) and options["--timeout"] > 0):
            raise CodaError("--timeout must be a positive number")
        if not (math.isfinite(options["--after"]) and options["--after"] >= 0):
            raise CodaError("--after must be zero or more")
        if not (math.isfinite(options["--poll"]) and options["--poll"] > 0):
            raise CodaError("--poll must be a positive number")
        timeout = options["--timeout"]
        started = time.monotonic()
        process, ended = run(coda, arguments[2], rest, timeout, options["--after"], options["--poll"])
        if not ended:
            print(process, "still running after", timeout, "s")
            coda.close()
            return 1
        print(process, "ended after about", round(time.monotonic() - started, 1), "s")
    elif action == "debug":
        if len(arguments) < 3 or arguments[2].startswith("--"):
            raise CodaError("debug needs the program's name")
        rest = arguments[3:]
        options = debug_options(rest)
        try:
            symbols = Symbols(options["--symbols"]) if options["--symbols"] else None
        except (OSError, ValueError) as error:
            raise CodaError(f"symbols: {error}")
        ending = Debugger(coda, arguments[2], symbols).run(rest, options["--break"], options["--timeout"],
                                                           options["--stack"])
        coda.close()
        return 0 if ending == "exit code 0" else 1
    elif action == "call":
        values = coda.command(arguments[2], arguments[3], *[json.loads(a) for a in arguments[4:]])
        print(json.dumps(values, indent=1))
        time.sleep(1)
        coda.socket.settimeout(1)
        try:
            while True:
                message = coda.receive()
                if message[:1] == b"E":
                    coda.handle_event(message)
        except (socket.timeout, CodaError):
            pass
        for event in coda.events:
            print("event", json.dumps(event)[:500])
    coda.close()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (CodaError, OSError) as error:
        print("coda:", error, file=sys.stderr)
        sys.exit(1)
