# elfformat

Converts the loadable (PT_LOAD) segments of one or more ELF files into flat hex memory images for Verilog `$readmemh`. Each line holds one word and there are no `@addr` markers. The image can be split across several memory instances and word-interleaved banks.

## Requirements

[uv](https://docs.astral.sh/uv/). The only dependency, `pyelftools`, is pinned in `uv.lock`; uv installs it into `.venv` on the first run.

## Usage

From this directory:

```sh
uv run elfformat prog.elf -o out/mem                         # out/mem.hex, sized to fit the data
uv run elfformat prog.elf -o out/mem --size 64K              # 64 KiB memory, padded with --fill
uv run elfformat prog.elf -o out/mem --width 64 --depth 4096 # 4096 x 64-bit words
uv run elfformat boot.elf app.elf -o out/mem --base 0x1c000000 --size 512K --banks 4 --instances 2
```

To use it from anywhere, install it as a tool with `uv tool install /path/to/elfformat` and run `elfformat ...`, or run it without installing with `uvx --from /path/to/elfformat elfformat ...`. `python -m elfformat` also works inside the project environment.

| Option | Meaning |
|---|---|
| `-o, --output` | Output path prefix (required). A trailing `.hex` is accepted. |
| `-w, --width` | Word width: 32 or 64 bits (default 32). |
| `-n, --instances` | Memory instances, each covering a contiguous address range (default 1). |
| `-b, --banks` | Word-interleaved banks per instance (default 1). |
| `--base` | Memory base address (default: lowest segment address, aligned down to a word). |
| `--size` / `--depth` | Total size in bytes, or words per output file. The default is just enough for the data. |
| `--fill` | Value for words no segment covers (default 0). |
| `--endian` | Byte order of the words (default: the ELF file's). |
| `--vaddr` | Place segments at `p_vaddr` instead of `p_paddr`. |

Integer options accept `0x`/`0b` prefixes, `_` separators and `K`/`M`/`G` suffixes.

## Memory layout

The image has `INSTANCES * BANKS * DEPTH` words. With word index `w = (addr - base) / (WIDTH/8)`:

```
instance = w // (BANKS * DEPTH)
bank     = w % BANKS
row      = (w // BANKS) % DEPTH
```

So with `--width 32 --banks 2`, bank 0 holds the words at byte offsets 0, 8, 16, … and bank 1 holds those at 4, 12, 20, ….

The script writes one file per (instance, bank): `OUT.hex` for a single memory, otherwise `OUT_i<n>.hex`, `OUT_b<n>.hex` or `OUT_i<n>_b<n>.hex`. Segment bytes past `p_filesz` (`.bss`) are zero. Inputs with overlapping segments or different byte orders are rejected, as is data that does not fit in the memory.
