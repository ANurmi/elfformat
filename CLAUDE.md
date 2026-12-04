# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

`elfformat` is a small uv-managed Python package that turns the PT_LOAD segments of one or more ELF files into flat `$readmemh` hex images (one word per line, no `@addr` markers), split across memory instances and interleaved banks. There are no tests or linter config yet.

## Running

The project is defined in `pyproject.toml` (src layout, `uv_build` backend) with the console script `elfformat = "elfformat.cli:main"`. The only runtime dependency is `pyelftools`, pinned in `uv.lock`. Run `uv lock` after changing dependencies.

```sh
uv run elfformat prog.elf -o out/mem --width 32 --banks 2 --size 64K
uv run elfformat --help    # the docstring of elfformat/cli.py is the help text
```

To smoke-test, build an ELF with the workspace RISC-V toolchain (`source ~/env/riscv32.env`, `riscv32-unknown-elf-gcc`) and compare the output against `riscv32-unknown-elf-objdump -s` / `readelf -l`. `test/hello.elf` is a ready-made RISC-V example.

## Code layout (`src/elfformat/`)

- `cli.py`: argparse (`build_parser`), `parse_int`, `run()` that wires the steps together, and `main()` which turns `ElfFormatError`/`OSError` into an `elfformat: error:` exit.
- `elf.py`: `Segment` and `load_segments()` (merge inputs, check byte order and overlaps).
- `layout.py`: `Layout` (geometry, `locate(w)` mapping), `resolve_layout()`, `build_image()`, `split_words()`.
- `output.py`: output file naming and writing.
- `errors.py`: `ElfFormatError`. Library code raises it; only `cli.main()` exits the process.

## Design

- The memory map (`instance = w // (BANKS*DEPTH)`, `bank = w % BANKS`, `row = (w // BANKS) % DEPTH`) is the contract with the RTL that loads the files. Keep `Layout.locate`, the `layout.py` docstring, the `cli.py` docstring (`--help` text) and the README consistent when changing it.
- The tool builds one flat byte image of the whole memory (`base` .. `base + INSTANCES*BANKS*DEPTH*WIDTH/8`), pre-filled with `--fill`, writes the segments into it (`.bss` past `p_filesz` is zero), and only then cuts it into words and distributes them. Word byte order comes from the ELF header unless `--endian` overrides it.
- Segments are placed by `p_paddr` (load address) by default; `--vaddr` switches to `p_vaddr`. Multiple input ELFs are merged; they must share byte order and must not overlap.
- Depth is resolved in order: `--depth`, else `--size / (files * wordbytes)`, else just enough to hold the data. Integer options go through `parse_int` (accepts `0x`/`0b`, `_`, and `K`/`M`/`G` suffixes).
- Output naming: `OUT.hex` for one memory, otherwise `_i<n>` and/or `_b<n>` suffixes; a trailing `.hex` on `-o` is stripped first. Status lines go to stderr.
