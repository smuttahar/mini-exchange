
import gzip
import json
from datetime import datetime, timezone

from src.recorder import HourlyRecorder


class FakeMonotonic:
    def __init__(self):
        self.value = 0.0

    def __call__(self):
        return self.value

    def advance(self, seconds):
        self.value += seconds


def test_records_market_data_and_connection_marker(tmp_path):
    now = datetime(2026, 12, 7, 12, 30, tzinfo=timezone.utc)
    recorder = HourlyRecorder(
        data_dir=tmp_path,
        wall_clock=lambda: now,
    )

    recorder.write_connection_started()
    recorder.write('{"channel":"l2_data"}')
    recorder.close()

    files = list(tmp_path.glob("*.jsonl.gz"))
    assert len(files) == 1

    with gzip.open(files[0], "rt", encoding="utf-8") as file:
        records = [json.loads(line) for line in file]

    assert records[0]["record_type"] == "connection_started"
    assert records[0]["received_at"] == now.isoformat()
    assert records[1]["record_type"] == "market_data"
    assert records[1]["raw_message"] == '{"channel":"l2_data"}'
    assert records[1]["received_at"] == now.isoformat()


def test_preserves_explicit_receive_timestamp(tmp_path):
    fallback_time = datetime(
        2026, 12, 7, 12, 30, tzinfo=timezone.utc
    )
    received_at = datetime(
        2026, 12, 7, 12, 31, 15, 123456,
        tzinfo=timezone.utc,
    )

    recorder = HourlyRecorder(
        data_dir=tmp_path,
        wall_clock=lambda: fallback_time,
    )

    recorder.write("message", received_at=received_at)
    recorder.close()

    files = list(tmp_path.glob("*.jsonl.gz"))

    with gzip.open(files[0], "rt", encoding="utf-8") as file:
        record = json.loads(file.readline())

    assert record["received_at"] == received_at.isoformat()


def test_flush_occurs_after_configured_interval(tmp_path):
    monotonic = FakeMonotonic()
    now = datetime(2026, 12, 7, 12, 30, tzinfo=timezone.utc)

    recorder = HourlyRecorder(
        data_dir=tmp_path,
        flush_interval_seconds=1.0,
        monotonic_clock=monotonic,
        wall_clock=lambda: now,
    )

    recorder.write("first")
    assert recorder.file is not None
    assert recorder._last_flush == 0.0

    monotonic.advance(0.5)
    recorder.write("second")
    assert recorder._last_flush == 0.0

    monotonic.advance(0.6)
    recorder.write("third")
    assert recorder._last_flush == 1.1

    recorder.close()


def test_close_flushes_and_closes_file(tmp_path):
    now = datetime(2026, 12, 7, 12, 30, tzinfo=timezone.utc)
    recorder = HourlyRecorder(
        data_dir=tmp_path,
        wall_clock=lambda: now,
    )

    recorder.write("message")
    open_file = recorder.file
    recorder.close()

    assert open_file.closed
    assert recorder.file is None


def test_hourly_rotation_creates_separate_files(tmp_path):
    current = [
        datetime(2026, 12, 7, 12, 59, tzinfo=timezone.utc)
    ]

    recorder = HourlyRecorder(
        data_dir=tmp_path,
        wall_clock=lambda: current[0],
    )

    recorder.write("before-hour")

    current[0] = datetime(
        2026, 12, 7, 13, 0, tzinfo=timezone.utc
    )
    recorder.write("after-hour")
    recorder.close()

    files = sorted(tmp_path.glob("*.jsonl.gz"))
    assert len(files) == 2
