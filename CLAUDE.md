# symbian-vs-devkit

Build and debug Symbian Anna/Belle applications natively on Windows 11 from Visual Studio (VS Code as well), without
the Windows 7 VM. Every debug target is reached through the GDB remote protocol: EKA2L1's own GDB stub first, later a
bridge of our own from GDB to CODA (TCF) on the phones. Public under MIT (later on GitHub).

**Status: phase 2 done, the phones through CODA.** F5 in Visual Studio and VS Code debugs on the 808 and the E7 (`.claude/docs/ide.md`); the native build works (`.claude/docs/build.md`), EKA2L1 runs it (`.claude/docs/eka2l1.md`); gdb against EKA2L1 lacks single step (set aside). Plan (`.claude/plans/roadmap-plan.md`).

## Where the knowledge lives

- `.claude/docs/background.md`: the research behind this project: GDB vs TCF, which sources exist (Qt Creator 2.4.1,
  Carbide.c++, App TRK, EDC, the emulator's kernel), the toolchains, EKA2L1's GDB stub, signing.
- `.claude/docs/build.md`: the native build (toolchain, CMake, presets, packaging, signing). `.claude/docs/backup.md`:
  the backup of the online sources.
- `.claude/plans/roadmap-plan.md`: the phases and the steps still to do, with their status.
- `docs/setup.md`: the public guide (what to install, the phone, the build, F5). A change of what a developer
  installs or does updates it in the same step.
- **The sibling project** `../su27-flanker-reborn` already proved much of this (its `.claude/docs/architecture.md`
  "Building for Symbian", `.claude/docs/setup.md` "Symbian" and "The phones", `tools/symbian/coda/coda.py`, a TCF
  client for CODA over WLAN). Read it there; what is used here is written down here.

## Working rules

- **Repository files in English**; the conversation with Marek in Slovak.
- **Never in the repository**: Nokia's SDKs or any file of them, phone firmware or ROM dumps, emulator instances,
  signing keys and certificates. Tools read them from paths on the developer's machine.
- **Third-party code**: Qt Creator 2.4.1's CODA adapter is LGPL and Carbide/EDC/TRK are EPL: they are references for
  behaviour and protocol facts only; this project's code is written anew. Code taken from `su27-flanker-reborn` (MIT,
  the same author) may be copied, with a note in the commit.
- **The docs stay true**: a change of the code updates its doc in the same step; what was learned goes into
  `.claude/docs`, what is still to do into the plan. A new area gets its doc, with a `## Key Files` section, and its
  line in `.claude/rules/docs-index.md` (always loaded) in the same change. The hooks of `.claude/settings.json` help:
  `docs-for-file.sh` names a file's docs when you open it, `docs-after-edit.sh` stops the end of a turn once when
  sources changed and no doc did.
- **Commits**: locally, after each finished step; never a push, never a change of remotes (Marek pushes).
- **Local notes** of one machine (`.claude/rules/local-*.md`, `.claude/local/`) are not in git; never copy from them
  into a tracked file.
