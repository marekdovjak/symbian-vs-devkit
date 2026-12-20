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
