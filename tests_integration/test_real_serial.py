"""Integration tests over a real serial port.

The unit suite writes to a FakePort, which is a Python object. These open
an actual tty through pyserial, the same way the Pi talks to the Arduino,
so the bytes go through the kernel's line discipline and come back out the
other end. That covers what a fake cannot: that Drive.encode() produces
bytes a serial port accepts, and that the final stop really reaches the
wire when the loop unwinds.

POSIX only, so skipped on Windows.
"""
import os
import time

import pytest

serial = pytest.importorskip("serial")
pty = pytest.importorskip("pty")

from mindphreak.commands import STOP, Drive
from mindphreak.drive import Watchdog, run, step

pytestmark = pytest.mark.skipif(
    os.name != "posix", reason="needs a POSIX pty"
)


@pytest.fixture
def wire():
    """A pyserial port on one end, a raw fd on the other."""
    controller, peripheral = pty.openpty()
    port = serial.Serial(os.ttyname(peripheral), 115200, timeout=1)
    try:
        yield port, controller
    finally:
        port.close()
        os.close(controller)
        os.close(peripheral)


def drain(fd, settle=0.2):
    time.sleep(settle)
    os.set_blocking(fd, False)
    out = b""
    try:
        while True:
            chunk = os.read(fd, 4096)
            if not chunk:
                break
            out += chunk
    except BlockingIOError:
        pass
    return out


def test_a_command_reaches_a_real_tty(wire):
    port, other_end = wire
    step(port, "120 -80", Watchdog())
    assert b"120 -80" in drain(other_end)


def test_the_stop_really_reaches_the_wire_when_the_loop_unwinds(wire):
    # The finally block is the one piece of this that has to work on
    # hardware, because it is what stops the chair.
    port, other_end = wire
    calls = {"n": 0}

    def read():
        calls["n"] += 1
        return "200 200"

    run(port, read, Watchdog(), sleep=lambda s: None,
        stop_when=lambda: calls["n"] >= 3)
    assert drain(other_end).endswith(b"0 0")


def test_the_motors_stop_on_the_wire_even_when_reading_raises(wire):
    port, other_end = wire

    def read():
        raise OSError("the interpreter went away")

    with pytest.raises(OSError):
        run(port, read, Watchdog(), sleep=lambda s: None)
    assert drain(other_end).endswith(b"0 0")


def test_a_stale_file_stops_the_motors_on_the_wire(wire, tmp_path):
    # End to end over a real port: the writer dies, the file stays on disk
    # holding a valid command, and the robot still stops.
    from mindphreak.drive import fresh_text, read_command_file

    port, other_end = wire
    path = tmp_path / "filedrive.txt"
    path.write_text("255 255", encoding="utf8")
    written_at = path.stat().st_mtime
    now = {"t": written_at}

    def read():
        now["t"] += 0.5
        text, mtime = read_command_file(str(path))
        return fresh_text(text, mtime, ttl=1.0, now=now["t"])

    calls = {"n": 0}

    def stop_when():
        calls["n"] += 1
        return calls["n"] > 10

    run(port, read, Watchdog(ttl=1.0), sleep=lambda s: None, stop_when=stop_when)
    assert drain(other_end).endswith(b"0 0")
