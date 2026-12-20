# symbian-vs-devkit

Build and debug Symbian Anna/Belle applications natively on Windows 11, from Visual Studio (and VS Code), without a
Windows 7 virtual machine.

The idea: every debug target speaks the GDB remote protocol, so one `gdb` and one IDE configuration serve them all.

```
Visual Studio / VS Code ──MIEngine──> arm-none-eabi-gdb ──GDB remote──┬──> EKA2L1 (its GDB stub)
                                                                       └──> coda-gdbserver ──TCF──> CODA on the phone
```

**Status: F5 in Visual Studio (and VS Code) debugs on the phone.** A hello world builds natively on Windows 11 (GCC 14.2, CMake
presets, a self-signed `.sisx`); F5 in Visual Studio installs it on a Nokia 808 or E7 through CODA over WLAN, starts
it and stops at its breakpoints: step, locals, call stack, its `RDebug` lines (`tools/coda/coda_gdbserver.py`,
`tools/ide/ide_setup.py`). It runs in EKA2L1 too; debugging there lacks single step for now.

**Start here: [docs/setup.md](docs/setup.md)**: what to install, the phone's side, the build, F5, your own program.

The project's notes: the plan `.claude/plans/roadmap-plan.md`; the build `.claude/docs/build.md`; the IDE
`.claude/docs/ide.md`; the server `.claude/docs/gdbserver.md`.
What is known and why this route: `.claude/docs/background.md`.

Nokia's SDKs, phone firmware and signing keys are never part of this repository: each developer brings their own.

License: MIT.
