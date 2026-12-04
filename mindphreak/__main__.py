"""Run the robot.

    python -m mindphreak --port /dev/ttyUSB0 --file filedrive.txt
"""
from __future__ import annotations

import argparse
import logging
import sys

from .drive import (
    DEFAULT_COMMAND_TTL,
    Watchdog,
    fresh_text,
    read_command_file,
    run,
)

log = logging.getLogger("mindphreak")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default="/dev/ttyUSB0")
    parser.add_argument("--baud", type=int, default=115200)
    parser.add_argument("--file", default="filedrive.txt")
    parser.add_argument("--interval", type=float, default=0.25)
    parser.add_argument("--ttl", type=float, default=DEFAULT_COMMAND_TTL,
                        help="stop the motors if no command arrives in this long")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    import serial

    with serial.Serial(args.port, args.baud, timeout=1) as port:
        # Opening the port toggles DTR, which resets the Arduino. The
        # original waited for its first line before sending anything, and
        # without that the first commands land in a rebooting sketch.
        port.readline()
        log.info("connected to %s", args.port)

        def read():
            text, mtime = read_command_file(args.file)
            return fresh_text(text, mtime, args.ttl)

        try:
            run(port, read, Watchdog(ttl=args.ttl), interval=args.interval)
        except KeyboardInterrupt:
            log.info("stopping")
    return 0


if __name__ == "__main__":
    sys.exit(main())
