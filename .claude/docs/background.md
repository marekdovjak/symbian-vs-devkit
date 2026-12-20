# Background: building and debugging Symbian on Windows 11

## Overview

What this project builds on, as researched on 2026-12-20, and why the route is "everything through GDB". Facts marked
**verified** were checked against the source or a running system; the rest is from documentation or reports and
still to be proven by the plan's steps.

## Scope

The host side of Symbian Anna/Belle development on Windows 11: compilers, packaging and signing, the emulator, the
debug agents and the IDE. Not Symbian itself on new hardware (set aside by Marek, 2026-12-20).

## GDB and TCF: two protocols for the same job

- **The GDB remote protocol** (RSP) is small: read/write registers (`g`, `p`, `G`), read/write memory (`m`, `M`),
  breakpoints (`Z0`/`z0`), continue and step (`c`, `s`, `vCont`), the stop reason (`?`, `T05`), threads
  (`qfThreadInfo`), libraries (`qXfer:libraries:read`). All the hard work stays in `gdb` on the PC: DWARF, unwinding,
  expressions. Visual Studio and VS Code (both through MIEngine, `cppdbg`), CLion and the command line speak to `gdb`.
- **TCF** (Eclipse's Target Communication Framework) is what CODA speaks: services (`Locator`, `RunControl`,
  `Registers`, `Memory`, `Breakpoints`, `Processes`, `FileSystem`, `SymbianOSData`, `SymbianInstall`, `Logging`),
  commands with JSON arguments, events. Only Carbide.c++ 3.x (through EDC) and Qt Creator 2.x speak it.
- **Hence the route**: one bridge from RSP to TCF (phase 2) instead of a debugger plugin per IDE. A plugin that spoke
  TCF itself would have to read DWARF, unwind stacks and evaluate expressions on its own, and Visual Studio could not
  use it.

## Sources that exist

- **Qt Creator 2.4.1** (LGPL; tag `v2.4.1` of github.com/qt-creator/qt-creator, **verified**):
  `src/plugins/debugger/gdb/codagdbadapter.cpp` (about 1650 lines) is exactly an RSP server on a local TCP port that
  translates to CODA; `src/shared/symbianutils/codadevice.cpp` and `codamessage.cpp` are its TCF client. Its notes:
  CODA does not report thread creation; a stop may come in another thread; in 2010 breakpoints did not trigger in
  threads other than the main one. A reference for behaviour only (license).
- **App TRK**, the older on-phone agent, whole source under EPL: github.com/SymbianSource/
  `oss.FCL.sftools.dev.devicedbgsrvs`, `dbgagents/trkagent` (**verified**).
- **Carbide.c++** under EPL: `oss.FCL.sftools.dev.ide.carbidecpp` (`debuggercdi` with TRK support,
  `connectivity/com.nokia.tcf` with a native TCF library) (**verified**). Carbide 3.x's debugger **EDC** is archived at
  eclipse.googlesource.com/cdt/org.eclipse.cdt.edc (EPL, obsolete).
- **CODA itself**: its Symbian layer was not found published. It was built on Eclipse's reference TCF agent (public).
  Not needed: CODA 1.0.6 (`public_coda_installer_1-0-6_build1_signed.sis`, Nokia-signed) runs on Anna/Belle phones.
- **The SDK's emulator** (`epoc.exe`, WINSCW) is Symbian built for x86 as one Win32 process; its kernel's Win32 parts
  are open (`oss.FCL.sf.os.kernelhwsrv`: `kernel/eka/nkern/win32`, `memmodel/emul/win32`, `euser/epoc/win32`)
  (**verified**). Not pursued: Symbian^3-era only (no Belle), CodeWarrior's closed compiler, C++03 code only, x86 code
  that hides ARM-only faults, and its debug information is not PDB.

## Toolchains on Windows 11

