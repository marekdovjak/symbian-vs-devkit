#!/usr/bin/env python3
r"""Installs a package into EKA2L1 on Windows, runs one program and prints what it wrote to the debug output.

    python -I tools/eka2l1/eka2l1_run.py PACKAGE.sisx [--exe NAME] [--device RM-626] [--timeout 60]
                                         [--eka2l1 DIR] [--no-install] [--args "..."]

PACKAGE    the .sisx (or .sis) to install; the program is NAME.exe, by default the package's name
--exe      the program's file name (in \sys\bin), if it differs from the package's name
--device   the firmware code of the device to run on (EKA2L1's --listdevices; default: RM-626, the E7)
--timeout  seconds until the emulator is ended if the program has not ended by then (default 60)
--eka2l1   EKA2L1's folder (default: EKA2L1_DIR, else C:/Symbian/eka2l1)
--no-install  run what is installed already
--args     the program's command line

What it does (facts: .claude/docs/eka2l1.md): EKA2L1's --device option does not take effect before the system
starts, so the device is chosen by its index in config.yml (from data/devices.yml); the debug output (RDebug) is
logged only when the log filter has Emulated.Stdout on, so config.yml is changed to have it; a package is installed
on drive E:, so the program is started as E:\sys\bin\NAME.exe. EKA2L1 ends when the program ends. Its log
(EKA2L1.log in its folder) is read afterwards: the program's lines are printed without the log's prefix.
Ends with 0 when the program was started and ended before the timeout, 1 otherwise, 2 on a wrong call.
"""

import argparse
import os
import re
import subprocess
import sys

STDOUT_TAG = "[Emulated.Stdout]: "
PROBLEMS = ("Unable to launch", "panic", "Panic", "Installation failed")


def device_index(folder, code):
    devices = os.path.join(folder, "data", "devices.yml")
    codes = []
    with open(devices, encoding="utf-8") as f:
        for line in f:
            match = re.match(r"\s*firmcode:\s*(\S+)", line)
            if match:
                codes.append(match.group(1))
    if code not in codes:
        raise SystemExit(f"device {code} is not installed in EKA2L1 (installed: {', '.join(codes) or 'none'})")
    return codes.index(code)


def prepare_config(folder, index):
    path = os.path.join(folder, "config.yml")
    with open(path, encoding="utf-8") as f:
        text = f.read()
    new = re.sub(r"(?m)^device: *-?\d+$", f"device: {index}", text)
    new = new.replace("Emulated.Stdout:off", "Emulated.Stdout:trace")
    if "Emulated.Stdout" not in new:
        new = re.sub(r'(?m)^(log-filter: *")', r"\1Emulated.Stdout:trace ", new)
    if new != text:
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(new)


def run(folder, arguments, timeout):
    exe = os.path.join(folder, "eka2l1_qt.exe")
    try:
        process = subprocess.run([exe, *arguments], cwd=folder, timeout=timeout,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return process.returncode, False
    except subprocess.TimeoutExpired:  # subprocess.run kills the emulator it started
        return None, True


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("package")
    parser.add_argument("--exe")
    parser.add_argument("--device", default="RM-626")
    parser.add_argument("--timeout", type=float, default=60)
    parser.add_argument("--eka2l1", default=os.environ.get("EKA2L1_DIR") or "C:/Symbian/eka2l1")
    parser.add_argument("--no-install", action="store_true")
    parser.add_argument("--args", default="")
    arguments = parser.parse_args()

    folder = os.path.abspath(arguments.eka2l1)
    if not os.path.isfile(os.path.join(folder, "eka2l1_qt.exe")):
        parser.error(f"no eka2l1_qt.exe in {folder}")
    package = os.path.abspath(arguments.package)
    if not arguments.no_install and not os.path.isfile(package):
        parser.error(f"no package {package}")
    name = arguments.exe or os.path.splitext(os.path.basename(package))[0]
    if not name.lower().endswith(".exe"):
        name += ".exe"

    prepare_config(folder, device_index(folder, arguments.device))
    command = [] if arguments.no_install else ["--install", package]
    command += ["--run", f"E:\\sys\\bin\\{name}"]
    if arguments.args:
        command.append(arguments.args)

    code, timed_out = run(folder, command, arguments.timeout)

    log = os.path.join(folder, "EKA2L1.log")
    started = True
    with open(log, encoding="utf-8", errors="replace") as f:
        for line in f:
            if STDOUT_TAG in line:
                print(line.split(STDOUT_TAG, 1)[1].rstrip())
            elif "Device being used" in line:
                print("[eka2l1] " + line.split("]: ", 1)[-1].rstrip())
            elif any(p in line for p in PROBLEMS) and "Scripting" not in line:
                print("[eka2l1] " + line.split("]: ", 1)[-1].rstrip())
                if "Unable to launch" in line:
                    started = False

    if not started:
        print("[eka2l1] the program was not started" + ("; the emulator was ended" if timed_out else ""))
        return 1
    if timed_out:
        print(f"[eka2l1] the program did not end within {arguments.timeout:g} s; the emulator was ended")
        return 1
    print(f"[eka2l1] the emulator ended with {code}")
    return 0 if code == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
