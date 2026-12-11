
import json
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any


@dataclass(frozen=True)
class BookLevel:
    """One price level contained in an order-book snapshot."""

    side: str
    event_time: str
    price: Decimal
    quantity: Decimal


@dataclass(frozen=True)
class BookSnapshotEvent:
    """A complete Level 2 order-book snapshot."""

    product_id: str
    sequence_num: int | None
    timestamp: str | None
    levels: tuple[BookLevel, ...]


@dataclass(frozen=True)
class LevelUpdateEvent:
    """An update to one existing or new order-book price level."""

    product_id: str
    sequence_num: int | None
    timestamp: str | None
    side: str
    event_time: str
    price: Decimal
    new_quantity: Decimal


@dataclass(frozen=True)
class TradeEvent:
    """One individual market trade."""

    product_id: str
    sequence_num: int | None
    timestamp: str | None
    trade_id: str
    price: Decimal
    size: Decimal
    trade_time: str
    side: str


def _require_dict(value: Any, field_name: str) -> dict:
    if not isinstance(value, dict):
        raise ValueError(f"{field_name} must be an object.")

    return value


def _require_list(value: Any, field_name: str) -> list:
    if not isinstance(value, list):
        raise ValueError(f"{field_name} must be a list.")

    return value


def _require_string(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{field_name} must be a non-empty string.")

    return value


def _to_decimal(value: Any, field_name: str) -> Decimal:
    if isinstance(value, bool):
        raise ValueError(f"{field_name} must be a valid number.")

    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError(f"{field_name} must be a valid number.") from None

    if not result.is_finite():
        raise ValueError(f"{field_name} must be finite.")

    return result


def _get_sequence_num(message: dict) -> int | None:
    value = message.get("sequence_num")

    if value is None:
        return None

    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("sequence_num must be an integer.")

    return value


def _get_timestamp(message: dict) -> str | None:
    value = message.get("timestamp")

    if value is None:
        return None

    return _require_string(value, "timestamp")


def _parse_book_level(raw_level: Any) -> BookLevel:
    level = _require_dict(raw_level, "book level")

    side = _require_string(level.get("side"), "side")
    if side not in {"bid", "offer"}:
        raise ValueError("Level 2 side must be 'bid' or 'offer'.")

    event_time = _require_string(level.get("event_time"), "event_time")
    price = _to_decimal(level.get("price_level"), "price_level")
    quantity = _to_decimal(level.get("new_quantity"), "new_quantity")

    if price <= 0:
        raise ValueError("price_level must be greater than zero.")

    if quantity < 0:
        raise ValueError("new_quantity cannot be negative.")

    return BookLevel(
        side=side,
        event_time=event_time,
        price=price,
        quantity=quantity,
    )


def _parse_l2_message(message: dict) -> list:
    sequence_num = _get_sequence_num(message)
    timestamp = _get_timestamp(message)

    events = _require_list(message.get("events"), "events")
    parsed_events = []

    for raw_event in events:
        event = _require_dict(raw_event, "event")

        event_type = _require_string(event.get("type"), "event type")
        product_id = _require_string(event.get("product_id"), "product_id")
        raw_updates = _require_list(event.get("updates"), "updates")

        if event_type == "snapshot":
            levels = tuple(
                _parse_book_level(raw_level)
                for raw_level in raw_updates
            )

            parsed_events.append(
                BookSnapshotEvent(
                    product_id=product_id,
                    sequence_num=sequence_num,
                    timestamp=timestamp,
                    levels=levels,
                )
            )

        elif event_type == "update":
            for raw_level in raw_updates:
                level = _parse_book_level(raw_level)

                parsed_events.append(
                    LevelUpdateEvent(
                        product_id=product_id,
                        sequence_num=sequence_num,
                        timestamp=timestamp,
                        side=level.side,
                        event_time=level.event_time,
                        price=level.price,
                        new_quantity=level.quantity,
                    )
                )

        else:
            raise ValueError(
                f"Unsupported l2_data event type: {event_type}"
            )

    return parsed_events


def _parse_market_trades_message(message: dict) -> list:
    sequence_num = _get_sequence_num(message)
    timestamp = _get_timestamp(message)

    events = _require_list(message.get("events"), "events")
    parsed_events = []

    for raw_event in events:
        event = _require_dict(raw_event, "event")
        raw_trades = _require_list(event.get("trades"), "trades")

        for raw_trade in raw_trades:
            trade = _require_dict(raw_trade, "trade")

            product_id = _require_string(
                trade.get("product_id"), "product_id"
            )
            trade_id = _require_string(
                trade.get("trade_id"), "trade_id"
            )
            trade_time = _require_string(trade.get("time"), "time")
            side = _require_string(trade.get("side"), "trade side")

            if side not in {"BUY", "SELL"}:
                raise ValueError("Trade side must be 'BUY' or 'SELL'.")

            price = _to_decimal(trade.get("price"), "trade price")
            size = _to_decimal(trade.get("size"), "trade size")

            if price <= 0:
                raise ValueError("Trade price must be greater than zero.")

            if size <= 0:
                raise ValueError("Trade size must be greater than zero.")

            parsed_events.append(
                TradeEvent(
                    product_id=product_id,
                    sequence_num=sequence_num,
                    timestamp=timestamp,
                    trade_id=trade_id,
                    price=price,
                    size=size,
                    trade_time=trade_time,
                    side=side,
                )
            )

    return parsed_events


def parse_message(raw_message: str | dict) -> list:
    """
    Parse one raw Coinbase WebSocket message.

    Accepts either:
    - A JSON string from the recorder's raw_message field.
    - A dictionary that has already been decoded from JSON.

    Returns a list containing normalized events:
    BookSnapshotEvent, LevelUpdateEvent, or TradeEvent.

    Unrelated channels, such as heartbeats, return an empty list.
    """

    if isinstance(raw_message, str):
        try:
            message = json.loads(raw_message)
        except json.JSONDecodeError as error:
            raise ValueError("raw_message is not valid JSON.") from error

    elif isinstance(raw_message, dict):
        message = raw_message

    else:
        raise ValueError("raw_message must be a JSON string or dictionary.")

    message = _require_dict(message, "message")
    channel = _require_string(message.get("channel"), "channel")

    if channel == "l2_data":
        return _parse_l2_message(message)

    if channel == "market_trades":
        return _parse_market_trades_message(message)

    # Ignore channels that do not produce one of our three event types.
    return []
