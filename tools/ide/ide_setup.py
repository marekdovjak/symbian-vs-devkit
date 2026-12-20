#!/usr/bin/env python3
r"""Writes the debug configurations of Visual Studio (.vs/launch.vs.json) and VS Code (.vscode/launch.json) for every
program of the repository (each `symbian_add_exe(NAME ...)` in a CMakeLists.txt), on a phone through CODA.

    python -I tools/ide/ide_setup.py --phone [NAME=]HOST:PORT [--phone ...] [--args "ARGUMENTS" ...]
                                     [--preset belle-gcc14-debug] [--gdb GDB.exe] [--port 2222]

    for example: --phone 808=192.168.1.174:1534 --phone E7=192.168.1.90:1534 --args svd_hello:crash
                 --phone "E7 USB=COM3"   (CODA over USB: the phone's serial port in PC Suite mode)

Each --args [PROGRAM:]ARGUMENTS adds, next to the configuration without arguments, one that starts the program (each
program, or only PROGRAM) with these command-line arguments ("Symbian: svd_hello crash on the 808 (...)").

F5 then builds the program (Visual Studio), starts coda-gdbserver (which installs the package when it changed and
starts the program under CODA), connects gdb to it and runs to the first breakpoint. Both files are local (the
phone's address, this PC's paths): they are not in git. Configurations named "Symbian: ..." are replaced, any
other is kept. Facts: .claude/docs/ide.md.
"""

import argparse
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_GDB = os.environ.get("SYMBIAN_GDB", r"C:\Symbian\arm-gnu-toolchain-15.2\bin\arm-none-eabi-gdb.exe")
PREFIX = "Symbian: "
SKIP = {"build", "out", ".git", ".vs", ".vscode", "sdk", "firmware"}


def programs():
    """(name, folder relative to the repository) of every symbian_add_exe."""
    found = []
    for folder, folders, files in os.walk(ROOT):
        folders[:] = [name for name in folders if name not in SKIP and not name.startswith(".")]
        if "CMakeLists.txt" not in files:
            continue
        with open(os.path.join(folder, "CMakeLists.txt"), encoding="utf-8") as file:
            text = file.read()
        for name in re.findall(r"symbian_add_exe\s*\(\s*NAME\s+([A-Za-z0-9_]+)", text):
            found.append((name, os.path.relpath(folder, ROOT)))
    return sorted(found)


def configuration(name, folder, phone, label, arguments, preset, gdb, port, vs):
    build = os.path.join(ROOT, "build", preset, folder)
    elf = os.path.join(build, name + ".elf")
    sisx = os.path.join(build, name + ".sisx")
    server = os.path.join(ROOT, "tools", "coda", "coda_gdbserver.py")
    entry = {
        "type": "cppdbg",
        "name": f"{PREFIX}{name}{' ' + arguments if arguments else ''} on the {label or 'phone'} ({phone})",
    }
    if vs:
        relative = os.path.join(folder, name + ".elf").replace("/", "\\")
        entry.update({"project": "CMakeLists.txt", "projectTarget": f"{name}.elf ({relative})"})
    else:
        entry["request"] = "launch"
    entry.update({
        "program": elf,
        "cwd": ROOT,
        "MIMode": "gdb",
        "miDebuggerPath": gdb,
        "miDebuggerServerAddress": f"localhost:{port}",
        "debugServerPath": sys.executable,
        "debugServerArgs": f'-I "{server}" {phone} {name}.exe{" " + arguments if arguments else ""} --install "{sisx}"'
                           f' --listen 127.0.0.1:{port}',
        "serverStarted": "waiting for gdb",
        "serverLaunchTimeout": 120000,
        "filterStdout": True,
        "filterStderr": True,
        "launchCompleteCommand": "exec-continue",
        "setupCommands": [
            {"text": "set remotetimeout 30", "ignoreFailures": False},
            {"text": "set pagination off", "ignoreFailures": True},
        ],
    })
    return entry


def merge(path, version, entries):
    """Writes `entries` into the launch file at `path`, replacing the earlier Symbian ones and keeping the others."""
    document = {"version": version, "configurations": []}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as file:
            text = file.read()
        try:
            document = json.loads(text)
        except ValueError:
            # VS Code's files may have comments: not merged, kept beside.
            os.replace(path, path + ".bak")
            print(f"{path}: not plain JSON, kept as {path}.bak")
    others = [entry for entry in document.get("configurations", []) if not entry.get("name", "").startswith(PREFIX)]
    document["configurations"] = entries + others
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as file:
        json.dump(document, file, indent=2)
        file.write("\n")
    print(f"{os.path.relpath(path, ROOT)}: {len(entries)} configuration(s)")


def main(arguments):
    parser = argparse.ArgumentParser(description="Debug configurations for Visual Studio and VS Code.")
    parser.add_argument("--phone", required=True, action="append",
                        help="CODA on a phone: [NAME=]HOST:PORT over WLAN or [NAME=]COMn over USB; may be repeated")
    parser.add_argument("--args", action="append", default=[], dest="arguments",
                        help="[PROGRAM:]ARGUMENTS: an extra configuration that starts the program (each, or only "
                             "PROGRAM) with these command-line arguments; may be repeated")
    parser.add_argument("--preset", default="belle-gcc14-debug")
    parser.add_argument("--gdb", default=DEFAULT_GDB)
    parser.add_argument("--port", type=int, default=2222)
    options = parser.parse_args(arguments)
    phones = []
    for value in options.phone:
        label, _, address = value.rpartition("=")
        if not (re.fullmatch(r"[A-Za-z0-9.\-]+:\d+", address) or re.fullmatch(r"(?i)COM\d+", address)) \
                or not re.fullmatch(r"[A-Za-z0-9 _.\-]*", label):
            parser.error(f"--phone {value}: must be [NAME=]HOST:PORT (WLAN) or [NAME=]COMn (USB)")
        phones.append((label, address))
    variants = []
    for value in options.arguments:
        program, _, arguments = value.rpartition(":")
        if not re.fullmatch(r"[A-Za-z0-9 _.\-]+", arguments) or not re.fullmatch(r"[A-Za-z0-9_]*", program):
            parser.error(f"--args {value!r}: [PROGRAM:]ARGUMENTS, letters, digits, spaces, '_', '.' and '-' only")
        variants.append((program, arguments))
    if not os.path.isfile(options.gdb):
        parser.error(f"--gdb {options.gdb}: no such file (the Arm GNU Toolchain's arm-none-eabi-gdb.exe)")
    found = programs()
    if not found:
        parser.error("no symbian_add_exe in any CMakeLists.txt")
    for vs, path, version in ((True, os.path.join(ROOT, ".vs", "launch.vs.json"), "0.2.1"),
                              (False, os.path.join(ROOT, ".vscode", "launch.json"), "0.2.0")):
        merge(path, version, [configuration(name, folder, address, label, arguments, options.preset, options.gdb,
                                            options.port, vs)
                              for name, folder in found for label, address in phones
                              for program, arguments in [("", "")] + variants if program in ("", name)])
    for name, folder in found:
        print(f"  {name} ({folder})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
