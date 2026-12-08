#!/usr/bin/python3
"""qubes-core-admin-linux commit A: validate progress values from qubes"""


def sub(path, old, new, count=1):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    assert text.count(old) == count, (path, old, text.count(old))
    with open(path, "w", encoding="utf-8") as f:
        f.write(text.replace(old, new))


Q = "vmupdate/qube_connection.py"
sub(Q, """import argparse
import os
""", """import argparse
import math
import os
""")

sub(Q, """            if not progress_finished:
                try:
                    progress = float(line)
                except ValueError:
                    try:
                        progress = float(line.split()[-1])
                    except ValueError:
                        self.status_notifier.put(
                            FormatedLine(self.qube.name, "err", line)
                        )
                        continue

                if progress == 100.0:
""", """            if not progress_finished:
                progress = self._parse_progress(line)
                if progress is None:
                    self.status_notifier.put(
                        FormatedLine(self.qube.name, "err", line)
                    )
                    continue

                if progress == 100.0:
""")

sub(Q, """        proc.stderr.close()
        self.logger.debug("Agent stderr closed.")

        return b""
""", """        proc.stderr.close()
        self.logger.debug("Agent stderr closed.")

        return b""

    @staticmethod
    def _parse_progress(line: str) -> Optional[float]:
        \"\"\"
        Return the percentage at the end of a line from the qube, limited to
        0-100, or None if the line does not end with a finite number.
        \"\"\"
        words = line.split()
        if not words:
            return None
        try:
            progress = float(words[-1])
        except ValueError:
            return None
        if not math.isfinite(progress):
            return None
        return min(max(progress, 0.0), 100.0)
""")
