"""The shapes of our data."""
from dataclasses import dataclass, field


@dataclass
class User:
    id: int
    username: str
    is_staff: bool = False


@dataclass
class Dish:
    name: str
    price: int
    cook_seconds: float


@dataclass
class OrderItem:
    dish: str
    quantity: int
    total: int


@dataclass
class Order:
    id: int
    user_id: int
    dish: str  # dish name, or a summary for a multi-dish order
    quantity: int
    total: int
    status: str = "placed"  # placed, paid, cooked, delivered, failed or cancelled
    items: list[OrderItem] = field(default_factory=list)
