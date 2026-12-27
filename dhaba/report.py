"""Turn all orders into one summary."""
import json
from collections import Counter
from collections.abc import Iterable

from dhaba.models import Order


def build_report(orders: Iterable[Order]) -> dict:
    by_status: Counter[str] = Counter()
    dishes: Counter[str] = Counter()
    revenue = 0
    total_orders = 0

    for order in orders:
        total_orders += 1
        by_status[order.status] += 1
        if order.status == "delivered":
            revenue += order.total
            for item in order.items:
                dishes[item.dish] += item.quantity
            if not order.items:
                # Orders saved before multi-dish orders existed.
                dishes[order.dish] += order.quantity

    best_seller = dishes.most_common(1)[0][0] if dishes else None
    return {
        "orders": total_orders,
        "by_status": dict(by_status),
        "revenue": revenue,
        "best_seller": best_seller,
    }


def save_report(report: dict, path: str = "report.json") -> None:
    with open(path, "w", encoding="utf-8") as file:
        json.dump(report, file, indent=2)
