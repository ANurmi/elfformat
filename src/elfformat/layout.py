"""Memory geometry and the mapping of bytes to (instance, bank, row).

The mapping is the contract with the RTL that loads the files. With word
index ``w = (addr - base) // wbytes``:

    instance = w // (banks * depth)    (contiguous address ranges)
    bank     = w % banks               (word interleaving)
    row      = (w // banks) % depth    (line in that file)

Keep this, the ``--help`` text in :mod:`elfformat.cli` and the README in sync.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from elfformat.elf import Endian, Segment
from elfformat.errors import ElfFormatError

WIDTHS = (32, 64)


@dataclass(frozen=True)
class Layout:
    """Geometry of the whole memory: ``instances * banks`` files of ``depth`` words."""

    base: int
    width: int
    instances: int
    banks: int
    depth: int

    @property
    def wbytes(self) -> int:
        """Bytes per word."""
        return self.width // 8

    @property
    def files(self) -> int:
        """Number of output files, one per (instance, bank)."""
        return self.instances * self.banks

    @property
    def words(self) -> int:
        """Words in the whole memory."""
        return self.files * self.depth

    @property
    def size(self) -> int:
        """Bytes in the whole memory."""
        return self.words * self.wbytes

    @property
    def end(self) -> int:
        """First address past the memory."""
        return self.base + self.size

    def locate(self, w: int) -> tuple[int, int, int]:
        """Return (instance, bank, row) of word index ``w``."""
        return w // (self.banks * self.depth), w % self.banks, (w // self.banks) % self.depth


def _ceil_div(a: int, b: int) -> int:
    return -(-a // b)


def resolve_layout(
    segments: Sequence[Segment],
    *,
    width: int = 32,
    instances: int = 1,
    banks: int = 1,
    base: int | None = None,
    size: int | None = None,
    depth: int | None = None,
) -> Layout:
    """Work out the memory geometry and check that ``segments`` fit in it.

    ``base`` defaults to the lowest segment address aligned down to a word.
    Depth comes from ``depth``, else from ``size`` (total bytes), else is
    just enough to hold the data. ``segments`` must be sorted, as returned
    by :func:`~elfformat.elf.load_segments`.
    """
    if width not in WIDTHS:
        raise ElfFormatError(f"word width must be one of {WIDTHS}, not {width}")
    if instances < 1 or banks < 1:
        raise ElfFormatError("--instances and --banks must be at least 1")
    if size is not None and depth is not None:
        raise ElfFormatError("give at most one of --size and --depth")
    if not segments:
        raise ElfFormatError("no data to place")

    wbytes = width // 8
    lo = segments[0].addr
    hi = max(s.end for s in segments)

    if base is None:
        base = lo - lo % wbytes
    if base % wbytes:
        raise ElfFormatError(f"--base 0x{base:x} is not aligned to {wbytes} bytes")
    if lo < base:
        raise ElfFormatError(f"segment at 0x{lo:x} is below --base 0x{base:x}")

    files = instances * banks
    if depth is None:
        if size is not None:
            if size % (files * wbytes):
                raise ElfFormatError(
                    f"--size {size} is not divisible into {files} memories "
                    f"of {wbytes}-byte words"
                )
            depth = size // (files * wbytes)
        else:
            depth = _ceil_div(_ceil_div(hi - base, wbytes), files)
    if depth < 1:
        raise ElfFormatError("memory depth must be at least 1 word")

    layout = Layout(base=base, width=width, instances=instances, banks=banks, depth=depth)
    if hi > layout.end:
        raise ElfFormatError(
            f"data ends at 0x{hi:x}, past the memory end 0x{layout.end:x} "
            f"({instances} instance(s) x {banks} bank(s) x {depth} words "
            f"x {wbytes} bytes)"
        )
    return layout


def build_image(segments: Sequence[Segment], layout: Layout, fill: int, endian: Endian) -> bytearray:
    """Return the flat byte image of the whole memory.

    Words no segment covers hold ``fill``. Segments must lie inside ``layout``.
    """
    if not 0 <= fill < (1 << layout.width):
        raise ElfFormatError(f"--fill does not fit in {layout.width} bits")
    image = bytearray(fill.to_bytes(layout.wbytes, endian) * layout.words)
    for seg in segments:
        off = seg.addr - layout.base
        if off < 0 or seg.end > layout.end:
            raise ElfFormatError(f"segment at 0x{seg.addr:x} is outside the memory")
        image[off:off + len(seg.data)] = seg.data
    return image


def split_words(image: bytes, layout: Layout, endian: Endian) -> list[list[list[int]]]:
    """Cut ``image`` into words and distribute them.

    Returns ``mems[instance][bank]``, the list of words in that file by row.
    """
    if len(image) != layout.size:
        raise ElfFormatError(f"image is {len(image)} bytes, layout needs {layout.size}")
    wbytes = layout.wbytes
    mems: list[list[list[int]]] = [[[] for _ in range(layout.banks)] for _ in range(layout.instances)]
    for w in range(layout.words):
        instance, bank, _row = layout.locate(w)
        # Words are visited in address order, so each file fills row by row.
        mems[instance][bank].append(int.from_bytes(image[w * wbytes:(w + 1) * wbytes], endian))
    return mems