- **GCCE4Symbian** (SourceForge `gcce4symbian`): GCC 14.2 and 15.2 for `arm-none-symbianelf`, built for Win32, with
  binutils 2.29.1 (binutils dropped Symbian after 2.35). Runs natively. Needs the Belle SDK's headers and libraries and
  its tools (`elf2e32`, `makesis`, `signsis`); `su27-flanker-reborn` proved it in the Windows 7 VM (C++20; two SDK
  headers need fixes: its `fix-gcce4symbian-headers.ps1`). **Verified** natively on Windows 11 on 2026-12-20 with the
  Qt SDK's Belle target: `build.md`.
- **symbian-platform** (github.com/hpnkv/symbian-platform, Apache-2.0, v0.3.0 of 2026-10-08): Clang/LLD, C++20,
  CMake, its own headers, import libraries, E32 conversion, SIS packaging and signing, and an EKA2L1 build. Hosts only
  Linux and macOS (releases have no Windows asset): on Windows 11 through WSL. Proven by `su27-flanker-reborn`.
- **The SDK on Windows 11** (decided 2026-12-20): not the Nokia Belle SDK 1.0's installer (InstallShield, wants
  Perl), but the Qt SDK 1.2.1's Belle target `Belle_SDK_for_QtSDK_v1.2.1_SymbianSR1Qt474.7z` (80 MB, from Marek's own
  archive of Symbian dev tools), a plain `epoc32` tree unpacked with 7-Zip into `C:\Symbian\SymbianSR1Qt474` (673 MB;
  a path without spaces). It has the headers (`gcce/gcce.h`, `egl/`, `gles2/`), the ARMv5 import libraries
  (`euser.dso`, `libc.dso`, `libEGL.dso`, `libGLESv2.dso`), the startup libraries (`eexe.lib`, `usrt*.lib` in
  `udeb`/`urel`) and the tools. **Verified** 2026-12-20: `elf2e32.exe` (V2.4), `makesis.exe` (5.3.0.0) and
  `signsis.exe` start natively on Windows 11. The same archive has CODA 1.0.6, App TRK packages, the Belle FP2
  plugin, Carbide.c++ 2.7 and 3.2 installers and CodeSourcery's GCC 4.6 for `arm-none-symbianelf` (mingw32).
- **The official toolchain** (GCCE 4.4, Perl 5.6.1, Carbide.c++) stops at C++03 and is what the Windows 7 VM is for.

## EKA2L1 and its GDB stub

- github.com/EKA2L1/EKA2L1 (GPL-3.0), active (last push 2026-12-18). Windows builds: the `continous` release
  (`EKA2L1-Windows-x86_64.zip`, 2024-04-10) and newer GitHub Actions artifacts.
- Runs the real ARM build on a real phone's firmware (Marek's E7 Belle works; firmware never in the repository).
- **GDB stub** (its docs of 2021, not tried yet): `config.yml` `enable-gdb-stub: true`, port `gdb-port` (default
  24689); the emulator waits for a connection after start; it debugs the whole system; software breakpoints; faults
  reported. An application's code base is found by searching its name in the emulator's log. Recommended gdb settings:
  `set remotetimeout 200`, `set arm fallback-mode thumb` for Thumb code, `target remote localhost:24689`.
- The open part is the symbols: a non-ROM program's code (and data) is loaded at addresses of the emulator's choice,
  so `gdb` must be told where (phase 1, step 5).

## Signing and installing

- Self-signed packages carry only user-grantable capabilities (NetworkServices, LocalServices, ReadUserData,
  WriteUserData, Location, UserEnvironment) and a UID of the test range `0xE0000000`-`0xEFFFFFFF`. Symbian Signed and
  the Nokia Store are gone since 2014. Marek's phones have ROMPatcher with the InstallServer patch (and Open4All).
- The 808's CODA refuses images without the DEBUGGABLE flag (0x800); `su27-flanker-reborn` has
  `tools/symbian/e32_debuggable.py`.
