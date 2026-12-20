# Setting up symbian-vs-devkit

How to build a Symbian Anna/Belle program on Windows 11 and debug it on a phone from Visual Studio: F5 builds it,
installs it on the phone over WLAN, starts it and stops at your breakpoints. No Windows 7 virtual machine, no Carbide.

```
Visual Studio ──> arm-none-eabi-gdb ──> coda-gdbserver (this repository) ──WLAN──> CODA on the phone
```

Verified on Windows 11 with Visual Studio 2026 Community, a Nokia 808 PureView and a Nokia E7 (Belle). Nokia's SDK,
the phones' firmware and your signing key never go into the repository: you bring your own, the tools find them in
the folders below.

## 1. What to install on the PC

Keep every path free of spaces (the SDK's tools need it). The defaults are under `C:\Symbian`; another place is set
with the environment variable in the last column.

| What | Where from | Default place | Variable |
|---|---|---|---|
| Visual Studio 2022 or later, workloads **Desktop development with C++** and **Linux and embedded development with C++** (CMake, Ninja, and the gdb debugger `cppdbg`) | visualstudio.microsoft.com | | |
| Python 3.10 or later | python.org or the Microsoft Store | | |
| GCCE4Symbian, GCC 14.2 for Win32: `gcc-14.2.0_win32.zip` | sourceforge.net/projects/gcce4symbian, folder `GCC-14.2.0_BINUTILS-2.29.1` | `C:\Symbian\gcc-14.2.0` | `SYMBIAN_GCC` |
| The Belle SDK of the Qt SDK 1.2.1: `Belle_SDK_for_QtSDK_v1.2.1_SymbianSR1Qt474.7z`, unpacked with 7-Zip (a plain `epoc32` tree) | your own archive of the Qt SDK 1.2.1 | `C:\Symbian\SymbianSR1Qt474` | `SYMBIAN_SDK` |
| The Arm GNU Toolchain for Windows, for its gdb: `arm-gnu-toolchain-15.2.rel1-mingw-w64-x86_64-arm-none-eabi.zip` (its ZIP has no top folder: unpack it into a folder of its own) | developer.arm.com, Arm GNU Toolchain downloads | `C:\Symbian\arm-gnu-toolchain-15.2` | `SYMBIAN_GDB` (the path of `bin\arm-none-eabi-gdb.exe`) |

The first configure makes a self-signed developer key (`dev.key`, `dev.cer`) in `C:\Symbian\keys` (`SYMBIAN_KEY_DIR`);
keep it, an update of an installed program must be signed with the same key.

GCCE4Symbian's own `arm-none-symbianelf-gdb` does not work for this (it was built without XML support); the Arm GNU
Toolchain's `arm-none-eabi-gdb.exe` (gdb 16) does. Its `arm-none-eabi-gdb-py.exe` needs Python 3.8 and is not used.

## 2. The phone

- **A Symbian Anna or Belle phone on your WLAN** (verified: 808 PureView, E7).
- **CODA**, Nokia's debug agent: `public_coda_installer_1-0-6_build1_signed.sis` (CODA 1.0.6, Nokia-signed, from
  your own archive of Nokia's developer tools). Install it, set its connection to WLAN: it shows the phone's
  address; the port is 1534, for example `192.168.1.50:1534`. The PC and the phone on the same network.
- **Self-signed packages**: the phone installs them only with ROMPatcher's **InstallServer** patch applied. After a
  restart the patch is off until ROMPatcher applies it again: let it apply the patch at start. Without it the install
  fails with "Certificate is invalid or expired, or the phone's clock may be different ...".
- A self-signed program may use only user-grantable capabilities and a UID3 of the test range
  `0xE0000000`-`0xEFFFFFFF`. The build marks every program debuggable (the 808's CODA refuses others).

- **Over USB instead of WLAN** (verified with the E7): connect the cable in **PC Suite** mode and set CODA's
  connection to USB. With Nokia's USB drivers Windows shows a port "Nokia E7-00 USB Serial Port (COM3)" (Device
  Manager, Ports): use `COM3` wherever this guide has the address. A phone that offers only "Nokia Suite" as one MTP
  device (the 808 so far) has no such port. A virtual machine with a USB filter for Nokia takes the phone away from
  Windows.

Check the connection from the repository's folder:

```powershell
python -I tools/coda/coda.py 192.168.1.50:1534 hello
```

It prints CODA's services (`RunControl`, `Breakpoints`, `Registers`, `SymbianInstall`, ...).

## 3. Build

- **Visual Studio**: File, Open, Folder: the repository. Pick the configure preset **Belle, GCC 14.2, Debug**; Build
  All. CMake's output lists the expected warnings (`build.md` in `.claude/docs`): `redeclared without dllimport
  attribute`, `uses variable-size enums`.
- **Command line** (a Developer PowerShell of Visual Studio, for its CMake and Ninja):

  ```powershell
  cmake --preset belle-gcc14-debug
  cmake --build --preset belle-gcc14-debug
  ```

The results are in `build\belle-gcc14-debug\templates\hello\`: `svd_hello.elf` (with debug information, for gdb),
`svd_hello.exe` and `svd_hello.sisx` (the signed package).

## 4. The debug configurations

Once, and again when a phone's address changes or a program is added:

```powershell
python -I tools/ide/ide_setup.py --phone 808=192.168.1.50:1534 --phone E7=192.168.1.51:1534 --phone "E7 USB=COM3"
```

It writes `.vs\launch.vs.json` (Visual Studio) and `.vscode\launch.json` (VS Code) with a configuration per program
and phone, "Symbian: svd_hello on the 808 (192.168.1.50:1534)". `--args "..."` (repeatable) adds configurations that
start the program with those command-line arguments: `--args svd_hello:crash --args svd_hello:panic` shows what the
debugger does when the hello world crashes or panics. Both files are local (your phones' addresses, your
paths) and not in git. Your own configurations in them are kept.

## 5. F5

1. In Visual Studio's **Select Startup Item** list pick "Symbian: svd_hello on the 808 (...)".
2. Set a breakpoint, for example on `sum += square;` in `templates\hello\src\hello.cpp`.
3. F5. Visual Studio builds the program and starts coda-gdbserver, which installs the package when it changed since
   its last install on that phone (4 to 8 seconds), starts the program under CODA and waits for gdb; gdb connects and
   the program runs to your breakpoint.

Then: F10, F11, Shift+F11, Locals, Watch, Call Stack, Continue, Break All. The session ends when the program ends;
Stop ends the program on the phone. Break All stops the program where it is, often in the system's code while it
waits (no source there, the call stack shows no callers): set a breakpoint and continue. gdb gets the program's
`RDebug` lines as the program's output.

VS Code (the C/C++ extension) uses the same configuration from `.vscode\launch.json`: Run and Debug, pick it, F5.
Build first: it does not build by itself. The `RDebug` lines show in its Debug Console.

## 6. Your own program

1. A folder with a `CMakeLists.txt`, for example `apps\mygame\CMakeLists.txt`:

   ```cmake
   symbian_add_exe(NAME mygame UID3 0xE7DE0002 CAPTION "My game"
                   SOURCES src/main.cpp src/engine.cpp)
   ```

   Optional: `VENDOR`, `CAPABILITIES` (user-grantable only), `STACK`, `LIBRARIES` (more of the SDK's libraries:
   `ws32 libEGL libGLESv2`), `APPLICATION` (an entry in the phone's menu). A new UID3 from the test range for each
   program. Starting points: `templates\hello` (a program without a window: debug output only) and
   `templates\gles` (a full-screen window with OpenGL ES 2.0 through EGL, for a game).
2. `add_subdirectory(apps/mygame)` in the repository's `CMakeLists.txt`.
3. `python -I tools/ide/ide_setup.py --phone ...` again: the new program gets its configurations.

For now a program is an EXE (a window of its own with EGL, or none; no Avkon UI, no DLL) inside this repository.

## Without an IDE

- **gdb on the command line**:

  ```powershell
  python -I tools/coda/coda_gdbserver.py 192.168.1.50:1534 svd_hello.exe --install build\belle-gcc14-debug\templates\hello\svd_hello.sisx
  ```

  and in a second window:

  ```powershell
  C:\Symbian\arm-gnu-toolchain-15.2\bin\arm-none-eabi-gdb.exe build\belle-gcc14-debug\templates\hello\svd_hello.elf -ex "set remotetimeout 30" -ex "target remote localhost:2222"
  ```

- **Install and run** without the debugger: `python -I tools/coda/coda.py ADDRESS install PACKAGE.sisx`, then
  `python -I tools/coda/coda.py ADDRESS run svd_hello.exe`; `-h` lists the other commands.
- **The emulator**: EKA2L1 (github.com/EKA2L1/EKA2L1, the Windows build) with your phone's firmware runs the package:
  `python -I tools/eka2l1/eka2l1_run.py build\belle-gcc14-debug\templates\hello\svd_hello.sisx`. Debugging in the
  emulator is not ready yet (its GDB stub cannot single-step).

## When something goes wrong

- **"Certificate is invalid or expired"** at the install: ROMPatcher's InstallServer patch is not applied (the
  phone restarted).
- **`coda: timed out`**, CODA does not answer: CODA serves one connection at a time and may hang on an old one.
  Disconnect and connect again in CODA on the phone, or restart CODA.
- **The phone froze while stepping**: restart it (and apply the ROMPatcher patch again). Calls and returns are stepped
  by breakpoints since such a freeze on the E7; report the line and the step if it happens again.
- **gdb warns `could not convert 'main' from the host encoding (CP1252)`**: harmless.
- **gdb stops first at `0x00000004 in ?? ()`**: that is where CODA reports the program's load, before its first
  instruction; continue.

- **The server was ended by force** (its window closed, killed): the program on the phone is not ended; it runs on,
  or stays stopped if it was at a breakpoint. End it on the phone or restart CODA.

A crash (a CPU exception) stops at its line with the system's message in the Output window; continuing ends the
program. A panic stops in the system's code with its category and reason in the Output window.
