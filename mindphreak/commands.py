"""Parse and bound the drive commands before they reach the motors.

A command is two motor speeds separated by a space, as the Arduino sketch
expects:

    "120 120"   both forward
    "0 0"       stopped
    "-80 80"    turning on the spot

The original passed whatever it read straight through to the serial port. A
half-written file, or a stray byte, went to the motor controller as-is. On a
chassis that is a jerk. On the wheelchair this was pitched at, it is worse,
so everything is checked and bounded here.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

# What the motor driver accepts. Anything outside is clamped rather than
# rejected, because a command that is merely too fast still says which way
# the wearer wanted to go.
SPEED_MIN = -255
SPEED_MAX = 255

STOP_WORD = "STOP"


@dataclass(frozen=True)
class Drive:
    left: int
    right: int

    def encode(self) -> bytes:
        """The bytes the Arduino reads. Python 3 will not send a str."""
        return f"{self.left} {self.right}".encode("ascii")

    @property
    def is_stopped(self) -> bool:
        return self.left == 0 and self.right == 0


STOP = Drive(0, 0)


def clamp(speed: int) -> int:
    return max(SPEED_MIN, min(SPEED_MAX, speed))


def parse(text: Optional[str]) -> Optional[Drive]:
    """Read one command. Returns None for anything unusable.

    Returning None rather than raising keeps the drive loop simple, and the
    loop treats None as "no fresh command", which the watchdog then handles.
    """
    if text is None:
        return None
    cleaned = text.strip()
    if not cleaned:
        return None
    if cleaned.upper() == STOP_WORD:
        return STOP

    parts = cleaned.split()
    if len(parts) != 2:
        return None
    try:
        left, right = (int(p) for p in parts)
    except ValueError:
        return None
    return Drive(clamp(left), clamp(right))
