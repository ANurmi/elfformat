"""Exception type shared by the elfformat modules."""


class ElfFormatError(Exception):
    """An input or option problem the user has to fix.

    The command-line tool reports it as ``elfformat: error: <message>``.
    """
