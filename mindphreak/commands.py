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

# What the motor driver accepts. Anything outside it is refused, not
# clamped. A value past the limit is evidence the frame is corrupt, and
# clamping turns that evidence into a full-speed command. The watchdog
# holds the last good command through a dropped frame, so refusing one
# costs nothing and only a sustained run of corrupt frames stops the chair.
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
    """Saturate a speed. Kept for callers that genuinely want saturation.

    parse() does not use it: see the note on SPEED_MIN above.
    """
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
    # isdigit() is true for non-ASCII digits, which int() then happily
    # accepts, so a corrupt frame could decode as a plausible speed.
    speeds = []
    for part in parts:
        body = part[1:] if part[:1] in "+-" else part
        if not body.isascii() or not body.isdigit():
            return None
        value = int(part)
        if not SPEED_MIN <= value <= SPEED_MAX:
            return None
        speeds.append(value)
    return Drive(*speeds)
