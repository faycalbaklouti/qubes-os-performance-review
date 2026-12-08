#!/usr/bin/python3
"""Proposed change for vmupdate/update_manager.py (run in a
qubes-core-admin-linux tree): with --just-print-progress, print only the bar
that changed, and only when what the GUI shows changes (status or whole
percent). The line format stays the same."""

PATH = "vmupdate/update_manager.py"


def sub(text, old, new):
    assert text.count(old) == 1, old
    return text.replace(old, new)


with open(PATH) as f:
    t = f.read()

t = sub(t, '''        self.desc: str = desc
        self.progress: float | None = 0.0
        self.total: int | float = total
''', '''        self.desc: str = desc
        self.progress: float | None = 0.0
        self.total: int | float = total
        # what was printed last: (status, whole percent)
        self._last_printed: tuple | None = None
''')

t = sub(t, '''        if total is not None:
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
''', '''        if total is not None:
            self.total = total
        self.progress = None
        self._print_if_changed()

    def update(self, progress: float) -> None:
        if self.progress is None:
            self.progress = 0.0
        self.progress += progress
        self._print_if_changed()

    def set_description(self, desc: str) -> None:
        self.desc = desc
        self._print_if_changed()

    def _print_if_changed(self) -> None:
        """Print this bar's line if the status or the whole percent changed.

        Printing every bar on every 0.01% step of any qube made the output
        grow with (number of qubes)^2 and the consumer (the updater GUI) only
        uses the status and int(percent) of each line anyway.
        """
        line = str(self)
        if not line:
            return
        state = (self.desc, None if self.progress is None
                 else int(self.progress))
        if state == self._last_printed:
            return
        self._last_printed = state
        print(line, file=sys.stderr, flush=True)
''')

with open(PATH, "w") as f:
    f.write(t)
print("patched", PATH)
