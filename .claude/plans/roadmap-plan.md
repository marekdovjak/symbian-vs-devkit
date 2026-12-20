# The roadmap

What is still to do, phase by phase; each phase ends with something to run. The current phase in detail, the later
ones get their detail when they come. What was learned goes into `.claude/docs`, never here. Why this route:
`.claude/docs/background.md`.

## Status
_Last updated: 2026-12-20_

- **Phase 1 step 1 — the repository**: ✅ Done. README, LICENSE (MIT), CLAUDE.md, `background.md`, this plan; the
  docs hooks (`.claude/hooks/`, taken from `su27-flanker-reborn`) and `.claude/rules/docs-index.md`.
- **Phase 1 step 2 — a native build**: ✅ Done (2026-12-20): both presets build the hello world into `.elf` (DWARF 5
  in Debug), `.exe` and a self-signed `.sisx` on Windows 11, from the command line and from Visual Studio 2026's
  "Open Folder"; `build.md`.
- **Phase 1 step 3 — EKA2L1 natively**: ✅ Done (2026-12-20). The current Windows build with the E7's and the 808's
  firmware runs the hello world from one command (`tools/eka2l1/eka2l1_run.py`); `eka2l1.md`.
- **Backup**: the online sources are backed up (`backup.md`; 22 entries with the Arm GNU Toolchain).
- **Phase 1 step 4 — gdb attached to EKA2L1**: partly; the rest **set aside** (Marek, 2026-12-20: the phone first).
  Breakpoints, the call stack and locals work in gdb 16 against EKA2L1's stub; single step does not (the stub drops
  the connection): `eka2l1.md` "The GDB stub". The way chosen: a proxy of our own between gdb and the stub, built on
  phase 2's RSP server ("Phase 1, the rest" below).
- **Phase 2 — the phones through CODA**: steps 1–2 done (2026-12-20): the hello world installs, runs and stops at a
  breakpoint on the 808 through `tools/coda/coda.py`; CODA's instruction and range steps work (`coda.md`). Step 3
  done: coda-gdbserver debugs the hello world on the 808 from gdb (break, bt, locals, next, step, finish, to the end;
  `gdbserver.md`). Step 4: the install before the session and the IDE configurations (`tools/ide/ide_setup.py`,
  `ide.md`) done: **F5 in Visual Studio debugs the hello world on the 808 and the E7** (Marek, 2026-12-20); calls and
  returns are stepped by breakpoints since CODA's step froze the E7 (`gdbserver.md` "Stepping").
- **Phase 2 step 5 — the docs**: ✅ `docs/setup.md` (public: the PC, the phone, the build, F5, a program of one's own,
  without an IDE, when something goes wrong) and README's status (2026-12-20).
- **Break All and Stop**: ✅ on the 808, through gdb/MI and in Visual Studio (2026-12-20, `gdbserver.md`
  "Interrupting and ending").
- **Panics, CPU exceptions, writes**: ✅ through gdb on the 808 (2026-12-20, `gdbserver.md`).
- **VS Code's F5, a crash and a panic in Visual Studio**: ✅ (Marek, 2026-12-20, `ide.md`). **Phase 2 is done.**
- **Where to go on**: "Phase 1, the rest" (F5 in EKA2L1 through a proxy), or the ideas under "Later, maybe" (Carbide's
  project layout, a project outside this repository, a GUI template).
- **The OpenGL ES 2.0 template** `templates/gles` (`symbian_add_exe` with `LIBRARIES` and `APPLICATION`): ✅ runs on
  the E7 and the 808 (2026-12-20, `build.md`); by eye (the picture, the menu, the keys, the turn) still to check. An
  Avkon template: not yet.
- **CODA over USB**: ✅ on the E7 (2026-12-20, `coda.md` "Over USB"); the 808 in its "Nokia Suite" mode has no
  serial port (its other modes not yet tried).

## Open questions for Marek

- **The second toolchain**: support symbian-platform (through WSL) next to GCC 14.2, or GCC 14.2 alone?
- **The template application**: a console EXE with `RDebug` first (step 2); a GUI/GLES template later?

## Phase 2: coda-gdbserver, the phones (now)

A GDB remote server on `localhost:2222` that drives CODA over WLAN (later USB), so the same IDE configuration debugs
on the E7, 808 and the others: Visual Studio / VS Code -> `arm-none-eabi-gdb` -> coda-gdbserver -> TCF -> CODA.
Reference for behaviour: Qt Creator 2.4.1's `codagdbadapter.cpp` (LGPL, reference only; backed up).

### Step 1 — the TCF client and the phone

