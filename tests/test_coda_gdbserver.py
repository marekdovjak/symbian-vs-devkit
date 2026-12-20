"""Tests of tools/coda/coda_gdbserver.py's Server with a fake phone: the packets gdb sends and the answers."""
import os
import socket
import sys
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "tools", "coda"))
sys.path.insert(0, os.path.join(ROOT, "tools", "gdb"))
import coda_gdbserver as S  # noqa: E402
import rsp  # noqa: E402

THREAD = "p937.t938"


class FakeTarget:
    def __init__(self):
        self.process = "p937"
        self.code_base = 0x00400000
        self.data_base = 0
        self.threads = [THREAD]
        self.values = list(range(0x100, 0x100 + 17))
        self.values[S.PC] = 0x004000A0
        self.values[S.CPSR] = 0x30
        self.memory = {0x00400000 + index: index for index in range(16)}
        self.breakpoints = {}
        self.events = []
        self.calls = []
        self.reads = 0

    def read_registers(self, thread):
        self.reads += 1
        return list(self.values)

    def write_register(self, thread, index, value):
        self.calls.append(("write_register", index, value))
        self.values[index] = value

    def read_memory(self, address, size):
        data = b""
        while len(data) < size and address + len(data) in self.memory:
            data += bytes((self.memory[address + len(data)],))
        return data

    def write_memory(self, address, data):
        self.calls.append(("write_memory", address, data))

    def add_breakpoint(self, address, kind):
        self.breakpoints[(address, kind)] = True

    def remove_breakpoint(self, address, kind):
        self.breakpoints.pop((address, kind), None)

    def remove_all_breakpoints(self):
        self.breakpoints.clear()

    def add_temporary(self, address, kind):
        self.calls.append(("add_temporary", address, kind))
        return f"t{address:x}"

    def remove_temporary(self, identifiers):
        self.calls.append(("remove_temporary", list(identifiers)))

    def resume(self, thread):
        self.calls.append(("resume", thread))

    def step(self, thread):
        self.calls.append(("step", thread))

    def suspend(self):
        self.calls.append(("suspend",))

    def terminate(self):
        self.calls.append(("terminate",))

    def has_pending(self):
        return bool(self.events)

    def next_event(self, wait):
        return self.events.pop(0) if self.events else None

    def fileno(self):
        raise AssertionError("the fake has its events queued: no wait on a socket")


