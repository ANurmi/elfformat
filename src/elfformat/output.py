"""Writing $readmemh files and naming them."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from elfformat.layout import Layout


def output_prefix(output: Path) -> str:
    """Return ``output`` with a trailing ``.hex`` removed."""
    return str(output.with_suffix("")) if output.suffix == ".hex" else str(output)


def output_name(output: Path, layout: Layout, instance: int, bank: int) -> Path:
    """Return the file for (instance, bank).

    ``OUT.hex`` for a single memory, otherwise ``OUT_i<n>.hex``,
    ``OUT_b<n>.hex`` or ``OUT_i<n>_b<n>.hex``.
    """
    name = output_prefix(output)
    if layout.instances > 1:
        name += f"_i{instance}"
    if layout.banks > 1:
        name += f"_b{bank}"
    return Path(name + ".hex")


def write_hex_files(output: Path, layout: Layout, mems: Sequence[Sequence[Sequence[int]]]) -> list[Path]:
    """Write one file per (instance, bank), one hex word per line. Return the paths."""
    digits = layout.width // 4
    output.parent.mkdir(parents=True, exist_ok=True)
    written = []
    for i in range(layout.instances):
        for b in range(layout.banks):
            path = output_name(output, layout, i, b)
            with open(path, "w") as f:
                f.writelines(f"{word:0{digits}x}\n" for word in mems[i][b])
            written.append(path)
    return written
