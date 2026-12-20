#!/usr/bin/env python3
r"""Backs up the online sources this project builds on into a folder of the developer's choice.

Git repositories become one `git bundle` each (the whole history; restore with `git clone NAME.bundle`); files
(release archives, a toolchain, a doc page) are downloaded as they are. Each entry's address, size, SHA-256 and, for
a repository, its newest commit go into `manifest.json` in the destination, updated on every run.

    python -I tools/backup/backup_sources.py DEST [--group core,extra,tcf,debugger] [--work DIR] [--refresh] [--list]

DEST       the backup folder (for example the Symbian dev tools folder); `Sources/` and `Toolchains/` are made in it
--group    which groups (default: all): core (small, irreplaceable), extra (bigger), tcf (Eclipse's TCF agent),
           debugger (the Arm GNU Toolchain, for its gdb)
--work     where the repositories' mirrors are kept between runs (default: build/backup-mirrors); a later run only
           fetches what is new
--refresh  download files again even when they are already in DEST
--list     print the entries and exit

Nothing downloaded is run: mirrors are bare (no checkout, no hooks), files are only stored.
"""

import argparse
import datetime
import hashlib
import json
import os
import subprocess
import sys
import urllib.request

GITHUB = "https://github.com/"
SYMBIAN = GITHUB + "SymbianSource/"
SF = "https://sourceforge.net/projects/gcce4symbian/files/"
SP = GITHUB + "hpnkv/symbian-platform/releases/download/v0.3.0/"

# (group, kind, path in DEST, address)
ENTRIES = [
    ("core", "file", "Sources/qt-creator-v2.4.1.zip", GITHUB + "qt-creator/qt-creator/archive/refs/tags/v2.4.1.zip"),
    ("core", "git", "Sources/oss.FCL.sftools.dev.devicedbgsrvs.bundle", SYMBIAN + "oss.FCL.sftools.dev.devicedbgsrvs.git"),
    ("core", "git", "Sources/symbian-platform.bundle", GITHUB + "hpnkv/symbian-platform.git"),
    ("core", "git", "Sources/gnupoc-package.bundle", GITHUB + "mstorsjo/gnupoc-package.git"),
    ("core", "git", "Sources/symbian_toolchain_buildscripts.bundle",
     GITHUB + "conexport/symbian_toolchain_buildscripts.git"),
    ("core", "file", "Sources/eka2l1-docs-debuggingwithgdb.html",
     "https://eka2l1.github.io/docs/topics/debuggingwithgdb.md.html"),
    ("core", "file", "Toolchains/gcce4symbian/gcc-14.2.0_win32.zip",
     SF + "GCC-14.2.0_BINUTILS-2.29.1/gcc-14.2.0_win32.zip/download"),
    ("core", "file", "Toolchains/gcce4symbian/GCC-14.2.0_GCC4Symbian.zip",
     SF + "GCC-14.2.0_BINUTILS-2.29.1/GCC4Symbian.zip/download"),
    ("core", "file", "Toolchains/gcce4symbian/GCC-14.2.0_Readme.txt",
     SF + "GCC-14.2.0_BINUTILS-2.29.1/Readme.txt/download"),
    ("core", "file", "Toolchains/symbian-platform/symbian-source-0.3.0.tar.gz", SP + "symbian-source-0.3.0.tar.gz"),
    ("core", "file", "Toolchains/eka2l1/EKA2L1-Windows-x86_64-continous.zip",
     GITHUB + "EKA2L1/EKA2L1/releases/download/continous/EKA2L1-Windows-x86_64.zip"),
    ("debugger", "file", "Toolchains/arm-gnu-toolchain/arm-gnu-toolchain-15.2.rel1-mingw-w64-x86_64-arm-none-eabi.zip",
     "https://developer.arm.com/-/media/Files/downloads/gnu/15.2.rel1/binrel/"
     "arm-gnu-toolchain-15.2.rel1-mingw-w64-x86_64-arm-none-eabi.zip"),
    ("extra", "git", "Sources/oss.FCL.sftools.dev.ide.carbidecpp.bundle", SYMBIAN + "oss.FCL.sftools.dev.ide.carbidecpp.git"),
    ("extra", "git", "Sources/oss.FCL.sftools.dev.ide.carbidecppplugins.bundle",
     SYMBIAN + "oss.FCL.sftools.dev.ide.carbidecppplugins.git"),
    ("extra", "git", "Sources/oss.FCL.sf.os.kernelhwsrv.bundle", SYMBIAN + "oss.FCL.sf.os.kernelhwsrv.git"),
    ("extra", "git", "Sources/org.eclipse.cdt.edc.bundle", "https://eclipse.googlesource.com/cdt/org.eclipse.cdt.edc"),
    ("extra", "git", "Sources/EKA2L1.bundle", GITHUB + "EKA2L1/EKA2L1.git"),
    ("extra", "file", "Toolchains/symbian-platform/symbian-sdk-0.3.0-linux-x86_64.tar.gz",
     SP + "symbian-sdk-0.3.0-linux-x86_64.tar.gz"),
    ("extra", "file", "Toolchains/symbian-platform/symbian-host-0.3.0-linux-x86_64.tar.gz",
     SP + "symbian-host-0.3.0-linux-x86_64.tar.gz"),
    ("extra", "file", "Toolchains/gcce4symbian/gcc-15.2.0_win32.zip",
     SF + "GCC-15.2.0_BINUTILS-2.29.1/gcc-15.2.0_win32.zip/download"),
    ("extra", "file", "Toolchains/gcce4symbian/GCC-15.2.0_GCC4Symbian.zip",
     SF + "GCC-15.2.0_BINUTILS-2.29.1/GCC4Symbian.zip/download"),
    ("tcf", "git", "Sources/tcf.agent.bundle", "https://gitlab.eclipse.org/eclipse/tcf/tcf.agent.git"),
]

