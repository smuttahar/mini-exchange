from __future__ import annotations

import gzip
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

from src.feed_parser import (
    BookSnapshotEvent,
    LevelUpdateEvent,
    TradeEvent,
    parse_message,
)
from src.market_book import MarketBook


ReplayEvent = BookSnapshotEvent | LevelUpdateEvent | TradeEvent


@dataclass(frozen=True)
class ReplayRecord:
    """One persisted recorder record and its location in the source file."""

    received_at: str | None
    raw_message: str | dict
    file_path: Path
    line_number: int


@dataclass
class ReplayStats:
    """Counters describing one completed replay."""

    records_read: int = 0
    market_data_messages: int = 0
    parsed_events: int = 0
    snapshots_applied: int = 0
    updates_applied: int = 0
    trades_seen: int = 0
    ignored_messages: int = 0
    ignored_product_events: int = 0
    connections_seen: int = 0


EventCallback = Callable[[ReplayEvent, ReplayRecord], None]


class MarketDataReplay:
    """
    Replay recorded Coinbase JSONL.GZ market data in file/record order.

    A new connection_started record resets the local book. The replay then
    waits for that connection's fresh snapshot before applying L2 updates.

    Trade events are exposed to the optional callback but do not alter the
    order book. Heartbeats and other unsupported channels are ignored by
    parse_message().
    """

    def __init__(
        self,
        product_id: str,
        source: str | Path | Iterable[str | Path],
        on_event: EventCallback | None = None,
    ) -> None:
        if not isinstance(product_id, str) or not product_id:
            raise ValueError("product_id must be a non-empty string.")

        self.product_id = product_id
        self.source = source
        self.on_event = on_event
        self.book = MarketBook(product_id)
        self.stats = ReplayStats()

    def _resolve_files(self) -> list[Path]:
        """Resolve a file, directory, or explicit ordered collection of files."""

        if isinstance(self.source, (str, Path)):
            source_path = Path(self.source)

            if source_path.is_dir():
                files = sorted(source_path.glob("*.jsonl.gz"))
            elif source_path.is_file():
                files = [source_path]
            else:
                raise FileNotFoundError(
                    f"Replay source does not exist: {source_path}"
                )
        else:
            files = [Path(item) for item in self.source]

            missing = [path for path in files if not path.is_file()]
            if missing:
                raise FileNotFoundError(
                    f"Replay file does not exist: {missing[0]}"
                )

        if not files:
            raise FileNotFoundError(
                "No .jsonl.gz recording files found in replay source."
            )

        return files

    def _iter_records(self):
        """Yield persisted records in source-file and line order."""

        for path in self._resolve_files():
            with gzip.open(path, "rt", encoding="utf-8") as handle:
                for line_number, line in enumerate(handle, start=1):
                    try:
                        record = json.loads(line)
                    except json.JSONDecodeError as error:
                        raise ValueError(
                            f"Invalid JSON in {path}, line {line_number}."
                        ) from error

                    if not isinstance(record, dict):
                        raise ValueError(
                            f"Record in {path}, line {line_number} "
                            "must be a JSON object."
                        )

                    yield path, line_number, record

    def run(self) -> ReplayStats:
        """
        Replay all records and return counters.

        Calling run() again starts a fresh replay from the beginning.
        """

        self.book = MarketBook(self.product_id)
        self.stats = ReplayStats()

        for path, line_number, stored_record in self._iter_records():
            self.stats.records_read += 1

            record_type = stored_record.get("record_type")

            if record_type == "connection_started":
                self.stats.connections_seen += 1
                self.book = MarketBook(self.product_id)
                continue

            if record_type != "market_data":
                continue

            raw_message = stored_record.get("raw_message")
            if not isinstance(raw_message, (str, dict)):
                raise ValueError(
                    f"Missing or invalid raw_message in {path}, "
                    f"line {line_number}."
                )

            replay_record = ReplayRecord(
                received_at=stored_record.get("received_at"),
                raw_message=raw_message,
                file_path=path,
                line_number=line_number,
            )

            try:
                events = parse_message(raw_message)
            except (TypeError, ValueError) as error:
                raise ValueError(
                    f"Could not parse market data in {path}, "
                    f"line {line_number}: {error}"
                ) from error

            self.stats.market_data_messages += 1

            if not events:
                self.stats.ignored_messages += 1
                continue

            for event in events:
                if event.product_id != self.product_id:
                    self.stats.ignored_product_events += 1
                    continue

                if isinstance(event, BookSnapshotEvent):
                    self.book.apply_snapshot(event)
                    self.stats.snapshots_applied += 1

                elif isinstance(event, LevelUpdateEvent):
                    self.book.apply_update(event)
                    self.stats.updates_applied += 1

                elif isinstance(event, TradeEvent):
                    self.stats.trades_seen += 1

                self.stats.parsed_events += 1

                if self.on_event is not None:
                    self.on_event(event, replay_record)

        return self.stats
