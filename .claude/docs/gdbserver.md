# The GDB remote servers

gdb (and through it Visual Studio and VS Code) reaches every debug target over the GDB Remote Serial Protocol. This
project's own servers speak it: coda-gdbserver for the phones (phase 2), later a proxy for EKA2L1's stub (phase 1's
rest). CODA's side: `coda.md`; the plan: `.claude/plans/roadmap-plan.md`.

**Status**: coda-gdbserver works on the 808 (2026-12-20, "Verified on the 808" below); unit tests in `tests/`.

## Key Files

- `tools/gdb/rsp.py` — the protocol's framing: `$data#cc` with its checksum, `+`/`-` acks, escapes (`}` and the byte
  XOR 0x20 for `#$}*`), the interrupt byte 0x03, a `Parser` and a `Connection` on a TCP socket.
- `tests/test_rsp.py`, `tests/test_coda_gdbserver.py` — unit tests without a phone (a fake target, a socket
  pair for gdb): `python -I -m unittest discover -s tests`.
- `tools/coda/coda_gdbserver.py` — coda-gdbserver:
  `python -I tools/coda/coda_gdbserver.py HOST:PORT PROGRAM.exe [ARG ...] [--install PACKAGE.sisx]
  [--listen 127.0.0.1:2222] [-v]`.

## coda-gdbserver

- **Install**: with `--install` the package is installed (`coda.py`'s install) unless the same package (SHA-256)
  was installed on the same phone from this PC last time: the stamp `PACKAGE.sisx.installed` beside it keeps each
  phone's address with the SHA-256 it got, so switching between phones installs only what each lacks. Lines go to
  stdout; "waiting for gdb" is the IDE's sign to connect (`ide.md`).
- **Start**: connects to CODA, starts the program (installed already) under the debugger, waits for CODA's module
  event of the program's own EXE (on the 808 the first stop: `CodeAddress` 0x00400000, `DataAddress` 0 for a
  program without data, the registers not yet meaningful, PC 4), only then listens for one gdb.
- **Symbols**: `qOffsets` answers `TextSeg=<CodeAddress>` and, when the program has data, `DataSeg=<DataAddress>`, so
  gdb relocates the ELF's whole segments (text with rodata) itself. The ELF is linked at 0x8000 (text) and 0x400000
  (data) by `symbian_add_exe`.
- **Registers**: a target description (`qXfer:features:read`, `org.gnu.gdb.arm.core`: r0-r12, sp, lr, pc, cpsr,
  numbered 0-16); CODA's big-endian values read once per stop (`Registers getm`) and sent little-endian.
