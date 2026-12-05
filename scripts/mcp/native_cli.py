from __future__ import annotations

import os
import selectors
import signal
import subprocess
import time
from pathlib import Path
from typing import BinaryIO

PROBE_PATH = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"


class NativeCLIError(ValueError):
    """Fixed diagnostic about the trusted, locally configured subprocess."""


def run(
    command: list[str],
    cwd: Path,
    *,
    label: str,
    timeout_seconds: float,
    max_output_bytes: int,
    pass_fds: tuple[int, ...] = (),
    stdin: BinaryIO | None = None,
    expected_exit_codes: tuple[int, ...] = (0,),
) -> bytes:
    deadline = time.monotonic() + timeout_seconds
    with subprocess.Popen(
        command,
        cwd=cwd,
        pass_fds=pass_fds,
        env={"PATH": PROBE_PATH, "LANG": "en_US.UTF-8"},
        stdin=stdin if stdin is not None else subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        start_new_session=True,
    ) as process:
        assert process.stdout is not None
        output = bytearray()
        try:
            with selectors.DefaultSelector() as readable:
                readable.register(process.stdout, selectors.EVENT_READ)
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0 or not readable.select(remaining):
                        raise NativeCLIError(f"{label} timed out.")
                    block = os.read(process.stdout.fileno(), 8192)
                    if not block:
                        break
                    output.extend(block)
                    if len(output) > max_output_bytes:
                        raise NativeCLIError(f"{label} exceeded its output limit.")
            if (
                process.wait(timeout=max(0, deadline - time.monotonic()))
                not in expected_exit_codes
            ):
                raise NativeCLIError(f"{label} failed.")
            return bytes(output)
        finally:
            if process.poll() is None:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait()
