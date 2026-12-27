import asyncio
import json

import pytest

from dhaba import accounts, app, config, kitchen, orders, services
from dhaba.errors import BadOrder, LoginFailed
from dhaba.report import build_report


@pytest.fixture
def sara():
    return accounts.register("sara", "chai-lover-99")


@pytest.fixture
def staff():
    return accounts.register("boss", "manager-pass-1", is_staff=True)


@pytest.fixture(autouse=True)
def no_internet(monkeypatch):
    async def always_30(client):
        return 30

    async def good_payment(order):
        await asyncio.sleep(0)

    monkeypatch.setattr(kitchen, "delivery_minutes", always_30)
    monkeypatch.setattr(services, "call_payment_company", good_payment)


def send(session, line):
    return asyncio.run(app.handle(session, line))


def test_cancel_only_before_payment(sara):
    order = orders.place_order(sara, "chai")
    assert orders.cancel_order(sara, order.id).status == "cancelled"
    assert orders.orders_of(sara)[0].status == "cancelled"

    paid = orders.place_order(sara, "chai")
    orders.set_status(paid, "paid")
    with pytest.raises(BadOrder):
        orders.cancel_order(sara, paid.id)


def test_cannot_cancel_someone_elses_order(sara):
    ali = accounts.register("ali", "naan-lover-99")
    order = orders.place_order(sara, "chai")
    with pytest.raises(BadOrder):
        orders.cancel_order(ali, order.id)


def test_cancel_command_needs_login(sara):
    order = orders.place_order(sara, "chai")
    assert "log in" in send(app.Session(), f"cancel {order.id}")
    session = app.Session()
    session.user = sara
    assert "cancelled" in send(session, f"cancel {order.id}")
    assert "cancelled" not in send(session, "cancel banana")


def test_staff_only_for_cook_and_report(sara, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    session = app.Session()
    session.user = sara
    assert "staff" in send(session, "cook")
    assert "staff" in send(session, "report")
    assert "log in" in send(app.Session(), "cook")


def test_staff_can_cook_and_report(staff, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    orders.place_order(staff, "chai", 2)
    session = app.Session()
    session.user = staff
    assert "delivered" in send(session, "cook")
    result = send(session, "report")
    assert "Rs 160" in result
    saved = json.loads((tmp_path / "report.json").read_text())
    assert saved["revenue"] == 160


def test_register_staff_needs_the_code(monkeypatch):
    monkeypatch.setattr(config, "STAFF_CODE", "secret")
    session = app.Session()
    assert "Invalid staff code" in send(session, "register-staff boss wrong")


def test_account_locks_after_five_wrong_passwords(monkeypatch, sara):
    now = [1000.0]
    monkeypatch.setattr(accounts, "_now", lambda: now[0])

    for _ in range(4):
        with pytest.raises(LoginFailed):
            accounts.login("sara", "wrong-guess")
    assert accounts.login("sara", "chai-lover-99") == sara

    for _ in range(5):
        with pytest.raises(LoginFailed):
            accounts.login("sara", "wrong-guess")
    # Even the right password is refused while the account is locked.
    with pytest.raises(LoginFailed):
        accounts.login("sara", "chai-lover-99")

    now[0] += 61
    assert accounts.login("sara", "chai-lover-99") == sara


def test_multi_dish_order_from_the_screen(sara):
    session = app.Session()
    session.user = sara
    reply = send(session, "order chai 2 naan 1")
    assert "Rs 200" in reply
    mine = send(session, "my-orders")
    assert "2 x chai" in mine and "1 x naan" in mine
    for bad in ["order", "order chai 2 3", "order chai chai"]:
        assert "Sorry" in send(session, bad)


def test_multi_dish_order_is_cooked_and_reported(sara):
    order = orders.place_multi_order(sara, {"chai": 2, "naan": 1})
    assert order.total == 200
    assert [i.dish for i in order.items] == ["chai", "naan"]
    done, _ = asyncio.run(kitchen.process_all())
    assert [o.status for o in done] == ["delivered"]
    report = build_report(orders.all_orders())
    assert report["revenue"] == 200
    assert report["best_seller"] == "chai"


def test_interrupted_orders_are_resumed(sara):
    paid = orders.place_order(sara, "chai")
    orders.set_status(paid, "paid")
    cooked = orders.place_order(sara, "naan")
    orders.set_status(cooked, "cooked")
    done, _ = asyncio.run(kitchen.process_all())
    assert [o.id for o in done] == [paid.id, cooked.id]
    assert [o.status for o in orders.orders_of(sara)] == ["delivered", "delivered"]
