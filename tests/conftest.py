from __future__ import annotations

import os
import re
import shlex
import socket
import subprocess
from typing import Any

import pytest

_CI_MARKS = {"unit", "model", "integration", "synthetic_plumbing", "live"}
_EXTERNAL_TOOL_BLOCKLIST = {
    "gipaw.x",
    "orca",
    "pw.x",
    "qsub",
    "sbatch",
    "vasp_gam",
    "vasp_std",
}


def command_is_blocked(command: Any) -> bool:
    """Detect blocked executables in subprocess string and sequence forms."""
    if isinstance(command, (bytes, os.PathLike)):
        command = os.fsdecode(command)
    values = (command,) if isinstance(command, str) else command
    try:
        text_values = [
            os.fsdecode(value)
            if isinstance(value, (bytes, os.PathLike))
            else str(value)
            for value in values
        ]
    except TypeError:
        text_values = [os.fsdecode(command)]

    boundary = r"(?<![A-Za-z0-9_.-]){}(?![A-Za-z0-9_.-])"
    pattern = re.compile(
        "|".join(boundary.format(re.escape(tool)) for tool in _EXTERNAL_TOOL_BLOCKLIST)
    )
    candidates = list(text_values)
    for value in text_values:
        try:
            candidates.extend(shlex.split(value))
        except ValueError:
            pass
    return any(pattern.search(candidate) for candidate in candidates)


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if not any(item.get_closest_marker(mark) for mark in _CI_MARKS):
            item.add_marker("unit")


@pytest.fixture(autouse=True)
def offline_default_guard(
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
):
    if request.node.get_closest_marker("live"):
        yield
        return

    def reject_network(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("default tests must not access the network")

    monkeypatch.setattr(socket, "create_connection", reject_network)
    monkeypatch.setattr(socket.socket, "connect", reject_network)
    monkeypatch.setattr(socket.socket, "connect_ex", reject_network)

    original_run = subprocess.run
    original_popen = subprocess.Popen

    def guarded_run(command: Any, *args: Any, **kwargs: Any):
        if command_is_blocked(command):
            raise AssertionError("default tests must not launch DFT or scheduler tools")
        return original_run(command, *args, **kwargs)

    def guarded_popen(command: Any, *args: Any, **kwargs: Any):
        if command_is_blocked(command):
            raise AssertionError("default tests must not launch DFT or scheduler tools")
        return original_popen(command, *args, **kwargs)

    monkeypatch.setattr(subprocess, "run", guarded_run)
    monkeypatch.setattr(subprocess, "Popen", guarded_popen)
    yield