class ServerTest(unittest.TestCase):
    def setUp(self):
        self.gdb, mine = socket.socketpair()
        self.target = FakeTarget()
        self.lines = []
        self.server = S.Server(self.target, rsp.Connection(mine), self.lines.append)
        self.server.EXIT_GRACE = 0.2
        self.server.stopped_at_start(THREAD)

    def tearDown(self):
        self.gdb.close()
        self.server.connection.close(linger=0.1)

    def received(self):
        """The packets the server sent to gdb."""
        self.gdb.settimeout(0.2)
        parser = rsp.Parser()
        try:
            while True:
                data = self.gdb.recv(65536)
                if not data:
                    break
                parser.feed(data)
        except socket.timeout:
            pass
        packets = []
        while (item := parser.take()) is not None:
            packets.append(item[1])
        return packets

    def test_start_stop_reply(self):
        reply = self.server.handle("?")
        self.assertTrue(reply.startswith("T05"))
        self.assertIn("0f:a0004000;", reply)
        self.assertIn("thread:3aa;", reply)

    def test_supported_and_target_description(self):
        self.assertIn("qXfer:features:read+", self.server.handle("qSupported:multiprocess+;xmlRegisters=arm"))
        whole = ""
        offset = 0
        while True:
            reply = self.server.handle(f"qXfer:features:read:target.xml:{offset:x},40")
            whole += reply[1:]
            offset += len(reply) - 1
            if reply[0] == "l":
                break
        self.assertEqual(whole, S.TARGET_XML)
        self.assertIn('name="cpsr"', whole)

    def test_offsets(self):
        self.assertEqual(self.server.handle("qOffsets"), "TextSeg=400000")
        self.target.data_base = 0x00600000
        self.assertEqual(self.server.handle("qOffsets"), "TextSeg=400000;DataSeg=600000")

    def test_registers_read_once_per_stop(self):
        reads = self.target.reads
        reply = self.server.handle("g")
        self.assertEqual(len(reply), 17 * 8)
        self.assertEqual(reply[:8], "00010000")
        self.assertEqual(self.server.handle("p0f"), "a0004000")
        self.assertEqual(self.target.reads, reads)

    def test_write_register(self):
        self.assertEqual(self.server.handle("P0=78563412"), "OK")
        self.assertEqual(self.target.calls[-1], ("write_register", 0, 0x12345678))
        self.assertEqual(self.server.handle("p0"), "78563412")

    def test_memory(self):
        self.assertEqual(self.server.handle("m400000,4"), "00010203")
        self.assertEqual(self.server.handle("m10,4"), "E01")
        self.assertEqual(self.server.handle("M400000,2:beef"), "OK")
        self.assertEqual(self.target.calls[-1], ("write_memory", 0x400000, b"\xbe\xef"))

    def test_breakpoints(self):
        self.assertEqual(self.server.handle("Z0,4000a0,2"), "OK")
        self.assertIn((0x4000A0, 2), self.target.breakpoints)
        self.assertEqual(self.server.handle("z0,4000a0,2"), "OK")
        self.assertEqual(self.target.breakpoints, {})
        self.assertEqual(self.server.handle("Z2,500000,4"), "")

    def test_threads(self):
        self.assertEqual(self.server.handle("qfThreadInfo"), "m3aa")
        self.assertEqual(self.server.handle("qsThreadInfo"), "l")
        self.assertEqual(self.server.handle("Hg3aa"), "OK")
        self.assertEqual(self.server.handle("Hg99"), "E01")
        self.assertEqual(self.server.handle("qC"), "QC3aa")

    def test_step_reports_the_step(self):
        self.target.values[S.PC] = 0x004000A2
        self.target.events = [("suspended", {"thread": THREAD, "pc": 0x4000A2, "reason": "Step", "info": {}})]
        reply = self.server.handle("s")
        self.assertEqual(self.target.calls[-1], ("step", THREAD))
        self.assertTrue(reply.startswith("T05"))
        self.assertIn("0f:a2004000;", reply)

    def test_step_of_a_call_runs_to_breakpoints(self):
        self.target.memory.update({0x4000CE + index: byte for index, byte in enumerate(bytes.fromhex("01f098e9"))})
        self.target.values[S.PC] = 0x4000CE
        self.server.stopped_at_start(THREAD)
        self.target.events = [("suspended", {"thread": THREAD, "pc": 0x401400, "reason": "Breakpoint", "info": {}})]
        self.assertTrue(self.server.handle("s").startswith("T05"))
        self.assertIn(("add_temporary", 0x401400, 4), self.target.calls)
        self.assertIn(("add_temporary", 0x4000D2, 2), self.target.calls)
        self.assertIn(("resume", THREAD), self.target.calls)
        self.assertNotIn(("step", THREAD), self.target.calls)
        self.assertEqual(self.target.calls[-1], ("remove_temporary", ["t401400", "t4000d2"]))

    def test_continue_logs_and_exit(self):
        self.target.events = [("log", "svd_hello: start"),
                              ("suspended", {"thread": THREAD, "pc": 0, "reason": "Shared Library", "info": {}}),
                              ("exited", 0)]
        self.assertEqual(self.server.handle("c"), "W00")
        self.assertTrue(self.server.finished)
        self.assertEqual(self.target.calls.count(("resume", THREAD)), 2)
        self.assertIn("O" + "svd_hello: start\n".encode().hex(), self.received())

    def test_last_lines_after_the_end(self):
        self.target.events = [("exited", 0), ("log", "svd_hello: exit 0")]
        self.assertEqual(self.server.handle("c"), "W00")
        self.assertIn("O" + "svd_hello: exit 0\n".encode().hex(), self.received())

    def test_panic_ends_with_a_signal(self):
        self.target.events = [("os_exit", {"kind": "panic", "category": "USER", "reason": 11}), ("exited", 0)]
        self.assertEqual(self.server.handle("c"), "X06")

    def test_exception_is_a_segv(self):
        self.target.events = [("suspended", {"thread": THREAD, "pc": 0, "reason": "Exception",
                                             "info": {"message": "Data abort"}})]
        self.assertTrue(self.server.handle("c").startswith("T0b"))
        self.assertIn("O" + "CPU exception: Data abort\n".encode().hex(), self.received())
        # Continuing (gdb sends the signal back) ends the program: the instruction would only fault again.
        self.assertEqual(self.server.handle("C0b"), "X0b")
        self.assertIn(("terminate",), self.target.calls)
        self.assertTrue(self.server.finished)

    def test_panic_stop_then_continue(self):
        self.target.events = [("suspended", {"thread": THREAD, "pc": 0, "reason": "Error",
                                             "info": {"message": "Category: SVD-HELLO; Reason: 42"}})]
        self.assertTrue(self.server.handle("c").startswith("T06"))
        self.assertIn("O" + "panic: Category: SVD-HELLO; Reason: 42\n".encode().hex(), self.received())
        self.target.events = [("os_exit", {"kind": "panic", "category": "SVD-HELLO", "reason": 42}), ("exited", 0)]
        self.assertEqual(self.server.handle("C06"), "X06")
        self.assertIn(("resume", THREAD), self.target.calls)

    def test_step_with_a_signal(self):
        self.target.events = [("suspended", {"thread": THREAD, "pc": 0, "reason": "Step", "info": {}})]
        self.assertTrue(self.server.handle("S05").startswith("T05"))
        self.assertIn(("step", THREAD), self.target.calls)

    def test_interrupt_suspends(self):
        self.gdb.sendall(b"\x03")
        stop = [("suspended", {"thread": THREAD, "pc": 0, "reason": "Suspended", "info": {}})]
        suspended = lambda: ("suspend",) in self.target.calls  # noqa: E731
        self.target.has_pending = lambda: suspended() and bool(stop)
        self.target.next_event = lambda wait: stop.pop(0) if suspended() and stop else None
        self.target.fileno = self.gdb.fileno     # something to wait on until the interrupt arrives
        self.assertTrue(self.server.handle("c").startswith("T02"))

    def test_serve_ends_when_gdb_goes(self):
        self.gdb.sendall(rsp.frame("c"))
        self.target.has_pending = lambda: False
        self.target.fileno = self.server.connection.fileno
        self.gdb.close()
        self.server.serve()
        self.assertIn("gdb closed the connection", self.lines)
        self.assertFalse(self.server.finished)     # main() then ends the program

    def test_kill_and_detach(self):
        self.assertIsNone(self.server.handle("k"))
        self.assertEqual(self.target.calls[-1], ("terminate",))
        self.server.finished = False
        self.server.handle("Z0,4000a0,2")
        self.assertEqual(self.server.handle("D"), "OK")
        self.assertEqual(self.target.breakpoints, {})
        self.assertEqual(self.target.calls[-1], ("resume", THREAD))

    def test_unknown_is_empty(self):
        self.assertEqual(self.server.handle("vMustReplyEmpty"), "")
        self.assertEqual(self.server.handle("vCont?"), "")


