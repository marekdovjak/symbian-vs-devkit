# The roadmap

What is still to do, phase by phase; each phase ends with something to run. Phase 1 in detail, the later ones get
their detail when they come. What was learned goes into `.claude/docs`, never here. Why this route:
`.claude/docs/background.md`.

## Status
_Last updated: 2026-12-20_

- **Phase 1 step 1 — the repository**: ✅ Done. README, LICENSE (MIT), CLAUDE.md, `background.md`, this plan; the
  docs hooks (`.claude/hooks/`, taken from `su27-flanker-reborn`) and `.claude/rules/docs-index.md`.
- **Phase 1 step 2 — a native build**: ✅ Done from the command line (2026-12-20): both presets build the hello world
  into `.elf` (DWARF 5 in Debug), `.exe` and a self-signed `.sisx` on Windows 11; `build.md`. Visual Studio 2026's
  "Open Folder" builds it too (Marek, 2026-12-20). Still to check: the `.sisx` on a phone (it runs in EKA2L1).
- **Phase 1 step 3 — EKA2L1 natively**: ✅ Done (2026-12-20). The current Windows build with the E7's and the 808's
  firmware runs the hello world from one command (`tools/eka2l1/eka2l1_run.py`); `eka2l1.md`.
- **Backup**: the online sources are backed up (`backup.md`; 22 entries with the Arm GNU Toolchain).
- **Phase 1 step 4 — gdb attached**: partly. Breakpoints, the call stack and locals work in gdb 16 against EKA2L1's stub;
  single step does not (the stub drops the connection): `eka2l1.md` "The GDB stub". The way around it: to decide.
- **Phase 1 steps 5–7**: not started.

## Open questions for Marek

- **The second toolchain**: support symbian-platform (through WSL) next to GCC 14.2, or GCC 14.2 alone?
- **The template application**: a console EXE with `RDebug` first (step 2); a GUI/GLES template later?

## Phase 1: EKA2L1 + gdb + Visual Studio

The goal: in Visual Studio on Windows 11, open the folder, build a hello world for Belle, press F5, and stop at a
breakpoint in its source in EKA2L1 running the E7's firmware; step, see locals and the call stack. No VM, no WSL.

### Step 2 — a native build on Windows 11

- **Goal**: GCC 14.2 (GCCE4Symbian, Win32) with the Belle SDK's headers, libraries and tools builds a hello world
  into a self-signed `.sisx` and an `.elf` with DWARF, on Windows 11 itself.
- **Work**:
  - The toolchain and SDK found through variables (`SYMBIAN_GCC`, `SYMBIAN_SDK`), never in the repository. The SDK:
    the Qt SDK's Belle target unpacked into `C:\Symbian\SymbianSR1Qt474` (decided 2026-12-20, `background.md`).
  - GCC 14.2 for Win32 (GCCE4Symbian `gcc-14.2.0_win32.zip`): find the copy the Windows 7 VM used (its shared
    folder `Z:\gcce4symbian`) or download it again.
  - The SDK header fixes as `su27-flanker-reborn`'s `fix-gcce4symbian-headers.ps1` does them (into a copy, the SDK
    never written).
  - CMake: a toolchain file (`cmake/symbian-gcce.cmake`), `CMakePresets.json` (debug: `-g -O0`, DWARF 4 or 5),
    custom steps for `elf2e32`, `makesis`, `signsis` (a self-signed key made once outside the repository).
  - `templates/hello`: an EXE, UID in the test range, no capabilities, `RDebug` lines in a few nested calls (something
    to step through), a local variable or two.
- **Check**: Visual Studio "Open Folder" builds the preset; `arm-none-symbianelf-readelf --debug-dump=info` shows the
  DWARF; the `.sisx` installs on the E7.
- **Risk**: the SDK's Win32 tools start on Windows 11, but they have not converted or packaged anything yet; else
  symbian-platform's equivalents through WSL as the fallback. The Qt SDK's Belle target may differ from the Nokia
  Belle SDK 1.0 that `su27-flanker-reborn` proved GCC 14.2 with (the header fixes may need adjusting).

### Step 3 — EKA2L1 natively on Windows 11

- **Goal**: a current Windows build of EKA2L1 runs the E7's firmware and the hello world from the command line.
- **Work**: take the newest Windows build (GitHub Actions artifact, else the `continous` release, else build it with
  MSVC); install the E7 firmware (VPL/fpsx) through its UI; find its command line for installing a package and
  starting a program (the WSL build has `--install`, `--run`); where its `config.yml` and logs live on Windows.
