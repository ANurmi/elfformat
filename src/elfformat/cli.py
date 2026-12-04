"""Convert the PT_LOAD segments of ELF files to flat hex memory images.

The output is one word per line, with no address markers, ready for
$readmemh. Gaps between segments and the area after the data are filled
with --fill. The part of a segment past p_filesz (.bss) is zero.

Memory layout: the image starts at --base and has
INSTANCES * BANKS * DEPTH words of WIDTH bits. With word index
w = (addr - base) / (WIDTH/8), word w goes to

    instance = w // (BANKS * DEPTH)    (contiguous address ranges)
    bank     = w % BANKS               (word interleaving)
    row      = (w // BANKS) % DEPTH    (line in that file)

So with --width 32 --banks 2, bank 0 holds the words at offsets
0, 8, 16, ... and bank 1 holds 4, 12, 20, ...

One file is written per (instance, bank): OUT.hex for a single memory,
otherwise OUT_i<instance>.hex, OUT_b<bank>.hex or OUT_i<instance>_b<bank>.hex.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from elfformat.elf import load_segments
from elfformat.errors import ElfFormatError
from elfformat.layout import WIDTHS, build_image, resolve_layout, split_words
from elfformat.output import write_hex_files

PROG = "elfformat"

_SUFFIXES = {"k": 1 << 10, "m": 1 << 20, "g": 1 << 30}


def parse_int(s: str) -> int:
    """Parse an integer with optional 0x/0b prefix, _ separators and K/M/G suffix."""
    s = s.strip().replace("_", "")
    mult = 1
    if s and s[-1].lower() in _SUFFIXES and not s.lower().startswith("0x"):
        mult = _SUFFIXES[s[-1].lower()]
        s = s[:-1]
    try:
        return int(s, 0) * mult
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid integer: {s!r}") from None


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog=PROG, description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("elf", nargs="+", type=Path, help="input ELF file(s)")
    ap.add_argument("-o", "--output", type=Path, required=True,
                    help="output path prefix; '.hex' and _i<n>/_b<n> suffixes are added")
    ap.add_argument("-w", "--width", type=int, choices=WIDTHS, default=32,
                    help="word width in bits (default: 32)")
    ap.add_argument("-n", "--instances", type=parse_int, default=1,
                    help="physical memory instances, each a contiguous address range (default: 1)")
    ap.add_argument("-b", "--banks", type=parse_int, default=1,
                    help="word-interleaved banking factor (default: 1)")
    ap.add_argument("--base", type=parse_int,
                    help="memory base address (default: lowest segment address, aligned down)")
    size = ap.add_mutually_exclusive_group()
    size.add_argument("--size", type=parse_int,
                      help="total memory size in bytes, e.g. 64K (default: just enough for the data)")
    size.add_argument("--depth", type=parse_int,
                      help="words per output file, i.e. per instance and bank")
    ap.add_argument("--fill", type=parse_int, default=0,
                    help="value for words not covered by any segment (default: 0)")
    ap.add_argument("--endian", choices=("little", "big"),
                    help="byte order of the words (default: that of the ELF file)")
    ap.add_argument("--vaddr", action="store_true",
                    help="place segments at p_vaddr instead of p_paddr")
    return ap


def run(args: argparse.Namespace) -> None:
    """Do the conversion described by parsed command-line ``args``."""
    segments, elf_endian = load_segments(args.elf, args.vaddr)
    endian = args.endian or elf_endian
    layout = resolve_layout(
        segments,
        width=args.width,
        instances=args.instances,
        banks=args.banks,
        base=args.base,
        size=args.size,
        depth=args.depth,
    )
    image = build_image(segments, layout, args.fill, endian)
    mems = split_words(image, layout, endian)

    paths = write_hex_files(args.output, layout, mems)
    words = [bank for instance in mems for bank in instance]  # same order as paths
    for path, file_words in zip(paths, words):
        nonzero = sum(1 for word in file_words if word)
        print(f"{path}: {layout.depth} x {layout.width}-bit words, {nonzero} non-zero",
              file=sys.stderr)
    lo, hi = segments[0].addr, max(s.end for s in segments)
    print(f"base 0x{layout.base:x}, size 0x{layout.size:x} bytes; data 0x{lo:x}..0x{hi:x} "
          f"in {len(segments)} segment(s), {endian}-endian", file=sys.stderr)


def main(argv: Sequence[str] | None = None) -> None:
    """Entry point of the ``elfformat`` command."""
    args = build_parser().parse_args(argv)
    try:
        run(args)
    except (ElfFormatError, OSError) as e:
        sys.exit(f"{PROG}: error: {e}")


if __name__ == "__main__":
    main()
