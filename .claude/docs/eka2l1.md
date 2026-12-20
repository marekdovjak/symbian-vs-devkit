# EKA2L1 on Windows 11

## Overview

EKA2L1, the Symbian emulator, runs natively on Windows 11 with a phone's own firmware and runs this project's builds
(the real ARM code). **Verified** 2026-12-20: the hello world installed and ran on the E7 (RM-626 111.040.1511) and
the 808 (RM-807 113.010.1508) profiles, its `RDebug` lines read from the emulator's log, started by one command.

## Scope

Setting up EKA2L1 on Windows, its firmware, and running a package in it from the command line. Not its GDB stub and
not the debugger (the plan's steps 4–6), not the build (`build.md`).

## Key Files

- `tools/eka2l1/eka2l1_run.py`: installs a package, runs one program, prints its debug output.
- `tools/eka2l1/`

## Setting it up (never in the repository)

- **The emulator**: the Windows build of the `continous` release of github.com/EKA2L1/EKA2L1
  (`EKA2L1-Windows-x86_64.zip`, rebuilt upstream on every push; the one verified: commit `cb22188`, 2026-12-18),
  unpacked into `C:\Symbian\eka2l1` (`EKA2L1_DIR` for another folder). It runs from its folder: on Windows it keeps
  `config.yml`, `data/` (devices, ROMs, drives) and `EKA2L1.log` there, not in AppData.
- **Firmware**: a phone's official firmware (the `.vpl` with its `.fpsx`, `.dcp`, `_signature.bin`), unpacked
  outside the repository (`C:\Symbian\firmware\<phone>`); installed through the emulator's window only (File,
  Install device, from a VPL; the command line has no option for it). The two installed:
  E7 `RM626_059D0S6_111.040.1511_015.vpl` and 808 `RM807_059P6W4_113.010.1508_012.vpl` (Euro 1 languages).
  Self-extracting `.exe` firmware packages are ZIP archives: open them with 7-Zip, never run them.
- **Installed devices** are listed in `data/devices.yml` (`firmcode:` per device, in order) and by
  `eka2l1_qt.exe --listdevices`.

## Running a package

- `python -I tools/eka2l1/eka2l1_run.py build/belle-gcc14-debug/templates/hello/svd_hello.sisx [--device RM-807]`
  prints the device, the program's `RDebug` lines and how the emulator ended; it ends with 0 when the program ran to
  its end.
- **The command line** of `eka2l1_qt.exe` (run in its folder): `--install <sis>`, `--run <path, name or UID>`
  (`--app`, `-a`), `--listdevices`, `--listapp`, `--device <firmware code>`, `--debug-control-port <port>` (a
  loopback HTTP control API, not used yet); `--help` prints them.
- **Traps** (each seen):
  - `--install` puts a package's `!:` files on drive **E:** (`data/drives/e`), so the program is
    `E:\sys\bin\NAME.exe`; `--run C:\sys\bin\NAME.exe` fails with "Unable to launch process".
  - `--device RM-626` does not take effect: the log still says "Device being used" with `config.yml`'s device. The
    runner sets `device:` in `config.yml` to the device's index in `data/devices.yml` instead.
  - `RDebug` output is logged under `Emulated.Stdout`, which the default `log-filter` turns off; the runner changes
    it to `Emulated.Stdout:trace` in `config.yml`.
  - The emulator ends by itself when the program started with `--run` ends; when the program cannot be started, the
    window stays open (the runner ends it at the timeout).
  - `EKA2L1.log` is written anew at every start.
- A program without a registration resource (the hello world) has no icon in the emulator's menu; it is started by
  its path.

## The GDB stub (phase 1 step 4)

**Verified** 2026-12-20 with the hello world on the E7 profile, EKA2L1 `cb22188`.

- **On**: `config.yml` `enable-gdb-stub: true` (port `gdb-port`, 24689). The program started with `--run` then waits,
  stopped before its first instruction, until gdb connects; with the stub on, `eka2l1_run.py` would wait for gdb too,
  so the stub is off unless a debug session needs it. `detach` is not supported: a session ends with `kill`.
- **The gdb**: the Arm GNU Toolchain 15.2's `arm-none-eabi-gdb` (gdb 16.3, XML support, no Python), unpacked into
  `C:\Symbian\arm-gnu-toolchain-15.2` (its ZIP has no top folder). Not usable: GCCE4Symbian's
  `arm-none-symbianelf-gdb` 10.2 (no XML: "Truncated register 16 in remote 'g' packet", no library list) and the
  toolchain's `arm-none-eabi-gdb-py` (needs Python 3.8's `python38.dll`). VisualGDB's `arm-none-eabi-gdb` 9.2 works
  as far as breakpoints but hits an internal error when stepping.
- **What the stub does** (`src/emu/gdbstub/src/gdbstub.cpp`): `g`/`G`/`p`/`P` registers, `m`/`M` memory, `Z0`-`Z4`
  breakpoints and watchpoints, `c`, `s`, `H`, threads (`qXfer:threads:read`), the target description and
  `qXfer:libraries:read` (each loaded module with its code and data address). It leaves the program's own EXE out of
  the library list and does not answer `qOffsets`, so gdb does not know where the EXE runs.
- **Where the EXE runs**: the emulator logs it, `svd_hello.exe (UID3=0xE7DE0001) runtime code: 0x81ea4000`, when
  `log-filter` has `Kernel:Info` (the default `Kernel:Warn` hides it); the same address on every run. The symbols:
  `add-symbol-file svd_hello.elf 0x81ea4000 -s .bss 0x400000` (the ELF's text is linked at 0x8000, its data at
  0x400000, where the emulator runs it too).
- **Works**: `target remote localhost:24689` (with `set remotetimeout 200`), breakpoints on functions, the call stack
  with source lines and arguments (`Check (aCount=10)` <- `RunL` <- `E32Main` <- `CallThrdProcEntry` <- `RunThread`),
  locals, `continue` to the next breakpoint, `kill`.
- **Does not work: single step.** At gdb's first `s` packet the stub closes the connection ("Exception condition
  detected on fd") and the program runs to its end, so `next`, `step` and `stepi` fail. Not reported in EKA2L1's
  issues (searched 2026-12-20); `step()` in the stub has a TODO. `arm-none-eabi-gdb` cannot step by itself with
  breakpoints instead: it has no OS ABI with software single-step (only none and PikeOS).