- **Check**: the hello world's `RDebug` lines in the emulator's log, started by one command.

### Step 4 — gdb attached to EKA2L1

- **Goal**: `arm-none-eabi-gdb` (Arm GNU Toolchain for Windows, with Python) is connected to EKA2L1's stub.
- **Work**: `enable-gdb-stub: true`, `gdb-port`; `set remotetimeout 200`, `target remote localhost:24689`; read
  registers and memory, continue, interrupt (Ctrl+C); see what the stub answers (`qSupported`, threads,
  `qXfer:libraries`, `vCont`, single step, hardware vs software breakpoints).
- **Check**: a session log of gdb against the stub; the stub's abilities written into a doc.

### Step 5 — the symbols at the right addresses

- **Goal**: `break E32Main`, `next`, `bt`, `info locals` work in the hello world's source, in gdb on the command line.
- **Work**: find where the hello world's code and data were loaded; three ways, the first that works wins:
  1. the stub reports libraries (`qXfer:libraries:read`) and gdb relocates by itself;
  2. the emulator's log gives the code (and data) base: a gdb Python helper (`tools/gdb/symbian.py`, a command such as
     `symbian-load <elf>`) runs `add-symbol-file` with the sections' addresses;
  3. the debug build stops itself at start (a `bkpt` before `E32Main`'s body): the helper computes the base from the
     stop's `pc` and that instruction's address in the ELF.
  Thumb vs ARM (`set arm fallback-mode`), the ELF's text at 0x8000 and its data segment.
- **Check**: a breakpoint in a nested function stops there, the call stack shows its callers by name, locals have
  their values.

### Step 6 — Visual Studio (and VS Code)

- **Goal**: F5 in Visual Studio builds, installs and starts the hello world in EKA2L1 and stops at the breakpoints set
  in the editor.
- **Work**: `.vs/launch.vs.json` is local, so a tracked template (`templates/launch.vs.json`) with `type: cppdbg`,
  `MIMode: gdb`, `miDebuggerPath`, `miDebuggerServerAddress: localhost:24689`, `setupCommands` (timeout, the helper,
  the symbols); a pre-launch task that installs the package and starts the emulator with the program; the same as
  `.vscode/launch.json` and `tasks.json`.
- **Check**: in both IDEs: a breakpoint, step over and into, locals, watch, the call stack, continue to the end, and
  the emulator closed after the session.

### Step 7 — the docs and phase 1's end

- `docs/setup.md` (public): what to install (Visual Studio, GCCE4Symbian, the Arm GNU Toolchain's gdb, EKA2L1, Python)
  and what each developer brings (the SDK, a phone's firmware); the steps to F5. `.claude/docs` updated with what was
  learned (the stub's abilities, the relocation). README's status.

## Phase 2: coda-gdbserver, the phones

A GDB remote server on `localhost:2222` that drives CODA over WLAN (later USB), so the same IDE configuration debugs
on the E7, 808 and the others. Its TCF half from `su27-flanker-reborn`'s `coda.py` (MIT, same author): start under
debug, module load events with their `CodeAddress`, registers (big-endian), memory, breakpoints (Thumb bit), resume,
terminate, `RDebug` lines. New: the RSP half (`qSupported`, `?`, `g`/`p`/`G`, `m`/`M`, `Z0`/`z0`, `c`/`vCont`,
`qXfer:libraries:read` so gdb relocates the modules itself, threads, `W`/`X` at the end), single step (CODA's
`RunControl resume` modes: to be found), `RDebug` lines to the IDE's output. Reference for behaviour: Qt Creator
2.4.1's `codagdbadapter.cpp`. Deploy before the debug: copy and install the `.sisx` through CODA (`FileSystem`,
`SymbianInstall`), the DEBUGGABLE flag for the 808.

## Phase 3: packaging, signing, release

Release presets (`-O2`, no DWARF in the package), the self-signed release package, the UID and capability checks;
deploy and run from Visual Studio without debugging; optionally a Docker image for CI builds (Linux, the SDK mounted,
never inside the image).

## Later, maybe

- Teach EKA2L1's stub to report libraries (`qXfer:libraries:read`) and offer it upstream, if step 5 needs a workaround.
- USB instead of WLAN for CODA (the Nokia serial driver on Windows 11).
- A GUI (Avkon) and an EGL/GLES 2.0 template.
