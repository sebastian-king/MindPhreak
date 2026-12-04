"""Drive the robot from the interpreted EEG commands.

The interpreter writes the current command to a file and this reads it. That
is a crude channel and it stays, because it is what the Windows-side
interpreter already writes to.

What has changed is what happens when it stops being written. The original
loop sent the last value it read, forever. If the interpreter crashed, the
headset dropped its Bluetooth link, or the file stopped being updated for
any other reason, the robot carried on at the last speed with nobody
steering. A watchdog stops it instead.
"""
from __future__ import annotations

import logging
import time
from typing import Callable, Optional, Protocol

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


def read_command_file(path: str) -> Optional[str]:
    """Read the interpreter's file, tolerating it being mid-write."""
    try:
        with open(path, encoding="utf8") as handle:
            return handle.read()
    except (OSError, UnicodeDecodeError) as exc:
        log.debug("could not read %s: %s", path, exc)
        return None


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
    """Drive until told to stop, always leaving the motors stopped."""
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
        # Whatever happened, the robot does not keep rolling.
        port.write(STOP.encode())
