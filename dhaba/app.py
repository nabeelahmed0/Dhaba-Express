"""The screen: read a command, run it, show the answer."""
import asyncio
import logging
from getpass import getpass

from dhaba import accounts, config, orders
from dhaba.database import create_tables
from dhaba.decorators import COMMANDS, command
from dhaba.errors import BadOrder, DhabaError, LoginRequired, StaffOnly
from dhaba.kitchen import process_all
from dhaba.logs import setup_logging
from dhaba.models import User
from dhaba.report import build_report, save_report

logger = logging.getLogger(__name__)


class Session:
    """Remembers who is logged in."""

    def __init__(self):
        self.user: User | None = None

    def require_user(self) -> User:
        if self.user is None:
            raise LoginRequired()
        return self.user

    def require_staff(self) -> User:
        user = self.require_user()
        if not user.is_staff:
            raise StaffOnly()
        return user


@command("register")
async def register(session: Session, username: str) -> str:
    password = await asyncio.to_thread(getpass, "Password: ")
    # Hashing is slow on purpose, so run it in a thread
    session.user = await asyncio.to_thread(accounts.register, username, password)
    return f"Welcome, {username}!"


@command("login")
async def login(session: Session, username: str) -> str:
    password = await asyncio.to_thread(getpass, "Password: ")
    session.user = await asyncio.to_thread(accounts.login, username, password)
    return f"Welcome back, {username}!"


@command("register-staff")
async def register_staff(session: Session, username: str, code: str) -> str:
    if not config.STAFF_CODE or code != config.STAFF_CODE:
        raise DhabaError("Invalid staff code")
    password = await asyncio.to_thread(getpass, "Password: ")
    session.user = await asyncio.to_thread(
        accounts.register, username, password, is_staff=True
    )
    return f"Welcome, staff member {username}!"


@command("menu")
async def menu(session: Session) -> str:
    dishes = orders.get_menu().values()
    return "\n".join(f"{d.name:<10} Rs {d.price}" for d in dishes)


def _as_quantity(token: str) -> int | None:
    try:
        return int(token)
    except ValueError:
        return None


@command("order")
async def order(session: Session, *args: str) -> str:
    user = session.require_user()
    if not args:
        raise BadOrder("Say what you want to order, for example: order chai 2")

    wanted: dict[str, int] = {}
    current: str | None = None
    for token in args:
        number = _as_quantity(token)
        if number is not None:
            if current is None:
                raise BadOrder("Put a dish name before the quantity")
            wanted[current] = number
            current = None
        else:
            if token in wanted:
                raise BadOrder(f"{token} is listed twice")
            wanted[token] = 1
            current = token

    new = orders.place_multi_order(user, wanted)
    return f"Order {new.id}: {new.dish}, Rs {new.total}"


def _describe_items(order) -> str:
    if order.items:
        return ", ".join(f"{item.quantity} x {item.dish}" for item in order.items)
    return f"{order.quantity} x {order.dish}"


@command("my-orders")
async def my_orders(session: Session) -> str:
    user = session.require_user()
    mine = orders.orders_of(user)
    if not mine:
        return "You have no orders yet."
    return "\n".join(
        f"Order {o.id}: {_describe_items(o)}, Rs {o.total} - {o.status}"
        for o in mine
    )


@command("cancel")
async def cancel(session: Session, order_id: str) -> str:
    user = session.require_user()
    number = _as_quantity(order_id)
    if number is None:
        raise BadOrder("Order id must be a number")
    order = orders.cancel_order(user, number)
    return f"Order {order.id} cancelled."


@command("cook")
async def cook(session: Session) -> str:
    session.require_staff()
    done, minutes = await process_all()
    if not done:
        return "No orders are waiting to be cooked."
    lines = [
        f"Order {o.id}: {o.dish} - {o.status}"
        for o in done
    ]
    lines.append(f"Delivery in about {minutes} minutes.")
    return "\n".join(lines)


@command("report")
async def report(session: Session) -> str:
    session.require_staff()
    data = build_report(orders.all_orders())
    save_report(data)
    return (
        f"Orders: {data['orders']}\n"
        f"By status: {data['by_status']}\n"
        f"Revenue: Rs {data['revenue']}\n"
        f"Best seller: {data['best_seller'] or 'none'}"
    )


async def handle(session: Session, line: str) -> str:
    """Find the command, run it and turn errors into friendly messages."""
    name, *args = line.split()
    if name not in COMMANDS:
        return "Commands: " + ", ".join(COMMANDS) + ", quit"
    try:
        return await COMMANDS[name](session, *args)
    except DhabaError as error:
        return f"Sorry: {error}"
    except TypeError:
        logger.exception("Bad arguments for %s", name)
        return f"Please check what you typed after {name}"
    except Exception:
        logger.exception("Unexpected error in %s", name)
        return "Something went wrong. The details are in the log file."


async def run() -> None:
    setup_logging()
    create_tables()
    session = Session()
    print("Dhaba Express. Type help to see the commands.")
    while True:
        line = (await asyncio.to_thread(input, "> ")).strip()
        if line == "quit":
            break
        if line:
            print(await handle(session, line))
