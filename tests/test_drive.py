import pytest

from mindphreak.commands import STOP, Drive
from mindphreak.drive import Watchdog, read_command_file, run, step


class FakePort:
    def __init__(self):
        self.written = []

    def write(self, data):
        self.written.append(data)


class FakeClock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


@pytest.fixture
def clock():
    return FakeClock()


class TestWatchdog:
    def test_a_fresh_command_passes_through(self, clock):
        w = Watchdog(clock=clock)
        assert w.offer(Drive(100, 100)) == Drive(100, 100)

    def test_nothing_before_any_command_is_a_stop(self, clock):
        assert Watchdog(clock=clock).offer(None) == STOP

    def test_a_brief_gap_holds_the_last_command(self, clock):
        w = Watchdog(ttl=1.0, clock=clock)
        w.offer(Drive(100, 100))
        clock.advance(0.5)
        assert w.offer(None) == Drive(100, 100)

    def test_a_long_gap_stops_the_robot(self, clock):
        # This is the bug being fixed: the old loop drove on forever at the
        # last speed it had seen.
        w = Watchdog(ttl=1.0, clock=clock)
        w.offer(Drive(100, 100))
        clock.advance(5.0)
        assert w.offer(None) == STOP
        assert w.expiries == 1

    def test_expiry_is_reported_once(self, clock):
        w = Watchdog(ttl=1.0, clock=clock)
        w.offer(Drive(100, 100))
        clock.advance(5.0)
        w.offer(None)
        w.offer(None)
        assert w.expiries == 1

    def test_an_already_stopped_robot_is_not_an_expiry(self, clock):
        w = Watchdog(ttl=1.0, clock=clock)
        w.offer(STOP)
        clock.advance(5.0)
        assert w.offer(None) == STOP
        assert w.expiries == 0

    def test_a_new_command_resets_the_timer(self, clock):
        w = Watchdog(ttl=1.0, clock=clock)
        w.offer(Drive(100, 100))
        clock.advance(0.8)
        w.offer(Drive(50, 50))
        clock.advance(0.8)
        assert w.offer(None) == Drive(50, 50)

    def test_a_nonsense_ttl_is_rejected(self):
        with pytest.raises(ValueError):
            Watchdog(ttl=0)


class TestStep:
    def test_a_good_command_reaches_the_port(self, clock):
        port = FakePort()
        step(port, "120 -80", Watchdog(clock=clock))
        assert port.written == [b"120 -80"]

    def test_junk_does_not_reach_the_port(self, clock):
        port = FakePort()
        step(port, "fast please", Watchdog(clock=clock))
        assert port.written == [b"0 0"]


class TestRun:
    def test_the_motors_are_stopped_on_the_way_out(self, clock):
        port = FakePort()
        calls = {"n": 0}

        def read():
            calls["n"] += 1
            return "120 120"

        run(port, read, Watchdog(clock=clock), sleep=lambda s: None,
            stop_when=lambda: calls["n"] >= 3)
        assert port.written[-1] == b"0 0"

    def test_the_stop_word_ends_the_loop(self, clock):
        port = FakePort()
        run(port, lambda: "STOP", Watchdog(clock=clock), sleep=lambda s: None)
        assert port.written == [b"0 0"]

    def test_the_motors_stop_even_if_reading_blows_up(self, clock):
        port = FakePort()

        def read():
            raise OSError("the file went away")

        with pytest.raises(OSError):
            run(port, read, Watchdog(clock=clock), sleep=lambda s: None)
        assert port.written[-1] == b"0 0"


class TestReadCommandFile:
    def test_reads_a_file(self, tmp_path):
        path = tmp_path / "filedrive.txt"
        path.write_text("120 120", encoding="utf8")
        assert read_command_file(str(path)) == "120 120"

    def test_a_missing_file_is_not_fatal(self, tmp_path):
        assert read_command_file(str(tmp_path / "nope.txt")) is None
