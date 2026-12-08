#!/usr/bin/python3
"""qubes-core-admin-linux commit B: print only the progress bar that changed"""


def sub(path, old, new, count=1):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    assert text.count(old) == count, (path, old, text.count(old))
    with open(path, "w", encoding="utf-8") as f:
        f.write(text.replace(old, new))


U = "vmupdate/update_manager.py"
sub(U, """import argparse
import os
""", """import argparse
import math
import os
""")

sub(U, """class TerminalMultiBar:
    \"\"\"
    Handles multiple progress bars in terminal.
    \"\"\"

    def __init__(self) -> None:
        self.progresses: list[SimpleTerminalBar] = []

    def print(self) -> None:
        for progress in self.progresses:
            print(progress, file=sys.stderr, flush=True)


class SimpleTerminalBar:
    \"\"\"
    Simple progress bar for terminal output. Could be used by TerminalMultiBar.
    \"\"\"

    PARENT_MULTI_BAR = None
    DOWNLOAD_ONLY = False

    def __init__(
        self, total: int | float, position: int, desc: Optional[str]
    ) -> None:
        assert SimpleTerminalBar.PARENT_MULTI_BAR is not None
        assert position == len(SimpleTerminalBar.PARENT_MULTI_BAR.progresses)
        SimpleTerminalBar.PARENT_MULTI_BAR.progresses.append(self)
        self.desc: str = desc
        self.progress: float | None = 0.0
        self.total: int | float = total
""", """class SimpleTerminalBar:
    \"\"\"
    Simple progress bar for terminal output, one line per change of the
    status or of the whole percent.
    \"\"\"

    DOWNLOAD_ONLY = False

    def __init__(self, total: int | float, position: int, desc: str) -> None:
        self.desc: str = desc
        self.progress: float | None = 0.0
        self.total: int | float = total
        self._printed: tuple[str, int | None] | None = None
""")

sub(U, """    def reset(self, total: int | float | None = None) -> None:
        if total is not None:
            self.total = total
        self.progress = None
        assert SimpleTerminalBar.PARENT_MULTI_BAR is not None
        SimpleTerminalBar.PARENT_MULTI_BAR.print()

    def update(self, progress: float) -> None:
        if self.progress is None:
            self.progress = 0.0
        self.progress += progress
        assert SimpleTerminalBar.PARENT_MULTI_BAR is not None
        SimpleTerminalBar.PARENT_MULTI_BAR.print()

    def set_description(self, desc: str) -> None:
        self.desc = desc
        assert SimpleTerminalBar.PARENT_MULTI_BAR is not None
        SimpleTerminalBar.PARENT_MULTI_BAR.print()

    def close(self) -> None:
        \"\"\"Implementation of tqdm API\"\"\"

    @staticmethod
    def reinit_class(download_only: bool = False) -> None:
        SimpleTerminalBar.PARENT_MULTI_BAR = TerminalMultiBar()
        SimpleTerminalBar.DOWNLOAD_ONLY = download_only
""", """    def reset(self, total: int | float | None = None) -> None:
        if total is not None:
            self.total = total
        self.progress = None
        self._print()

    def update(self, progress: float) -> None:
        if self.progress is None:
            self.progress = 0.0
        self.progress += progress
        self._print()

    def set_description(self, desc: str) -> None:
        self.desc = desc
        self._print()

    def _print(self) -> None:
        \"\"\"
        Print the line of this bar if its status or its whole percent
        changed since it was last printed.
        \"\"\"
        percent = None
        if self.progress is not None and math.isfinite(self.progress):
            percent = int(self.progress)
        if (self.desc, percent) == self._printed:
            return
        self._printed = (self.desc, percent)
        line = str(self)
        if line:
            print(line, file=sys.stderr, flush=True)

    def close(self) -> None:
        \"\"\"Implementation of tqdm API\"\"\"

    @staticmethod
    def reinit_class(download_only: bool = False) -> None:
        SimpleTerminalBar.DOWNLOAD_ONLY = download_only
""")
