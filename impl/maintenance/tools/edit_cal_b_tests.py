#!/usr/bin/python3
"""qubes-core-admin-linux commit B: tests for the progress line output"""


def sub(path, old, new, count=1):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    assert text.count(old) == count, (path, old, text.count(old))
    with open(path, "w", encoding="utf-8") as f:
        f.write(text.replace(old, new))


T = "vmupdate/tests/test_vmupdate.py"
sub(T, '@patch("vmupdate.update_manager.TerminalMultiBar.print")\n', "",
    count=7)
sub(T, "    _print,\n", "", count=7)

sub(T, """import itertools

from unittest.mock import patch

import pytest

import qubesadmin
from vmupdate.agent.source.common.exit_codes import EXIT
from vmupdate.tests.conftest import generate_vm_variations, TestVM, Features
from vmupdate.agent.source.status import FinalStatus
from vmupdate.vmupdate import main
from vmupdate import vmupdate
""", """import itertools

from unittest.mock import Mock, patch

import pytest

import qubesadmin
from vmupdate.agent.source.common.exit_codes import EXIT
from vmupdate.tests.conftest import generate_vm_variations, TestVM, Features
from vmupdate.agent.source.status import FinalStatus, StatusInfo
from vmupdate.update_manager import (
    MultipleUpdateMultipleProgressBar,
    SimpleTerminalBar,
)
from vmupdate.vmupdate import main
from vmupdate import vmupdate
""")

with open(T, encoding="utf-8") as f:
    text = f.read()
text = text.rstrip("\n") + """


@patch("multiprocessing.Pool")
@patch("multiprocessing.Manager")
def test_progress_lines_grow_linearly(
    mp_manager, mp_pool, test_manager, test_pool, capsys
):
    # --just-print-progress output when 6 qubes report 200 steps each
    mp_manager.return_value = test_manager
    mp_pool.return_value = test_pool
    qubes_count, steps = 6, 200
    qubes = []
    for i in range(qubes_count):
        qube = Mock()
        qube.name = f"vm{i}"
        qubes.append(qube)
    SimpleTerminalBar.reinit_class()
    progress_bar = MultipleUpdateMultipleProgressBar(
        dummy=False,
        output=SimpleTerminalBar,
        max_concurrency=1,
        printer=None,
    )
    try:
        for qube in qubes:
            progress_bar.add_bar(qube.name)
        for step in range(1, steps + 1):
            for qube in qubes:
                progress_bar.status_notifier.put(
                    StatusInfo.updating(qube, step * 100 / steps)
                )
        for qube in qubes:
            progress_bar.status_notifier.put(
                StatusInfo.done(qube, FinalStatus.SUCCESS)
            )
        progress_bar.feeding()
    finally:
        progress_bar.close()
    lines = capsys.readouterr().err.splitlines()
    # not one line for every bar on every step of any qube
    assert len(lines) <= qubes_count * (steps + 2)
    for qube in qubes:
        own = [line for line in lines if line.split()[0] == qube.name]
        assert own[0] == f"{qube.name} updating 0.0"
        assert own[-2:] == [
            f"{qube.name} updating 100.0",
            f"{qube.name} done success",
        ]
        percents = [int(float(line.split()[2])) for line in own[:-1]]
        assert percents == list(range(101))
"""
with open(T, "w", encoding="utf-8") as f:
    f.write(text)
