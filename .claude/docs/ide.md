# Debugging from Visual Studio and VS Code

Both IDEs debug through Microsoft's MIEngine (`cppdbg`) driving `arm-none-eabi-gdb` over gdb/MI; MIEngine starts
coda-gdbserver itself (`debugServerPath`), waits for its line "waiting for gdb" (`serverStarted`), then connects gdb
to it (`miDebuggerServerAddress`). The server: `gdbserver.md`; CODA: `coda.md`.

## Key Files

- `tools/ide/ide_setup.py` — writes `.vs/launch.vs.json` (Visual Studio's Open Folder) and `.vscode/launch.json`
  (VS Code, the C/C++ extension) with one configuration per `symbian_add_exe` of the repository:
  `python -I tools/ide/ide_setup.py --phone 808=192.168.1.174:1534 --phone E7=192.168.1.90:1534 [--preset ...]
  [--gdb ...] [--port 2222] [--args crash --args panic]`: one configuration per program and phone (`Symbian:
  svd_hello on the E7 (...)`), and with each `--args [PROGRAM:]ARGUMENTS` one more that starts the program (every
  one, or only PROGRAM) with those command-line arguments (`--args svd_hello:crash`: `Symbian: svd_hello crash on
  the E7 (...)`). A phone over USB is `--phone "E7 USB=COM3"`.
  Configurations named `Symbian: ...` are replaced, others kept. Both files are local (the phone's address, this
  PC's paths; `.vs/` and `.vscode/` are ignored by git): each developer runs the script once, again when the phone's
  address changes or a program is added.

## A configuration

- `type: cppdbg`, `MIMode: gdb`, `miDebuggerPath` the Arm GNU Toolchain's gdb (`SYMBIAN_GDB` or
  `C:\Symbian\arm-gnu-toolchain-15.2\bin\arm-none-eabi-gdb.exe`), `program` the build's ELF (absolute).
- Visual Studio: `project: CMakeLists.txt`, `projectTarget: "svd_hello.elf (templates\hello\svd_hello.elf)"` (the
  target's artifact as CMake's file API names it): F5 builds the target first.
- `debugServerPath` this PC's Python (`sys.executable` of the script's run), `debugServerArgs`
  `-I tools/coda/coda_gdbserver.py PHONE NAME.exe --install NAME.sisx --listen 127.0.0.1:2222`: the package is
  installed only when it changed (`NAME.sisx.installed` beside it), `serverLaunchTimeout` 120 s for the install.
- `launchCompleteCommand: exec-continue` (the program is started already, stopped at its load);
  `setupCommands`: `set remotetimeout 30`.

## Verified

- **gdb/MI as MIEngine drives it** (2026-12-20, the 808): `-file-exec-and-symbols`, `-target-select remote`,
  `-break-insert -f hello.cpp:17`, `-exec-continue` to the breakpoint, `-stack-list-frames`,
  `-stack-list-variables` (`i`, `sum`, `square`, `aCount`), `-exec-next` twice, `-exec-continue` to
  `*stopped,reason="exited-normally"`; the RDebug lines come as target output (`@"svd_hello: ..."`). The install
  took 4.3 s.
- **Break All, Continue, Stop** in Visual Studio work on the 808, the program's RDebug lines show while it runs
  (Marek, 2026-12-20; `gdbserver.md` "Interrupting and ending").
- **Visual Studio's F5** (Visual Studio 2026, Open Folder, Marek, 2026-12-20): works on the 808 with the generated
  `launch.vs.json`: the configuration is in Select Startup Item, F5 builds, installs, starts and stops at the
  breakpoint.
- **VS Code's F5** (the C/C++ extension, the generated `launch.json`; Marek, 2026-12-20): stops at a breakpoint on
  the 808, F10, Variables, the RDebug lines in the Debug Console, Continue to the end.
- **A crash and a panic in Visual Studio** (`--args crash`, `--args panic`; Marek, 2026-12-20): the crash stops at
  its line with its call stack, the panic in the system's code, each with the system's message in Output; Continue
  ends the program. The E7 from Visual Studio works too (F10 through `SumOfSquares`' loop, Marek, 2026-12-20).
