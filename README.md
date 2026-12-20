# symbian-vs-devkit

Build and debug Symbian Anna/Belle applications natively on Windows 11, from Visual Studio (and VS Code), without a
Windows 7 virtual machine.

The idea: every debug target speaks the GDB remote protocol, so one `gdb` and one IDE configuration serve them all.

```
Visual Studio / VS Code ──MIEngine──> arm-none-eabi-gdb ──GDB remote──┬──> EKA2L1 (its GDB stub)
                                                                       └──> coda-gdbserver ──TCF──> CODA on the phone
```

**Status: phase 1.** A hello world builds natively on Windows 11 (GCC 14.2, CMake presets, a self-signed `.sisx`) and runs in EKA2L1 from one command; next: gdb + Visual Studio. Plan: `.claude/plans/roadmap-plan.md`; the build: `.claude/docs/build.md`.
What is known and why this route: `.claude/docs/background.md`.

Nokia's SDKs, phone firmware and signing keys are never part of this repository: each developer brings their own.

License: MIT.
