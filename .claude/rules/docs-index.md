# Docs index: which doc covers an area

One line per doc in `.claude/docs/`: the doc, the area in plain words, the short names people use for it. When a
request names an area, read that doc first. A new doc gets its line in the same change.

- `background.md` — the research behind the project: GDB vs TCF, the sources that exist (Qt Creator 2.4.1, Carbide,
  App TRK, EDC, the emulator's kernel), the toolchains on Windows 11, EKA2L1's GDB stub, signing; aliases:
  background, research, prieskum, GDB, TCF, CODA, toolchains, EKA2L1
- `build.md` — the native build on Windows 11: GCC 14.2 with the Qt SDK's Belle target, the toolchain file, the
  CMake module (`symbian_add_exe`), the presets, the header fix, elf2e32, makesis, signsis, the developer key, the
  hello template, the expected warnings; aliases: build, CMake, presets, toolchain, GCC 14.2, elf2e32, makesis,
  signsis, SIS, signing, zostavenie, hello
- `eka2l1.md` — EKA2L1 on Windows 11: the emulator's folder, installing a phone's firmware, its command line, running
  a package with `tools/eka2l1/eka2l1_run.py`, the traps (drive E:, `--device`, the log filter); aliases: EKA2L1,
  emulator, emulátor, firmware, firmvér, E7, 808, devices, run
- `coda.md` — CODA, the debug agent on the phones: the TCF client `tools/coda/coda.py`, the phones' addresses and
  services, installing self-signed packages (ROMPatcher), CODA's stepping modes; aliases: CODA, TCF, phone, telefón,
  808, E7, install, RunControl, coda-gdbserver
- `gdbserver.md` — the GDB remote servers of the project: the protocol's framing `tools/gdb/rsp.py`,
  coda-gdbserver `tools/coda/coda_gdbserver.py` (gdb to CODA on the phones); aliases: gdbserver, coda-gdbserver, RSP,
  GDB remote, qOffsets, proxy
- `ide.md` — debugging from Visual Studio and VS Code: `tools/ide/ide_setup.py` writing `launch.vs.json` and
  `launch.json` (MIEngine, cppdbg, the server started by the IDE); aliases: Visual Studio, VS, VS Code, F5,
  launch.vs.json, launch.json, MIEngine, cppdbg
- `backup.md` — the backup of the online sources (repositories as git bundles, toolchains, releases) with
  `tools/backup/backup_sources.py`, its groups, manifest and restore; aliases: backup, záloha, zálohovanie, bundles,
  OneDrive

## How a doc is tied to code

A doc names the files and folders it covers in its `## Key Files` section, in backticks, as paths from the
repository root (`tools/gdb/symbian.py`, or a folder ending in a slash: `tools/gdb/`). The hook
`.claude/hooks/docs-for-file.sh` uses that section to name a file's docs when the file is read or changed; the hook
`.claude/hooks/docs-after-edit.sh` stops the end of a turn once when sources changed (`src/`, `tests/`, `tools/`,
`templates/`, `cmake/`, the CMake files) and no doc did.
