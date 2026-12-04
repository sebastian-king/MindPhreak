import pytest

from mindphreak.commands import SPEED_MAX, SPEED_MIN, STOP, Drive, clamp, parse


class TestParse:
    def test_reads_two_speeds(self):
        assert parse("120 -80") == Drive(120, -80)

    def test_tolerates_surrounding_whitespace(self):
        assert parse("  120   -80 \n") == Drive(120, -80)

    def test_the_stop_word_is_a_full_stop(self):
        assert parse("STOP") == STOP
        assert parse("stop") == STOP

    @pytest.mark.parametrize("text", [None, "", "   ", "\n"])
    def test_nothing_useful_gives_none(self, text):
        assert parse(text) is None

    @pytest.mark.parametrize("text", ["120", "120 80 40", "fast slow", "12.5 80", "120,80"])
    def test_malformed_commands_are_refused(self, text):
        # The original wrote whatever it read straight to the motor driver.
        assert parse(text) is None

    def test_a_half_written_file_is_refused(self):
        assert parse("12") is None


class TestClamping:
    def test_values_in_range_are_untouched(self):
        assert parse("200 -200") == Drive(200, -200)

    def test_too_fast_is_brought_back_to_the_limit(self):
        assert parse("9999 -9999") == Drive(SPEED_MAX, SPEED_MIN)

    def test_clamp_bounds_both_ways(self):
        assert clamp(10 ** 6) == SPEED_MAX
        assert clamp(-(10 ** 6)) == SPEED_MIN
        assert clamp(0) == 0


class TestEncoding:
    def test_encodes_to_bytes_for_the_serial_port(self):
        # Python 3 will not write a str to a serial port.
        assert Drive(120, -80).encode() == b"120 -80"
        assert isinstance(Drive(0, 0).encode(), bytes)

    def test_stop_encodes_as_the_sketch_expects(self):
        assert STOP.encode() == b"0 0"

    def test_is_stopped_only_when_both_are_zero(self):
        assert Drive(0, 0).is_stopped
        assert not Drive(0, 1).is_stopped
