"""Drive the robot from the interpreted EEG commands.

The interpreter writes the current command to a file and this reads it. That
is a crude channel and it stays, because it is what the Windows-side
interpreter already writes to.

What has changed is what happens when it stops being written. The original
loop sent the last value it read, forever. If the interpreter crashed, the
headset dropped its Bluetooth link, or the file stopped being updated for
any other reason, the robot carried on at the last speed with nobody
steering. A watchdog stops it instead.

Freshness comes from the file's modification time, not from the read
succeeding. A dead writer leaves the file on disk holding its last command,
so every read still returns valid text and a watchdog fed on reads alone
would never fire. webdrive.php writes with file_put_contents, which moves
mtime on every write, so mtime is the signal that the other end is alive.
"""
from __future__ import annotations

import logging
import os
import time
from typing import Callable, Optional, Protocol, Tuple

from .commands import STOP, Drive, parse

log = logging.getLogger(__name__)

# How long a command stays good for. Longer than the quarter-second write
# interval, short enough that a stall is caught before the robot has gone
# anywhere.
DEFAULT_COMMAND_TTL = 1.0


class Port(Protocol):
    def write(self, data: bytes) -> None: ...


class Watchdog:
    """Holds the last good command and expires it.

    Every call returns what should be sent to the motors right now, which is
    STOP once nothing fresh has arrived inside the time to live.
    """

    def __init__(
        self,
        ttl: float = DEFAULT_COMMAND_TTL,
        clock: Callable[[], float] = time.monotonic,
    ):
        if ttl <= 0:
            raise ValueError("ttl must be positive")
        self.ttl = ttl
        self.clock = clock
        self._command: Optional[Drive] = None
        self._updated_at: Optional[float] = None
        self.expiries = 0

    def offer(self, command: Optional[Drive]) -> Drive:
        now = self.clock()
        if command is not None:
            self._command = command
            self._updated_at = now
            return command

        if self._updated_at is None:
            return STOP
        if now - self._updated_at > self.ttl:
            if self._command is not None and not self._command.is_stopped:
                log.warning("no command for %.1fs, stopping", now - self._updated_at)
                self.expiries += 1
            self._command = STOP
            return STOP
        return self._command or STOP


def read_command_file(path: str) -> Tuple[Optional[str], Optional[float]]:
    """Read the interpreter's file and when it was last written.

    Returns (text, mtime). The mtime is what tells a live writer from a dead
    one: the contents of a stale file look exactly like a fresh command.
    """
    try:
        stat = os.stat(path)
        with open(path, encoding="utf8") as handle:
            return handle.read(), stat.st_mtime
    except (OSError, UnicodeDecodeError) as exc:
        log.debug("could not read %s: %s", path, exc)
        return None, None


def fresh_text(
    text: Optional[str],
    mtime: Optional[float],
    ttl: float,
    now: Optional[float] = None,
) -> Optional[str]:
    """The text, or None once the file has stopped being written to."""
    if text is None or mtime is None:
        return None
    if now is None:
        now = time.time()
    if now - mtime > ttl:
        return None
    return text


def step(port: Port, raw: Optional[str], watchdog: Watchdog) -> Drive:
    """One pass: parse what we have, ask the watchdog, drive the motors."""
    command = watchdog.offer(parse(raw))
    port.write(command.encode())
    return command


def run(
    port: Port,
    read: Callable[[], Optional[str]],
    watchdog: Optional[Watchdog] = None,
    interval: float = 0.25,
    sleep: Callable[[float], None] = time.sleep,
    stop_when: Optional[Callable[[], bool]] = None,
) -> None:
    """Drive until told to stop, always leaving the motors stopped.

    read() returns the command text, or None when there is nothing fresh.
    Deciding what counts as fresh is the caller's job, because only the
    caller knows where the commands come from.
    """
    watchdog = watchdog or Watchdog()
    try:
        while True:
            if stop_when is not None and stop_when():
                break
            raw = read()
            if raw is not None and raw.strip().upper() == "STOP":
                log.info("stop requested")
                break
            step(port, raw, watchdog)
            sleep(interval)
    finally:
        # Whatever happened, the robot does not keep rolling. A failing
        # write must not replace the exception that brought us here.
        try:
            port.write(STOP.encode())
        except Exception:
            log.exception("could not send the final stop")