- **Packets**: `qSupported`, `qXfer:features`, `qOffsets`, `qAttached`, `qC`, `qfThreadInfo`/`qsThreadInfo`
  (thread ids: the number after `.t` in CODA's context, `p937.t938` -> 938), `?`, `H`, `T`, `g`/`G`, `p`/`P`,
  `m`/`M`, `Z0`/`z0` (a Thumb breakpoint, kind 2 or 3, set at its address with the lowest bit on), `c`, `s` (CODA's
  step into, mode 2, count 1), interrupt (`RunControl suspend`), `k` (the program ended), `D` (breakpoints removed,
  the program runs on). Not offered: `vCont`, hardware breakpoints and watchpoints (`Z1`-`Z4`), `X`, the library
  list.
- **Stops**: a breakpoint or step `T05`, an interrupt `T02`, a CPU exception `T0b`, a panic's stop `T06`; later DLL
  loads are resumed silently. The end: `W<exit code>`, after a panic `X06`. RDebug lines go to gdb as `O` packets; CODA sends the last ones after the program's end, so the server waits 1.5 s
  for them before `W` (on the 808 all five lines of the hello world, `svd_hello: exit 0` the last, came this way).
- **The end of the connection**: `rsp.Connection.close` stops sending, then reads until gdb closes its side (2 s at
  most). Closed at once, Windows resets the connection when gdb's ack is still unread, and gdb loses the `W` packet:
  seen once on the 808 as gdb's `warning: Exception condition detected on fd` instead of `exited normally`; with
  the linger the 808 session ends with all RDebug lines and `exited normally` (2026-12-20).

## Stepping

- **The E7 froze** (2026-12-20, Visual Studio, F10 through `SumOfSquares`' loop): Visual Studio showed an exception,
  then the whole phone hung until a restart. The line `TInt64(i) * i` calls `__aeabi_lmul` with a Thumb
  `blx 9400 <__aeabi_lmul@plt>`: into an ARM import stub (`ldr pc, [pc, #-4]`) and on into `drtaeabi.dll` in ROM.
  gdb's `next` single-steps that `blx`; CODA's step into an instruction that changes the processor's mode is the
  likely cause (not tried again: it costs a restart). On the 808 the same step had worked.
- **So the server steps calls and returns by breakpoints** (`step_breakpoints`): for Thumb `BL`/`BLX` (immediate
  and register), `BX`, `POP {..., pc}` and ARM `BL`, `BLX`, `BX`, `LDR pc, [pc, #...]` (an import stub) it computes
  where the instruction goes, puts its own breakpoints there (Thumb or ARM by the target's lowest bit) and at the
  next instruction, resumes, and removes them at the stop. Other instructions stay CODA's step into (mode 2).
- **Never into the system's code** (0x80000000 and up): a call there stops after the call, an import stub's jump
  there stops at the return address in lr, a return there runs to the next breakpoint.
- **Verified** (both phones, the same gdb session, identical output): `next` over line 17 twelve times (four times
  through the `blx`), `next` out of `SumOfSquares` (`POP {pc}`), `step`/`next` over `Expected`, `RDebug::Printf`
  (the import stub, back by lr) and `Check`, `finish`, from `RunL` back into `E32Main`, to `exited normally`.
  Visual Studio's F10 through the same loop on the E7 works too (Marek, 2026-12-20).

## Verified on the 808

2026-12-20, the hello world's Debug build installed, CODA over WLAN, gdb 16.3 of the Arm GNU Toolchain 15.2:

    python -I tools/coda/coda_gdbserver.py 192.168.1.174:1534 svd_hello.exe
    arm-none-eabi-gdb build/belle-gcc14-debug/templates/hello/svd_hello.elf -ex "set remotetimeout 30" -ex "target remote localhost:2222"

- gdb stops first where CODA reported the EXE's load: `0x00000004 in ?? ()` (the thread has not started).
- Works: `break SumOfSquares` (relocated by `qOffsets` alone, at 0x4000a8), `continue`, `bt` to `E32Main`,
  `CallThrdProcEntry`, `RunThread`; `info locals`, `info args`; `next` line by line; `step` into `SumOfSquares`
  (CODA's stop at the callee's second instruction does not disturb gdb); `finish` with `Value returned is $1 = 385`;
  the RDebug lines in gdb's console; `continue` to `[Inferior 1 (Remote target) exited normally]`; detach at the end
  of a batch gdb. A session of break, step, continue to the end took about 5 s.
- gdb warns `could not convert 'main' from the host encoding (CP1252)`: harmless (its charset), to be silenced.
- **The E7** (192.168.1.90:1534, the same day): the same session works the same way (install 8.0 s, break, `bt`,
  `next`, locals, `finish` with 385, the RDebug lines, `exited normally`).

## Panics, CPU exceptions, writes (the 808, 2026-12-20)

With the hello world's `panic` and `crash` arguments (`User::Panic(_L("SVD-HELLO"), 42)`; a write through a null
pointer):

- **A CPU exception**: CODA stops the thread with the reason `Exception` (`A data abort exception has occurred
  accessing 0x0.`): `T0b`, SIGSEGV, at the faulting line with the whole call stack (`Fail` at `*nowhere = 42;` <-
  `RunL` <- `E32Main`). The message goes to gdb's console as well (`CPU exception: ...`). Continuing would run the
  faulting instruction again, so the server ends the program and answers `X0b` (gdb: "Program terminated with signal
  SIGSEGV"), as the system would have ended the thread.
- **A panic**: CODA stops the thread with the reason `Error` (`Thread 0x4af has panicked. Category: SVD-HELLO;
  Reason: 42`), in the system's code that raises it (no call stack of the program's own): `T06`, SIGABRT, the message
  in gdb's console (`panic: ...`). Continuing lets the system end it: `X06`.
- **Continuing with a signal**: gdb continues after a signal with `C<signal>` (and steps with `S<signal>`); the
  server takes them as `c` and `s` (Symbian has no signal to deliver). Unanswered, gdb had stayed "running" and took
  no more commands.
- **Writes**: `set var i = 9` (`M`) and `set $r0 = 0x1234` (`P`), read back from the phone as written.

## Interrupting and ending (the 808, 2026-12-20)

With the hello world waiting (`svd_hello.exe 120`: a line a second, `User::After` between), gdb/MI as MIEngine
drives it:

- **Break All** (`-exec-interrupt`): needs gdb's MI in async mode (`-gdb-set mi-async on`; without it gdb reads no
  command while the program runs and the interrupt comes after the program's end). Then gdb sends 0x03, the server
  suspends the process (`RunControl suspend`), the stop is `T02` (`signal-received`, SIGINT) in the system's code
  where the thread waits (0x804bf40c, `??`: gdb cannot unwind the ROM's frames, so the call stack shows no caller of
  the program's own). `-exec-continue` runs on; a second interrupt works the same way.
- **Stop** (`kill`): gdb sends `vKill` (answered empty, not offered), then `k`; the server ends the program
  (`Processes terminate`), it is gone from CODA's `Processes getChildren`.
- **gdb gone** (killed while the program runs): the server takes the reset connection as gdb's end, ends the
  program and exits with 0.
- **The server gone** (killed): the program is not ended; it runs on by itself (CODA no longer debugs it) and ends
  when it ends. A program stopped at a breakpoint at that moment would stay stopped: end it on the phone or restart
  CODA. Visual Studio's Stop sends gdb's kill first, so this should not happen from the IDE.
- **In Visual Studio** (Marek, 2026-12-20, the 808, `svd_hello.exe 60`): the RDebug lines come one a second, Break
  All stops the program, Continue runs it on, Stop ends it, and the next F5 starts cleanly.
- CODA's `ProgramOutputConsoleLogger` passes every program's RDebug lines, not only the debugged one's: a leftover
  program's lines show in the session too.
