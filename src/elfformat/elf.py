"""Reading loadable segments from ELF files."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from elftools.common.exceptions import ELFError
from elftools.elf.elffile import ELFFile

from elfformat.errors import ElfFormatError

Endian = Literal["little", "big"]


@dataclass(frozen=True)
class Segment:
    """Bytes to place at ``addr``, including the zeroed .bss tail."""

    addr: int
    data: bytes

    @property
    def end(self) -> int:
        return self.addr + len(self.data)


def load_segments(paths: Iterable[Path], use_vaddr: bool = False) -> tuple[list[Segment], Endian]:
    """Return the non-empty PT_LOAD segments of all inputs and their byte order.

    Segments are placed at p_paddr, or p_vaddr if ``use_vaddr``, and sorted by
    address. Inputs with differing byte order, overlapping segments, or no
    loadable data raise :class:`ElfFormatError`.
    """
    segments: list[Segment] = []
    endian: Endian | None = None
    for path in paths:
        with open(path, "rb") as f:
            try:
                elf = ELFFile(f)
            except ELFError as e:
                raise ElfFormatError(f"{path}: not a valid ELF file ({e})") from None
            file_endian: Endian = "little" if elf.little_endian else "big"
            if endian is None:
                endian = file_endian
            elif endian != file_endian:
                raise ElfFormatError(f"{path}: byte order differs from the other inputs")
            for seg in elf.iter_segments():
                if seg["p_type"] != "PT_LOAD" or seg["p_memsz"] == 0:
                    continue
                addr = seg["p_vaddr"] if use_vaddr else seg["p_paddr"]
                data = seg.data() + bytes(seg["p_memsz"] - seg["p_filesz"])
                segments.append(Segment(addr, data))
    if not segments or endian is None:
        raise ElfFormatError("no non-empty PT_LOAD segments in the input")
    segments.sort(key=lambda s: s.addr)
    for a, b in zip(segments, segments[1:]):
        if a.end > b.addr:
            raise ElfFormatError(
                f"overlapping segments at 0x{a.addr:x} (+0x{len(a.data):x}) and 0x{b.addr:x}"
            )
    return segments, endian