USER_AGENT = "symbian-vs-devkit-backup"


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git(*arguments, cwd=None):
    result = subprocess.run(["git", *arguments], cwd=cwd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(arguments)}: {result.stderr.strip()}")
    return result.stdout.strip()


def backup_git(url, target, work):
    name = os.path.basename(target)[: -len(".bundle")]
    mirror = os.path.join(work, name + ".git")
    if os.path.isdir(mirror):
        git("remote", "update", "--prune", cwd=mirror)
    else:
        git("clone", "--mirror", "--quiet", url, mirror)
    part = target + ".part"
    git("bundle", "create", part, "--all", cwd=mirror)
    git("bundle", "verify", "--quiet", part, cwd=mirror)
    os.replace(part, target)
    head = git("rev-parse", "HEAD", cwd=mirror)
    when = git("log", "-1", "--format=%cI", "HEAD", cwd=mirror)
    return {"commit": head, "commit_date": when}


def backup_file(url, target, refresh):
    if os.path.isfile(target) and not refresh:
        return {"skipped": "already present"}
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    part = target + ".part"
    with urllib.request.urlopen(request, timeout=120) as response, open(part, "wb") as out:
        kind = response.headers.get("Content-Type", "")
        final = response.geturl()
        while True:
            chunk = response.read(1 << 20)
            if not chunk:
                break
            out.write(chunk)
    # A download page instead of the file (SourceForge does this to browsers): keep nothing.
    if not target.endswith(".html") and kind.startswith("text/html"):
        os.remove(part)
        raise RuntimeError(f"got a web page instead of the file (from {final})")
    os.replace(part, target)
    return {"downloaded_from": final}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("dest", nargs="?")
    parser.add_argument("--group", default="core,extra,tcf,debugger")
    parser.add_argument("--work", default=os.path.join("build", "backup-mirrors"))
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--list", action="store_true")
    arguments = parser.parse_args()

    groups = {g.strip() for g in arguments.group.split(",") if g.strip()}
    unknown = groups - {g for g, _, _, _ in ENTRIES}
    if unknown:
        parser.error(f"unknown group(s): {', '.join(sorted(unknown))}")
    chosen = [e for e in ENTRIES if e[0] in groups]
    if arguments.list:
        for group, kind, path, url in chosen:
            print(f"{group:6} {kind:4} {path}  <- {url}")
        return 0
    if not arguments.dest:
        parser.error("DEST is required")

    dest = os.path.abspath(arguments.dest)
    work = os.path.abspath(arguments.work)
    os.makedirs(work, exist_ok=True)
    manifest_path = os.path.join(dest, "manifest.json")
    manifest = {}
    if os.path.isfile(manifest_path):
        with open(manifest_path, encoding="utf-8") as f:
            manifest = json.load(f)

    failures = 0
    for group, kind, path, url in chosen:
        target = os.path.join(dest, *path.split("/"))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        print(f"[{group}] {path} ...", flush=True)
        try:
            details = backup_git(url, target, work) if kind == "git" else backup_file(url, target, arguments.refresh)
        except Exception as error:  # one failure must not stop the others
            failures += 1
            print(f"    FAILED: {error}", flush=True)
            continue
        entry = {"group": group, "kind": kind, "url": url, "size": os.path.getsize(target),
                 "sha256": sha256(target), **details}
        if "skipped" not in details:
            entry["saved"] = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        elif path in manifest:
            entry["saved"] = manifest[path].get("saved")
        manifest[path] = entry
        print(f"    {entry['size'] / 1e6:.1f} MB  {entry.get('commit', details.get('skipped', 'downloaded'))}",
              flush=True)
        with open(manifest_path + ".part", "w", encoding="utf-8", newline="\n") as f:
            json.dump(dict(sorted(manifest.items())), f, indent=2)
            f.write("\n")
        os.replace(manifest_path + ".part", manifest_path)

    print(f"done: {len(chosen) - failures} of {len(chosen)}; manifest {manifest_path}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
