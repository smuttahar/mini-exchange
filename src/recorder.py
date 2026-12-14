
import gzip
import json
import time
from datetime import datetime
from pathlib import Path


class HourlyRecorder:
    """Write timestamped market-data and connection records to hourly gzip JSONL files."""

    def __init__(
        self,
        data_dir=Path("data/raw"),
        flush_interval_seconds=1.0,
        monotonic_clock=None,
        wall_clock=None,
    ):
        if flush_interval_seconds <= 0:
            raise ValueError("flush_interval_seconds must be positive")

        self.data_dir = Path(data_dir)
        self.flush_interval_seconds = float(flush_interval_seconds)
        self._monotonic = monotonic_clock or time.monotonic
        self._wall_clock = wall_clock or (
            lambda: datetime.now().astimezone()
        )

        self.file = None
        self.current_hour = None
        self._last_flush = None

    def _open_file_for_time(self, now):
        hour = now.strftime("%Y-%m-%d_%H")

        if hour == self.current_hour:
            return

        self.close()
        self.data_dir.mkdir(parents=True, exist_ok=True)

        filename = f"coinbase_btc_usd_{hour}.jsonl.gz"
        filepath = self.data_dir / filename

        self.file = gzip.open(filepath, "at", encoding="utf-8")
        self.current_hour = hour
        self._last_flush = self._monotonic()

    def _write_record(self, record, received_at=None):
        timestamp = (
            received_at
            if received_at is not None
            else self._wall_clock()
        )

        self._open_file_for_time(timestamp)

        record["received_at"] = timestamp.isoformat()
        self.file.write(
            json.dumps(record, separators=(",", ":")) + "\n"
        )

        current_time = self._monotonic()

        if current_time - self._last_flush >= self.flush_interval_seconds:
            self.flush()
            self._last_flush = current_time

    def write(self, raw_message, received_at=None):
        """Record one raw WebSocket message."""
        self._write_record(
            {
                "record_type": "market_data",
                "raw_message": raw_message,
            },
            received_at=received_at,
        )

    def write_connection_started(self, received_at=None):
        """Record that a new WebSocket connection has been established."""
        self._write_record(
            {
                "record_type": "connection_started",
            },
            received_at=received_at,
        )

    def flush(self):
        if self.file is not None:
            self.file.flush()

    def close(self):
        if self.file is not None:
            self.flush()
            self.file.close()
            self.file = None
            self.current_hour = None
            self._last_flush = None