class StepBreakpointsTest(unittest.TestCase):
    """Instructions of the hello world's Debug ELF, at the addresses the phone runs them (code at 0x400000)."""
    REGS = [0] * 17

    def points(self, pc, thumb, hex_bytes, registers=None, memory=None):
        memory = memory or {}
        return S.step_breakpoints(pc, thumb, bytes.fromhex(hex_bytes), registers or self.REGS,
                                  lambda address: memory.get(address, 0))

    def test_thumb_blx_into_an_arm_import_stub(self):
        # 80ce: f001 e998  blx 9400 <__aeabi_lmul@plt>
        self.assertEqual(self.points(0x4000CE, True, "01f098e9"), [(0x401400, 4), (0x4000D2, 2)])

    def test_thumb_bl(self):
        # 8178: f7ff ff92  bl 80a0 <SumOfSquares>
        self.assertEqual(self.points(0x400178, True, "fff792ff"), [(0x4000A0, 2), (0x40017C, 2)])

    def test_thumb_pop_pc(self):
        # 8104: bdb0  pop {r4, r5, r7, pc}: pc is the fourth word on the stack
        registers = list(self.REGS)
        registers[13] = 0x511E40
        self.assertEqual(self.points(0x400104, True, "b0bd0000", registers, {0x511E4C: 0x40017D}),
                         [(0x40017C, 2)])

    def test_thumb_blx_register(self):
        # 8260: 4790  blx r2
        registers = list(self.REGS)
        registers[2] = 0x400301
        self.assertEqual(self.points(0x400260, True, "90470000", registers), [(0x400300, 2), (0x400262, 2)])

    def test_call_into_the_system_stops_after_it(self):
        registers = list(self.REGS)
        registers[2] = 0x80478809
        self.assertEqual(self.points(0x400260, True, "90470000", registers), [(0x400262, 2)])

    def test_arm_bx_lr(self):
        # 8370: e12fff1e  bx lr
        registers = list(self.REGS)
        registers[14] = 0x40024B
        self.assertEqual(self.points(0x400370, False, "1eff2fe1", registers), [(0x40024A, 2)])

    def test_arm_blx_register(self):
        # 8310: e12fff34  blx r4
        registers = list(self.REGS)
        registers[4] = 0x400200
        self.assertEqual(self.points(0x400310, False, "34ff2fe1", registers), [(0x400200, 4), (0x400314, 4)])

    def test_import_stub_into_the_system_returns_by_lr(self):
        # 9400: e51ff004  ldr pc, [pc, #-4]; the word at 9404 holds the system's address
        registers = list(self.REGS)
        registers[14] = 0x4000D3
        self.assertEqual(self.points(0x401400, False, "04f01fe5", registers, {0x401404: 0x8046FF69}),
                         [(0x4000D2, 2)])

    def test_other_instructions_are_coda_steps(self):
        self.assertIsNone(self.points(0x4000B6, True, "fb691c00"))      # ldr r3, [r7, #28]
        self.assertIsNone(self.points(0x401400, False, "0000a0e1"))     # mov r0, r0


