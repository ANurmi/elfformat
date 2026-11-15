# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

`elfformat.py` is a single-file tool that turns the PT_LOAD segments of one or more ELF files into flat `$readmemh` hex images (one word per line, no `@addr` markers), split across memory instances and interleaved banks. This directory is not a git repo, and there are no tests, linter config or build step.

## Running

The script is a PEP 723 inline-script run by `uv` (shebang `uv run --script`). The only dependency is `pyelftools`, pinned in `elfformat.py.lock`, the uv script lockfile. Update the lock with `uv lock --script elfformat.py` after changing the `# /// script` header.

```sh
./elfformat.py prog.elf -o out/mem --width 32 --banks 2 --size 64K
./elfformat.py --help    # the module docstring is the help text
```

To smoke-test, build an ELF with the workspace RISC-V toolchain (`source ~/env/riscv32.env`, `riscv32-unknown-elf-gcc`) and compare the output against `riscv32-unknown-elf-objdump -s` / `readelf -l`.

## Design

- The memory map in the module docstring (`instance = w // (BANKS*DEPTH)`, `bank = w % BANKS`, `row = (w // BANKS) % DEPTH`) is the contract with the RTL that loads the files. Keep the docstring, the `--help` text and the code in `main()` consistent when changing it.
- `main()` builds one flat byte image of the whole memory (`base` .. `base + INSTANCES*BANKS*DEPTH*WIDTH/8`), pre-filled with `--fill`, writes the segments into it (`.bss` past `p_filesz` is zero), and only then cuts it into words and distributes them. Word byte order comes from the ELF header unless `--endian` overrides it.
- Segments are placed by `p_paddr` (load address) by default; `--vaddr` switches to `p_vaddr`. Multiple input ELFs are merged; they must share byte order and must not overlap.
- Depth is resolved in order: `--depth`, else `--size / (files * wordbytes)`, else just enough to hold the data. Integer options go through `parse_int` (accepts `0x`/`0b`, `_`, and `K`/`M`/`G` suffixes).
- Output naming: `OUT.hex` for one memory, otherwise `_i<n>` and/or `_b<n>` suffixes; a trailing `.hex` on `-o` is stripped first. Status lines go to stderr.
- Errors go through `die()`, which exits with an `elfformat: error:` message.
