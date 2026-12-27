"""Read the menu, place orders and change their status."""
import logging
from collections.abc import Iterator

from dhaba.database import connect
from dhaba.errors import BadOrder
from dhaba.models import Dish, Order, OrderItem, User

logger = logging.getLogger(__name__)


def _items_of(db, order_id: int) -> list[OrderItem]:
    rows = db.execute(
        "SELECT dish, quantity, total FROM order_items"
        " WHERE order_id = ? ORDER BY rowid",
        (order_id,),
    ).fetchall()
    return [
        OrderItem(dish=row["dish"], quantity=row["quantity"], total=row["total"])
        for row in rows
    ]


def _to_order(row, db) -> Order:
    return Order(
        id=row["id"],
        user_id=row["user_id"],
        dish=row["dish"],
        quantity=row["quantity"],
        total=row["total"],
        status=row["status"],
        items=_items_of(db, row["id"]),
    )


def get_menu() -> dict[str, Dish]:
    with connect() as db:
        rows = db.execute("SELECT name, price, cook_seconds FROM menu").fetchall()
    return {
        row["name"]: Dish(
            name=row["name"],
            price=row["price"],
            cook_seconds=row["cook_seconds"],
        )
        for row in rows
    }


def place_order(user: User, dish_name: str, quantity: int = 1) -> Order:
    return place_multi_order(user, {dish_name: quantity})


def place_multi_order(user: User, wanted: dict[str, int]) -> Order:
    """Place one order that can hold several dishes."""
    if not wanted:
        raise BadOrder("An order needs at least one dish")

    menu = get_menu()
    items: list[OrderItem] = []
    for dish_name, quantity in wanted.items():
        if dish_name not in menu:
            raise BadOrder(f"We do not sell {dish_name}")
        if not 1 <= quantity <= 20:
            raise BadOrder("Quantity must be from 1 to 20")
        items.append(
            OrderItem(
                dish=dish_name,
                quantity=quantity,
                total=menu[dish_name].price * quantity,
            )
        )

    total = sum(item.total for item in items)
    summary = ", ".join(item.dish for item in items)
    quantity = sum(item.quantity for item in items)

    with connect() as db:
        cursor = db.execute(
            "INSERT INTO orders (user_id, dish, quantity, total)"
            " VALUES (?, ?, ?, ?)",
            (user.id, summary, quantity, total),
        )
        new_id = cursor.lastrowid
        db.executemany(
            "INSERT INTO order_items (order_id, dish, quantity, total)"
            " VALUES (?, ?, ?, ?)",
            [(new_id, i.dish, i.quantity, i.total) for i in items],
        )

    logger.info(
        "User %s placed order %s: %s (Rs %s)",
        user.username, new_id, summary, total,
    )
    return Order(
        id=new_id,
        user_id=user.id,
        dish=summary,
        quantity=quantity,
        total=total,
        items=items,
    )


def cancel_order(user: User, order_id: int) -> Order:
    """Cancel one of this user's orders, but only before it is paid."""
    with connect() as db:
        row = db.execute(
            "SELECT * FROM orders WHERE id = ?",
            (order_id,),
        ).fetchone()
        if row is None or row["user_id"] != user.id:
            raise BadOrder("Order not found")
        order = _to_order(row, db)

    if order.status != "placed":
        raise BadOrder("Only unpaid orders can be cancelled")

    set_status(order, "cancelled")
    return order


def orders_of(user: User) -> list[Order]:
    """Only this user's orders. Never show someone else's."""
    with connect() as db:
        rows = db.execute(
            "SELECT * FROM orders WHERE user_id = ? ORDER BY id",
            (user.id,),
        ).fetchall()
        return [_to_order(row, db) for row in rows]


def orders_with_status(status: str) -> list[Order]:
    with connect() as db:
        rows = db.execute(
            "SELECT * FROM orders WHERE status = ? ORDER BY id",
            (status,),
        ).fetchall()
        return [_to_order(row, db) for row in rows]


def set_status(order: Order, status: str) -> None:
    with connect() as db:
        db.execute(
            "UPDATE orders SET status = ? WHERE id = ?",
            (status, order.id),
        )
    order.status = status
    logger.info("Order %s is now %s", order.id, status)


def all_orders() -> Iterator[Order]:
    """Give one order at a time, so a big table does not fill the memory."""
    with connect() as db:
        for row in db.execute("SELECT * FROM orders ORDER BY id"):
            yield _to_order(row, db)