class InstallTest(unittest.TestCase):
    def test_installed_only_when_changed(self):
        import tempfile
        installed = []
        original = S.C.install
        S.C.install = lambda coda, package: installed.append(package)
        try:
            with tempfile.TemporaryDirectory() as folder:
                package = os.path.join(folder, "svd_hello.sisx")
                with open(package, "wb") as file:
                    file.write(b"one")
                self.assertTrue(S.install_if_changed(None, package, "phone:1534", lambda line: None))
                self.assertFalse(S.install_if_changed(None, package, "phone:1534", lambda line: None))
                self.assertTrue(S.install_if_changed(None, package, "other:1534", lambda line: None))
                self.assertFalse(S.install_if_changed(None, package, "phone:1534", lambda line: None))
                with open(package, "wb") as file:
                    file.write(b"two")
                self.assertTrue(S.install_if_changed(None, package, "other:1534", lambda line: None))
                self.assertTrue(S.install_if_changed(None, package, "phone:1534", lambda line: None))
        finally:
            S.C.install = original
        self.assertEqual(len(installed), 4)

    def test_options(self):
        self.assertEqual(S.options(["h:1", "a.exe", "x", "-v", "--listen", "127.0.0.1:3333"]),
                         ("h:1", "a.exe", ["x"], None, "127.0.0.1:3333", True))
        with self.assertRaises(S.C.CodaError):
            S.options(["h:1", "a.exe", "--install", "no-such.sisx"])


class TranslateTest(unittest.TestCase):
    def target(self):
        target = S.Target.__new__(S.Target)
        target.process = "p937"
        target.threads = []
        target.register_ids = {}
        return target

    def test_suspended_of_this_program_only(self):
        target = self.target()
        kind, data = target.translate("RunControl", "contextSuspended", ["p937.t938", 4194466, "Step", {}])
        self.assertEqual((kind, data["thread"], data["pc"], data["reason"]),
                         ("suspended", "p937.t938", 0x4000A2, "Step"))
        self.assertEqual(target.threads, ["p937.t938"])
        self.assertEqual(target.translate("RunControl", "contextSuspended", ["p12.t13", 0, "Step", {}]),
                         ("other", None))

    def test_threads_added_and_removed(self):
        target = self.target()
        target.translate("RunControl", "contextAdded", [[{"ID": "p937.t938", "ParentID": "p937"}]])
        target.translate("RunControl", "contextAdded", [[{"ID": "p12.t13", "ParentID": "p12"}]])
        self.assertEqual(target.threads, ["p937.t938"])
        target.translate("RunControl", "contextRemoved", [["p937.t938"]])
        self.assertEqual(target.threads, [])

    def test_exit_and_log(self):
        target = self.target()
        self.assertEqual(target.translate("Processes", "exited", ["p937", 0]), ("exited", 0))
        self.assertEqual(target.translate("Logging", "writeln", ["ProgramOutputConsoleLogger", "hi"]), ("log", "hi"))
        self.assertEqual(target.translate("SymbianOSData", "processExited", ["p937", "panic", "USER", 11])[0],
                         "os_exit")

    def test_thread_number(self):
        self.assertEqual(S.thread_number("p937.t938"), 938)


if __name__ == "__main__":
    unittest.main()
