"""Convert the PT_LOAD segments of ELF files to flat $readmemh hex memory images.

The command-line tool lives in :mod:`elfformat.cli`; the pieces it is built
from are usable on their own:

- :func:`load_segments` reads and merges the loadable segments of ELF files.
- :func:`resolve_layout` decides the memory geometry (:class:`Layout`).
- :func:`build_image` and :func:`split_words` turn segments into per-file words.
- :func:`write_hex_files` writes them out.
"""

from elfformat.elf import Segment, load_segments
from elfformat.errors import ElfFormatError
from elfformat.layout import Layout, build_image, resolve_layout, split_words
from elfformat.output import output_name, write_hex_files

__all__ = [
    "ElfFormatError",
    "Layout",
    "Segment",
    "build_image",
    "load_segments",
    "output_name",
    "resolve_layout",
    "split_words",
    "write_hex_files",
]
