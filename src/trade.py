
from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass
class Trade:
    price: float
    quantity: float
    buy_order_id: int
    sell_order_id: int
    timestamp: datetime

