#!/usr/bin/python3
"""qubes-desktop-linux-manager: handle non-finite progress in the updater"""
import sys


def sub(path, old, new, count=1):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    assert text.count(old) == count, (path, old, text.count(old))
    with open(path, "w", encoding="utf-8") as f:
        f.write(text.replace(old, new))


if "--tests" in sys.argv:
    T = "qui/updater/tests/test_progress_page.py"
    with open(T, encoding="utf-8") as f:
        text = f.read()
    text = text.rstrip("\n") + """


# run idle callbacks right away
@patch("gi.repository.GLib.idle_add", lambda func, *args: func(*args))
def test_handle_err_line_progress_values(
    real_builder,
    mock_next_button,
    mock_cancel_button,
    mock_label,
    updateable_vms_list,
):
    sut = ProgressPage(
        real_builder,
        Mock(),
        mock_label,
        mock_next_button,
        mock_cancel_button,
        Mock(),
    )
    rows = {row.name: row for row in updateable_vms_list}
    row = updateable_vms_list[0]
    for info, expected in (
        ("42.7", 42),
        ("nan", 42),
        ("inf", 42),
        ("-Infinity", 42),
        ("1e999", 42),
        ("garbage", 42),
        ("250", 100),
        ("-3", 0),
    ):
        sut.handle_err_line(f"{row.name} updating {info}\\n".encode(), rows)
        assert row.get_update_progress() == expected
"""
    with open(T, "w", encoding="utf-8") as f:
        f.write(text)

if "--code" in sys.argv:
    P = "qui/updater/progress_page.py"
    sub(P, """import gc
import io
import re
""", """import gc
import io
import math
import re
""")
    sub(P, """            if status == "updating":
                progress = int(float(info))
                GLib.idle_add(rows[name].set_update_progress, progress)
""", """            if status == "updating":
                percent = float(info)
                if not math.isfinite(percent):
                    return
                progress = int(min(max(percent, 0.0), 100.0))
                GLib.idle_add(rows[name].set_update_progress, progress)
""")
