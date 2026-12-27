"""Pay, cook and deliver many orders at the same time."""
import asyncio
import logging

import httpx2

from dhaba import config
from dhaba.decorators import async_timer
from dhaba.errors import PaymentFailed
from dhaba.models import Dish, Order
from dhaba.orders import get_menu, orders_with_status, set_status
from dhaba.services import delivery_minutes, take_payment

logger = logging.getLogger(__name__)


async def process_order(
    order: Order, menu: dict[str, Dish], stoves: asyncio.Semaphore
) -> None:
    """Move one order along from wherever it stopped, up to delivered."""
    if order.status == "placed":
        try:
            await take_payment(order)
        except PaymentFailed as error:
            logger.warning("Payment failed for order %s: %s", order.id, error)
            set_status(order, "failed")
            return
        set_status(order, "paid")

    if order.status == "paid":
        if order.items:
            cook_seconds = sum(menu[item.dish].cook_seconds for item in order.items)
        else:
            cook_seconds = menu[order.dish].cook_seconds
        async with stoves:
            logger.info("Cooking order %s (%s)", order.id, order.dish)
            await asyncio.sleep(cook_seconds)
            set_status(order, "cooked")

    if order.status == "cooked":
        await asyncio.sleep(0.2)
        set_status(order, "delivered")


@async_timer
async def process_all() -> tuple[list[Order], int]:
    """Process every unfinished order. Return the orders and delivery time."""
    # "paid" and "cooked" orders were left behind when the program closed.
    waiting = sorted(
        (
            order
            for status in ("placed", "paid", "cooked")
            for order in orders_with_status(status)
        ),
        key=lambda order: order.id,
    )
    menu = get_menu()
    stoves = asyncio.Semaphore(config.STOVES)

    async with httpx2.AsyncClient(timeout=5) as client:
        async with asyncio.TaskGroup() as tg:
            minutes = tg.create_task(delivery_minutes(client))
            for order in waiting:
                tg.create_task(process_order(order, menu, stoves))

    return waiting, minutes.result()
