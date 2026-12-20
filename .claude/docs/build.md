# Building for Symbian on Windows 11

## Overview

A Symbian Anna/Belle EXE built natively on Windows 11 with CMake and Ninja (Visual Studio's), GCCE4Symbian's GCC 14.2
and the Qt SDK's Belle target: compile, link into an ELF, `elf2e32` into the E32 image, `makesis`, `signsis`
(self-signed). No Raptor, no Perl, no VM. **Verified** 2026-12-20 from the command line: both presets build the hello
world into `.elf`, `.exe` and `.sisx`; the Debug ELF carries DWARF 5 for the project's code.

## Scope

The build of this project's Symbian programs: the toolchain file, the CMake module, the presets, the template. Not
running or debugging them (EKA2L1, gdb: the plan's steps 3–6), not the backup (`backup.md`).

## Key Files

- `CMakeLists.txt`: the project; C++20; includes `cmake/Symbian.cmake`; the template.
- `CMakePresets.json`: `belle-gcc14-debug` (`-g -O0`, DWARF kept) and `belle-gcc14-release` (`-O2 -DNDEBUG`, debug
  sections stripped); Ninja; `build/<preset>/`.
- `cmake/symbian-gcce.cmake`: the toolchain file: where GCC and the SDK are, the compilers.
- `cmake/Symbian.cmake`: the flags (`symbian_base`), the header fix, the developer key, `symbian_add_exe`.
- `cmake/`
- `tools/symbian/fix-gcce4symbian-headers.ps1`: fixes GCCE4Symbian's `e32cmn.h` and `gcce.h` in a copy.
- `templates/hello/`: the hello world (UID3 `0xE7DE0001`, no capabilities, `RDebug` lines from nested calls; with a
  number of seconds as its argument, `svd_hello.exe 20`, it then waits that long, a line a second; `panic` ends it with
  the panic SVD-HELLO 42, `crash` writes through a null pointer: things for a debugger to show).
- `templates/gles/`: the OpenGL ES 2.0 template `svd_gles` (UID3 `0xE7DE0002`): a full-screen window from the window
  server (no Avkon), EGL, a GLES 2.0 context, a turning triangle; follows the screen's turns; its frame rate every
  5 s in the debug output; ends on Escape, the right soft key, the red key, a tap in the top-right corner, or after
  the seconds on its command line. An entry in the phone's menu (`APPLICATION`).
- `templates/`

## What a developer needs (never in the repository)

| What | Default place | Set with |
|---|---|---|
| GCCE4Symbian GCC 14.2 for Win32 (`gcc-14.2.0_win32.zip`, SourceForge `gcce4symbian`) | `C:\Symbian\gcc-14.2.0` | `SYMBIAN_GCC` |
| The Qt SDK 1.2.1's Belle target (`Belle_SDK_for_QtSDK_v1.2.1_SymbianSR1Qt474.7z`), unpacked | `C:\Symbian\SymbianSR1Qt474` | `SYMBIAN_SDK` |
| The self-signed developer key (`dev.key`, `dev.cer`), made by the first configure | `C:\Symbian\keys` | `SYMBIAN_KEY_DIR` |
| Visual Studio 2022 or later (its CMake and Ninja); Windows PowerShell | | |

Each is the CMake cache variable, else the environment variable of that name, else the default. Paths without spaces
(the SDK's tools). The key is not in `%LOCALAPPDATA%` on purpose: tools started from an app packaged as MSIX may see a
private copy of that folder.

## How to build

- **Visual Studio** (**verified** 2026-12-20, Visual Studio 2026): File, Open, Folder (the repository); pick the
  configure preset "Belle, GCC 14.2, Debug", Build All.
- **Command line** (Visual Studio's CMake and Ninja on the `PATH`, as in its Developer PowerShell):
  `cmake --preset belle-gcc14-debug`, then `cmake --build --preset belle-gcc14-debug`.
- **More of `symbian_add_exe`**: `LIBRARIES ws32 apgrfx libEGL libGLESv2` links more of the SDK's import libraries
  (`epoc32/release/armv5/lib/<name>.dso`, checked at configure); `APPLICATION` writes `NAME_reg.rss` (the
  registration: `app_file` the EXE's name, not embeddable), preprocesses it with GCC 14's
  `arm-none-symbianelf-cpp -x c -P -nostdinc -undef` (the SDK's own `epoc32/gcc/bin/cpp.exe` crashes on Windows 11)
  and compiles it with the SDK's `rcomp.exe -u`; the package puts it in `!:\private\10003a3f\import\apps\`, so
  the menu lists the program (under the EXE's name: no localisable caption resource yet, no icon).
- **Results** in `build/<preset>/templates/hello/`: `svd_hello.elf` (for the debugger; linked at 0x8000, data at
  0x400000), `svd_hello.exe` (E32 image), `svd_hello.sis`, `svd_hello.sisx` (to install), `.map`, `.pkg`.

## How it works

- **Compile** as Raptor compiles user code for armv5 with GCCE: `-march=armv5t -mthumb -mthumb-interwork
  -mfloat-abi=soft`, exceptions on (`__SUPPORT_CPP_EXCEPTIONS__`), the fixed `gcce.h` included first, the SDK's
  include folders as system folders, `__PRODUCT_INCLUDE__` = the SDK's `epoc32/include/symbian_os.hrh` (the Qt SDK has
  it there, not in `include/variant`), `__Nokia_Symbian_Belle_SDK_v1_0__` (GCCE4Symbian's `e32cmn.h` wants one known
  SDK), `_DEBUG` in Debug.
- **The header fix** runs at every configure into `build/<preset>/symbian-fixed-headers` (the four fixes are in the
  script's head); the SDK and the toolchain are never written.
- **Link** with `g++ -nodefaultlibs -shared`, entry `_E32Startup` from the SDK's `eexe.lib` (`udeb` in Debug, `urel`
  otherwise), `usrt3_1.lib`, the import libraries `euser.dso`, `scppnwdl.dso`, `drtaeabi.dso`, `dfpaeabi.dso`, then
  `libsupc++` and `libgcc`; the soname is `NAME{000a0000}[uid3].exe`.
- **elf2e32**: `--targettype=EXE`, SID = UID3, capabilities (`none` by default), stack 64 KB, `--debuggable` (the
  808's CODA refuses images without it), compression `inflate`.
- **The package**: one file, `!:\sys\bin\NAME.exe`; the Symbian^3 product dependency (`0x20022E6D`); no registration
  resource yet, so the program has no icon in the menu (it is started by the emulator, CODA or a file manager).
- **Signing**: `signsis -s` with the developer key. Self-signed: only user-grantable capabilities and a UID of the
  test range `0xE0000000`-`0xEFFFFFFF`; the phones need ROMPatcher's InstallServer patch (`background.md`).

## Warnings that are expected

- `redeclared without dllimport attribute` for `operator new`/`delete` (GCCE4Symbian's `e32cmn.h` against the SDK's
  declarations): harmless.
- The linker: `usrt3_1.lib(ucppinit.o) uses variable-size enums yet the output is to use 32-bit enums`: the SDK's
  library was built by an older GCCE; harmless (also seen in `su27-flanker-reborn`).
- `readelf` warns about the debug sections of the SDK's libraries (`.debug_info$$$...`): they come from RVCT-built
  objects and gdb ignores them.

## On a phone

- The Debug `.sisx` installs and runs on the 808 through CODA (2026-12-20, `coda.md`); in EKA2L1 too (`eka2l1.md`).
  On the E7 too (2026-12-20).
- `svd_gles` (2026-12-20, 10 s each): the E7 (over USB) 360x640, `EGL 1.4, VideoCore III HW`, 56 frames a second;
  the 808 (WLAN) 360x640, `VideoCore IV HW`, 61 frames a second; exit code 0. Checked by eye (Marek, 2026-12-20): the
  menu entry, the turning triangle, the screen's turn, the keys and the corner tap that end it, F5 with a breakpoint.
