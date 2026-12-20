"""Function names for code addresses, from the ELF a build leaves next to its package (its symbol table, no DWARF).

The phone loads an EXE's code at an address of its own (CODA tells it when the module loads); the ELF's executable
segment starts at its own address (0x8000 with both compilers), so an address on the phone maps to
address - code_base + segment_start. Names are demangled only as far as a stack trace needs: the qualified name of a
function, without its parameters.
"""

import struct


class Symbols:
    def __init__(self, path):
        data = open(path, "rb").read()
        if len(data) < 0x34 or data[:4] != b"\x7fELF" or data[4] != 1 or data[5] != 1:
            raise ValueError(f"{path}: not a 32-bit little-endian ELF")
        try:
            self.read(data, path)
        except (struct.error, IndexError, UnicodeError) as error:
            raise ValueError(f"{path}: a damaged ELF ({error})")

    def read(self, data, path):
        self.functions = []    # (start, end, name, thumb), sorted
        self.text_start = None
        self.text_size = 0
        phoff, = struct.unpack_from("<I", data, 0x1C)
        phentsize, phnum = struct.unpack_from("<HH", data, 0x2A)
        for index in range(phnum):
            kind, _, vaddr, _, _, memsz, flags, _ = struct.unpack_from("<8I", data, phoff + index * phentsize)
            if kind == 1 and flags & 1 and self.text_start is None:    # PT_LOAD, executable
                self.text_start, self.text_size = vaddr, memsz
        if self.text_start is None:
            raise ValueError(f"{path}: no executable segment")
        shoff, = struct.unpack_from("<I", data, 0x20)
        shentsize, shnum = struct.unpack_from("<HH", data, 0x2E)
        sections = [struct.unpack_from("<10I", data, shoff + index * shentsize) for index in range(shnum)]
        for section in sections:
            if section[1] != 2:    # SHT_SYMTAB
                continue
            if section[4] + section[5] > len(data) or section[6] >= len(sections):
                raise ValueError(f"{path}: the symbol table runs past the file")
            strings, strings_size = sections[section[6]][4], sections[section[6]][5]
            if strings + strings_size > len(data):
                raise ValueError(f"{path}: the string table runs past the file")
            for offset in range(section[4], section[4] + section[5] - 15, 16):
                name, value, size, info, _, shndx = struct.unpack_from("<IIIBBH", data, offset)
                # Defined functions only (an imported one has section 0 and no address of this program).
                if info & 0xF != 2 or name == 0 or shndx == 0 or name >= strings_size:
                    continue
                end = data.find(b"\0", strings + name, strings + strings_size)
                if end < 0:
                    continue
                text = data[strings + name:end].decode("utf-8", "replace")
                start = value & ~1
                if not self.text_start <= start < self.text_start + self.text_size:
                    continue
                self.functions.append((start, start + max(size, 2), text, bool(value & 1)))
        self.functions.sort()
        if not self.functions:
            raise ValueError(f"{path}: no function symbols")

    def find(self, name):
        """The ELF address of a function by its plain or mangled name, with the Thumb bit; None if not there."""
        for start, _, text, thumb in self.functions:
            if text == name or demangle(text) == name or demangle(text).endswith("::" + name):
                return start | int(thumb)
        return None

    def name(self, address):
        """'Function+0x12' for an ELF address, or None outside every function."""
        address &= ~1
        low, high = 0, len(self.functions)
        while low < high:
            middle = (low + high) // 2
            if self.functions[middle][0] <= address:
                low = middle + 1
            else:
                high = middle
        if low == 0:
            return None
        start, end, text, _ = self.functions[low - 1]
        if address >= end:
            return None
        return demangle(text) + (f"+0x{address - start:x}" if address != start else "")


def demangle(name):
    """The qualified name of an Itanium-mangled function ('_ZN12_GLOBAL__N_110CrashInnerENS_4ModeE' ->
    '(anonymous)::CrashInner'); anything it does not read is given back as it is."""
    if not name.startswith("_Z"):
        return name
    position = 2

    def source_name(at):
        digits = at
        while digits < len(name) and name[digits] in "0123456789":
            digits += 1
        if digits == at:
            return None, at
        length = int(name[at:digits])
        if digits + length > len(name):
            return None, at
        text = name[digits:digits + length]
        return ("(anonymous)" if text.startswith("_GLOBAL__N") else text), digits + length

    parts = []
    if name[position:position + 1] == "N":
        position += 1
        while position < len(name) and name[position] in "rVKL":
            position += 1
        while position < len(name) and name[position] != "E":
            if name.startswith("C1", position) or name.startswith("C2", position):
                parts.append(parts[-1] if parts else "?")
                position += 2
            elif name.startswith("D0", position) or name.startswith("D1", position) or name.startswith("D2", position):
                parts.append("~" + (parts[-1] if parts else "?"))
                position += 2
            else:
                part, position = source_name(position)
                if part is None:
                    return name
                parts.append(part)
    else:
        part, position = source_name(position)
        if part is None:
            return name
        parts.append(part)
    return "::".join(parts)
