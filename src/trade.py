from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.orderbook import InstrumentConfig


@dataclass(frozen=True)
class Trade:
    """A fill represented internally by integer ticks and quantity units."""

    price_ticks: int
    quantity_units: int
    buy_order_id: int
    sell_order_id: int
    timestamp: datetime
    aggressor_side: str
    instrument: "InstrumentConfig"

    @property
    def price(self) -> Decimal:
        return self.instrument.ticks_to_price(self.price_ticks)

    @property
    def quantity(self) -> Decimal:
        return self.instrument.units_to_quantity(self.quantity_units)
