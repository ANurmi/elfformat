#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyelftools>=0.31"]
# ///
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
from pathlib import Path

from elftools.elf.elffile import ELFFile


def die(msg: str) -> None:
    sys.exit(f"elfformat: error: {msg}")


def parse_int(s: str) -> int:
    """Parse an integer with optional 0x/0b prefix and K/M/G suffix."""
    s = s.strip().replace("_", "")
    mult = 1
    suffixes = {"k": 1 << 10, "m": 1 << 20, "g": 1 << 30}
    if s and s[-1].lower() in suffixes and not s.lower().startswith("0x"):
        mult = suffixes[s[-1].lower()]
        s = s[:-1]
    try:
        return int(s, 0) * mult
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid integer: {s!r}") from None


def load_segments(paths: list[Path], use_vaddr: bool) -> tuple[list[tuple[int, bytes]], str]:
    """Return [(address, bytes)] of all PT_LOAD segments and the ELF byte order."""
    segments: list[tuple[int, bytes]] = []
    endian = None
    for path in paths:
        with open(path, "rb") as f:
            elf = ELFFile(f)
            file_endian = "little" if elf.little_endian else "big"
            if endian is None:
                endian = file_endian
            elif endian != file_endian:
                die(f"{path}: byte order differs from the other inputs")
            for seg in elf.iter_segments():
                if seg["p_type"] != "PT_LOAD" or seg["p_memsz"] == 0:
                    continue
                addr = seg["p_vaddr"] if use_vaddr else seg["p_paddr"]
                data = seg.data() + bytes(seg["p_memsz"] - seg["p_filesz"])
                segments.append((addr, data))
    if not segments:
        die("no non-empty PT_LOAD segments in the input")
    segments.sort()
    for (a0, d0), (a1, _) in zip(segments, segments[1:]):
        if a0 + len(d0) > a1:
            die(f"overlapping segments at 0x{a0:x} (+0x{len(d0):x}) and 0x{a1:x}")
    return segments, endian


def main() -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("elf", nargs="+", type=Path, help="input ELF file(s)")
    ap.add_argument("-o", "--output", type=Path, required=True,
                    help="output path prefix; '.hex' and _i<n>/_b<n> suffixes are added")
    ap.add_argument("-w", "--width", type=int, choices=(32, 64), default=32,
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
    args = ap.parse_args()

    wbytes = args.width // 8
    if args.instances < 1 or args.banks < 1:
        die("--instances and --banks must be at least 1")
    if not 0 <= args.fill < (1 << args.width):
        die(f"--fill does not fit in {args.width} bits")

    segments, elf_endian = load_segments(args.elf, args.vaddr)
    endian = args.endian or elf_endian
    lo = segments[0][0]
    hi = max(a + len(d) for a, d in segments)

    base = lo - lo % wbytes if args.base is None else args.base
    if base % wbytes:
        die(f"--base 0x{base:x} is not aligned to {wbytes} bytes")
    if lo < base:
        die(f"segment at 0x{lo:x} is below --base 0x{base:x}")

    files = args.instances * args.banks
    if args.depth is not None:
        depth = args.depth
    elif args.size is not None:
        if args.size % (files * wbytes):
            die(f"--size {args.size} is not divisible into {files} memories "
                f"of {wbytes}-byte words")
        depth = args.size // (files * wbytes)
    else:
        words = -(-(hi - base) // wbytes)
        depth = -(-words // files)
    if depth < 1:
        die("memory depth must be at least 1 word")
    total = files * depth * wbytes
    if hi > base + total:
        die(f"data ends at 0x{hi:x}, past the memory end 0x{base + total:x} "
            f"({args.instances} instance(s) x {args.banks} bank(s) x {depth} words "
            f"x {wbytes} bytes)")

    # Flat byte image of the whole memory, then cut into words.
    image = bytearray(args.fill.to_bytes(wbytes, endian) * (total // wbytes))
    for addr, data in segments:
        off = addr - base
        image[off:off + len(data)] = data

    mems = [[[] for _ in range(args.banks)] for _ in range(args.instances)]
    for w in range(total // wbytes):
        word = int.from_bytes(image[w * wbytes:(w + 1) * wbytes], endian)
        mems[w // (args.banks * depth)][w % args.banks].append(word)

    digits = args.width // 4
    prefix = str(args.output.with_suffix("")) if args.output.suffix == ".hex" else str(args.output)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    for i in range(args.instances):
        for b in range(args.banks):
            name = prefix
            if args.instances > 1:
                name += f"_i{i}"
            if args.banks > 1:
                name += f"_b{b}"
            name += ".hex"
            with open(name, "w") as f:
                f.writelines(f"{word:0{digits}x}\n" for word in mems[i][b])
            print(f"{name}: {depth} x {args.width}-bit words", file=sys.stderr)

    print(f"base 0x{base:x}, size 0x{total:x} bytes; data 0x{lo:x}..0x{hi:x} "
          f"in {len(segments)} segment(s), {endian}-endian", file=sys.stderr)


if __name__ == "__main__":
    main()
