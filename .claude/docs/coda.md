# CODA: the phones' debug agent

CODA is the debug agent on Symbian Belle phones; it speaks TCF over WLAN (TCP) or USB. This project reaches it from
Windows 11 with a small client of its own and, in phase 2, a GDB remote server on top of it
(`.claude/plans/roadmap-plan.md`). Background: `background.md` (GDB vs TCF).

## Key Files

- `tools/coda/coda.py` — the console client (taken from `su27-flanker-reborn`, MIT, same author): `hello`, `put`,
  `get`, `size`, `remove`, `install`, `run`, `debug`, `call` (one raw command); `-h` lists them, `-v` shows every
  message.
- `tools/coda/serial_link.py` — CODA over USB: the phone's serial port opened through the Windows API (no
  pyserial), with the socket methods `coda.py` uses; `coda.py` and coda-gdbserver take `COMn` where they take
  `HOST:PORT`. `tests/test_serial_link.py` tests its framing.
- `tools/coda/symbols.py` — function names for code addresses from the build's ELF (symbol table, no DWARF), used by
  `coda.py debug` for stack traces.

## The phones

- **Nokia 808** (Belle FP1): CODA on WLAN at `192.168.1.174:1534` (Marek's network, 2026-12-20). `hello` answers with
  the services ZeroCopy, DebugSessionControl, SymbianOSData, SymbianInstall, FileSystem, Breakpoints, Memory,
  RunControl, Settings, Registers, Processes, Control, Echo, Logging, Locator.
- **Nokia E7** (Anna/Belle): CODA on WLAN at `192.168.1.90:1534` (2026-12-20), the same services as the 808's.
- **Self-signed packages** install only while ROMPatcher's InstallServer patch is on; after a restart it is off until
  ROMPatcher applies it again, and `install` fails with "Certificate is invalid or expired, or the phone's clock may
  be different ...". The 808's CODA debugs only executables with the DEBUGGABLE flag (`elf2e32 --debuggable`, set by
  `symbian_add_exe`).

## Over USB

- **The port**: a phone in PC Suite mode gives Windows, with Nokia's USB drivers (on Marek's PC: the `NMWCD`
  devices), a serial port "Nokia E7-00 USB Serial Port (COM3)" (the `IF_JAVACOMM` interface). In "Media transfer"
  mode (MTP, the 808 as `USB\VID_0421&PID_05D1`) there is none. CODA's own connection must be set to USB.
- **The framing** (Qt Creator 2.4.1's `codadevice.cpp`, LGPL, reference only): each TCF message (without the 03 01
  that ends it over TCP) in a frame `01 92 <length, 2 bytes big-endian> <message>`; protocols 0x90-0x95 other than
  0x92 are not CODA's. A message of 1022 bytes or more goes in frames of 1 KB whose payload starts `FE n` (the first)
  or `00 n` (the others), n the number of frames still to come. The client starts with a ping (`FC 1F`), the phone
  answers with a pong (`FC F1` and its version), then the client says Locator Hello.
- **Verified** (2026-12-20, the E7 in PC Suite mode, CODA set to USB, COM3): `coda.py COM3 hello` (the services
  without ZeroCopy), the hello world installed through coda-gdbserver in 7.3 s (the file copy in chunked messages
  works), then the whole gdb stepping session as over WLAN, to `exited normally`, 16 s in all.
- **The 808 in "Nokia Suite" mode** stays one MTP-only device (`USB\VID_0421&PID_05D1`, class 06, `wpdmtp`): no
  serial port, so no CODA over USB on it yet; its other modes not yet tried. A running VirtualBox VM did not hold it
  (`VBoxManage list usbhost`: Busy, the host's), but a VM with a USB filter for Nokia would.
- **Waiting**: a serial port cannot be selected together with gdb's socket on Windows, so coda-gdbserver waits on
  CODA by itself, 0.1 s at a time, and looks for gdb's interrupt in between (over WLAN too).

## Running and stepping on the 808

**Verified** 2026-12-20 on the 808 with the hello world's Debug build (`svd_hello.sisx`, self-signed, ROMPatcher on).

- `coda.py install` then `coda.py debug svd_hello.exe --symbols svd_hello.elf --break SumOfSquares`: the program's
  code loads at **0x00400000** (CODA's module event `CodeAddress`), breakpoints stop in Thumb code (CPSR's T bit),
  the `RDebug` lines come as `Logging writeln` events, exit code 0.
- CODA's own setting "breakpoint mode" (UseKBA or Use CodeModifier) was left as it was on the phone; which of the two
  was on is not recorded, and the other was not tried.
- **`RunControl resume`** takes the thread's context id (`p927.t928`), a mode, a count and for the range modes a
  fourth argument `{"RANGE_START": a, "RANGE_END": b}`; each step ends with the `RunControl contextSuspended` event
  with the reason `Step`. On the 808 (modes from Qt Creator 2.4.1's `codamessage.h`, LGPL, reference only):

  | mode | what | on the 808 |
  |---|---|---|
  | 0 | resume | works |
  | 1 | step over, one instruction | works; over a Thumb `BL` it stops at the instruction after it |
  | 2 | step into, one instruction | works (Thumb, 2 bytes a step); into a `BL` it stops at the callee's **second** instruction (`SumOfSquares+0x2`: the first has run) |
  | 3, 4 | step over/into a line | "Unsupported command" (code 23) |
  | 5 | step out | "Unsupported command" |
  | 12, 13 | step over/into while the pc is in [start, end) | works: stops at `end` |

  So a GDB server answers `s` with mode 2 and count 1, and can answer gdb's range stepping (`vCont;r`) with mode 12
  or 13; step out is gdb's own (a breakpoint at the return address).