- **Work**: take `su27-flanker-reborn`'s `tools/symbian/coda/coda.py` and `symbols.py` (MIT, same author) into
  `tools/coda/`; `hello` against the 808's CODA (`192.168.1.174:1534`, WLAN); install the hello world's `.sisx`
  (`install`), run it (`run`), run it under CODA's debugger (`debug --break`), with the ELF from our build.
- **Check**: the hello world's `RDebug` lines and exit code 0 from the phone; a breakpoint in `SumOfSquares` stops.
- **Known**: the 808's CODA wants the DEBUGGABLE flag (our `elf2e32 --debuggable` sets it); self-signed packages
  need ROMPatcher's InstallServer patch on the phone.

### Step 2 — CODA's stepping

- **Work**: find how CODA steps (`RunControl resume` with a step mode and count, or a step range), from Qt Creator
  2.4.1's `codadevice.cpp`/`codagdbadapter.cpp` and by trying it on the phone; Thumb and ARM code; stepping over a
  `BL`.
- **Check**: a single instruction step and a step over a call, by hand with `coda.py call`.

### Step 3 — the RSP server

- **Work**: `tools/gdb/rsp.py` (packets, checksums, acks, escapes, the server socket), shared later by the EKA2L1
  proxy; `tools/coda/coda_gdbserver.py`: start the program under debug (`Processes start`), the stop at start,
  `qSupported`, `?`, `qOffsets` (the EXE's `CodeAddress` minus 0x8000; data at 0x400000), `qXfer:libraries:read`
  (the other modules from the module load events), `g`/`p` (CODA's registers, big-endian), `G`/`P`, `m`/`M`,
  `Z0`/`z0` (the Thumb bit), `c`, `s` (step 2), interrupt (0x03), threads (`qfThreadInfo`, `H`), `W`/`X` at the end,
  `RDebug` lines as `O` packets, `k`.
- **Check**: gdb on the command line against the 808: `break SumOfSquares`, `continue`, `bt`, `info locals`, `next`,
  `step`, `finish`, `continue` to the end with exit code 0.

### Step 4 — deploy and Visual Studio

- **Work**: install the `.sisx` through CODA before the session (`FileSystem`, `SymbianInstall`, only when it
  changed); `launch.vs.json` (and `.vscode/launch.json`): `cppdbg`, `MIMode: gdb`, `miDebuggerPath` (the Arm GNU
  Toolchain's gdb), `miDebuggerServerAddress: localhost:2222`, the program's ELF; a pre-launch step that starts the
  server. VisualGDB (installed on Marek's PC) as a possible alternative.
- **Check**: F5 in Visual Studio stops at a breakpoint in the hello world on the 808 and the E7; step, locals, watch,
  call stack, continue to the end.

### Step 5 — the docs

`.claude/docs/coda.md` (the server, CODA's behaviour), `docs/setup.md` (public: what to install, the phone's side:
CODA, ROMPatcher, WLAN), README's status.

## Phase 1, the rest: EKA2L1 in Visual Studio

- **A proxy between gdb and EKA2L1's stub** on phase 2's `rsp.py`: single step done by the proxy (the next
  instruction's address from the registers and memory, ARM and Thumb, a temporary breakpoint, `continue`), and
  `qOffsets` from the EXE's address in the emulator's log (`eka2l1.md`).
- **Visual Studio**: the same launch configuration as the phones, the emulator started with the program before the
  session, `localhost` and the proxy's port.
- Maybe: report the stepping bug to EKA2L1, or fix it there.

## Phase 3: packaging, signing, release

Release presets (`-O2`, no DWARF in the package), the self-signed release package, the UID and capability checks;
deploy and run from Visual Studio without debugging; optionally a Docker image for CI builds (Linux, the SDK mounted,
never inside the image).

## Later, maybe

- **Carbide's project layout in Open Folder** (Marek, 2026-12-20): a CMake function that reads `group/bld.inf` and
  the `.mmp` files (TARGET, TARGETTYPE, UID, SOURCEPATH/SOURCE, USERINCLUDE/SYSTEMINCLUDE, LIBRARY, CAPABILITY,
  EPOCSTACKSIZE) and builds them with `symbian_add_exe`, using the project's own `.pkg` instead of the generated
  one, so an existing Carbide project opens in Visual Studio without being rewritten.
- **A new project outside this repository**: one command that makes a folder with its CMake files, presets and the
  IDE configurations, using this repository's toolchain, module and tools.

- An Avkon (classic UI) template; a caption and an icon in the menu (a localisable resource, `mifconv`).
