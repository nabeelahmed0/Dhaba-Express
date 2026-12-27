# Dhaba Express

An order system for a small restaurant: accounts, menu, orders, payments, a
kitchen with a limited number of stoves, delivery time from live weather, and
a sales report.

## Run it

```
uv sync
```

Mac/Linux:
```
cp .env.example .env
```

Windows:
```
copy .env.example .env
```

```
uv run main.py
```

## What it does

- `register <name>` — create an account.
- `order <dish> [qty]` — place an order.
- `my-orders` — list your own orders.
- `cook` — pay for, cook and deliver waiting orders.
- `report` — build and save the sales report.
- `help` — show the available commands.

## Project layout

- `database.py` — opens the database and creates the tables.
- `accounts.py` — registers and logs in users.
- `orders.py` — reads the menu, places orders and changes their status.
- `services.py` — talks to the payment company and the weather API.
- `kitchen.py` — pays, cooks and delivers orders with limited stoves.
- `report.py` — turns all orders into one summary.
- `app.py` — reads commands and shows the answers.

## Security

Passwords are hashed with Argon2. SQL queries use `?` placeholders. Secrets are
kept in `.env`, which is not uploaded.

## Logs

Activity and errors are written to `app.log`.

## Test it

```
uv run pytest                              # everything
uv run pytest tests/test_1_database.py     # one milestone
```

Needs Python 3.11 or newer. Weather data: Open-Meteo.com (CC BY 4.0), free for
non-commercial use. The payment company is pretend: no real money moves.
