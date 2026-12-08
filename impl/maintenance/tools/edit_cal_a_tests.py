#!/usr/bin/python3
"""qubes-core-admin-linux commit A: tests for progress values from qubes"""


def sub(path, old, new, count=1):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    assert text.count(old) == count, (path, old, text.count(old))
    with open(path, "w", encoding="utf-8") as f:
        f.write(text.replace(old, new))


T = "vmupdate/tests/test_qube_connection.py"
sub(T, """import io
from unittest.mock import Mock, patch

from vmupdate.qube_connection import QubeConnection
""", """import io
import math
from unittest.mock import Mock, patch

from vmupdate.agent.source.status import FinalStatus, FormatedLine, StatusInfo
from vmupdate.qube_connection import QubeConnection
from vmupdate.update_manager import (
    MultipleUpdateMultipleProgressBar,
    SimpleTerminalBar,
)

# progress reported on stderr by a misbehaving qube
UNTRUSTED_PROGRESS = (
    b"10.5\\n"
    b"nan\\n"
    b"inf\\n"
    b"-Infinity\\n"
    b"1e999\\n"
    b"downloading -inf\\n"
    b"-3\\n"
    b"42\\n"
    b"250\\n"
    b"7\\n"
)


class FakeProc:
    def __init__(self, stderr):
        self.stdout = io.BytesIO(b"")
        self.stderr = io.BytesIO(stderr)

    def wait(self):
        return 0


def run_agent_with_progress(qube, stderr, status_notifier):
    \"\"\"
    Run the agent in a fake qube that writes `stderr`, with progress
    reporting, so that its output goes through the real parsing.
    \"\"\"
    qube.klass = "TemplateVM"
    qube.run_service.return_value = FakeProc(stderr)
    qconn = QubeConnection(
        qube,
        "/run/qubes-update/",
        cleanup=False,
        logger=Mock(),
        show_progress=True,
        status_notifier=status_notifier,
    )
    return qconn.run_entrypoint(["entrypoint"], agent_args=None)


def put_messages(status_notifier):
    return [call.args[0] for call in status_notifier.put.call_args_list]
""")

sub(T, """@patch.object(QubeConnection, "MAX_OUTPUT_BYTES", 4)
def test_read_limited():
""", """def test_progress_from_qube_is_finite_and_limited():
    qube = Mock()
    qube.name = "untrusted"
    status_notifier = Mock()
    run_agent_with_progress(qube, UNTRUSTED_PROGRESS, status_notifier)
    messages = put_messages(status_notifier)
    progress = [msg.info for msg in messages if isinstance(msg, StatusInfo)]
    assert progress == [10.5, 0.0, 42.0, 100.0]
    lines = [msg.message for msg in messages if isinstance(msg, FormatedLine)]
    assert lines == [
        "nan",
        "inf",
        "-Infinity",
        "1e999",
        "downloading -inf",
        "7",
    ]


def test_text_from_qube_is_not_progress():
    qube = Mock()
    qube.name = "untrusted"
    status_notifier = Mock()
    run_agent_with_progress(
        qube,
        b"garbage\\n   \\n12 monkeys\\n1.2.3\\n0x10\\n--\\n\\x1b[31m5\\n50\\n",
        status_notifier,
    )
    messages = put_messages(status_notifier)
    progress = [msg.info for msg in messages if isinstance(msg, StatusInfo)]
    assert progress == [50.0]
    lines = [msg.message for msg in messages if isinstance(msg, FormatedLine)]
    assert lines == [
        "garbage",
        "   ",
        "12 monkeys",
        "1.2.3",
        "0x10",
        "--",
        "[31m5",
    ]


@patch("multiprocessing.Pool")
@patch("multiprocessing.Manager")
def test_progress_from_qube_printed_for_gui(
    mp_manager, mp_pool, test_manager, test_pool, capsys
):
    # what qubes-vm-update --just-print-progress prints for the updater GUI
    mp_manager.return_value = test_manager
    mp_pool.return_value = test_pool
    qube = Mock()
    qube.name = "untrusted"
    SimpleTerminalBar.reinit_class()
    progress_bar = MultipleUpdateMultipleProgressBar(
        dummy=False,
        output=SimpleTerminalBar,
        max_concurrency=1,
        printer=None,
    )
    try:
        progress_bar.add_bar(qube.name)
        run_agent_with_progress(
            qube, UNTRUSTED_PROGRESS, progress_bar.status_notifier
        )
        progress_bar.status_notifier.put(
            StatusInfo.done(qube, FinalStatus.SUCCESS)
        )
        progress_bar.feeding()
    finally:
        progress_bar.close()
    lines = capsys.readouterr().err.splitlines()
    assert lines[-1] == "untrusted done success"
    percents = [
        float(line.split()[2])
        for line in lines
        if line.startswith("untrusted updating ")
    ]
    assert percents
    assert all(math.isfinite(p) and 0 <= p <= 100 for p in percents)


@patch.object(QubeConnection, "MAX_OUTPUT_BYTES", 4)
def test_read_limited():
""")
