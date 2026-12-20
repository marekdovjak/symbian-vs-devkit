# Backup of the online sources

## Overview

The project leans on code and builds that live with small or inactive projects online (the Symbian Foundation's
archive, Qt Creator 2.4.1's CODA adapter, GCCE4Symbian, symbian-platform, EKA2L1, Eclipse's EDC and TCF agent).
`tools/backup/backup_sources.py` keeps a copy of them in a folder of the developer's choice (Marek's: next to his
archive of Symbian dev tools), so the work does not depend on them staying online.

## Scope

What is backed up, how, and how to restore it. Not Nokia's SDKs or tools (the developer's own archive), not
firmware.

## Key Files

- `tools/backup/backup_sources.py`: the list of entries (`ENTRIES`) and the backup.
- `tools/backup/`

## How it works

- **Run**: `python -I tools/backup/backup_sources.py DEST [--group core,extra,tcf,debugger]`; `--list` shows the entries.
  The destination gets `Sources/` (repositories, the Qt Creator archive, a doc page), `Toolchains/` (GCCE4Symbian,
  symbian-platform's releases, an EKA2L1 Windows build, the Arm GNU Toolchain) and `manifest.json` (per entry: the address, size, SHA-256,
  for a repository its newest commit and date, when it was saved).
- **Groups**: `core` (small, irreplaceable: about 300 MB), `extra` (bigger: about 800 MB), `tcf` (Eclipse's TCF agent,
  8 MB), `debugger` (the Arm GNU Toolchain 15.2 for Windows, for its gdb: 296 MB).
- **Repositories** are mirrored (`git clone --mirror`, bare: nothing checked out, no hooks run) into `--work`
  (default `build/backup-mirrors`, ignored by git) and written as one `git bundle` each with every branch and tag,
  verified with `git bundle verify`. A later run only fetches what is new and writes the bundle again.
- **Files** are downloaded once; `--refresh` downloads them again. A web page received instead of a file (a
  download site's page) is an error and nothing is kept.
- **Restore**: `git clone <name>.bundle <folder>` gives the repository with its history; files are used as they are.
- One failed entry does not stop the others; the run ends with 1 when any failed.
