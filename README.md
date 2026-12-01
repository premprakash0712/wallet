# Wallet service

A small wallet API in Python, Django and Django REST Framework. Accounts hold a
balance in **paise** (whole integers, never floats), and money moves between
them. A transfer can never take a balance below zero.

## Run it

Needs Python 3.10 or newer. One command sets up a virtualenv, installs
dependencies, creates the database and starts the server:

```bash
./run.sh        # or: bash run.sh
```

The API is then on http://127.0.0.1:8000. Data lives in `db.sqlite3`, so it
survives a restart.

Run the tests with pytest and pytest-django (26 tests, about 2 seconds):

```bash
./run.sh test   # or: bash run.sh test
```

Extra arguments go straight to pytest, e.g. `./run.sh test -k concurrency`.
Settings live in `pytest.ini`; shared fixtures are in `wallet_api/tests/conftest.py`.

## API

All bodies are JSON. Amounts are integers in paise (`10000` = ₹100.00).

| Method | Path | Body | Success |
|---|---|---|---|
| `POST` | `/accounts` | `{"name": "Asha"}` | `201` `{"id", "name", "balance": 0}` |
| `GET` | `/accounts/{id}` | | `200` `{"id", "name", "balance"}` |
| `POST` | `/accounts/{id}/deposit` | `{"amount": 10000}` | `200` the account with its new balance |
| `POST` | `/transfers` | `{"from_account": 1, "to_account": 2, "amount": 2500}` | `201` both new balances |

Errors look like `{"error": {"code": "...", "message": "..."}}`:

| Status | Code | When |
|---|---|---|
| `400` | `invalid_request` | amount is not a positive whole number (`10.5`, `"100"`, `0`, `-5` are all refused) |
| `400` | `same_account` | transfer from an account to itself |
| `404` | `account_not_found` | an account id doesn't exist |
| `422` | `insufficient_funds` | the transfer would take the sender below zero; nothing moves |
| `422` | `idempotency_key_reused` | an `Idempotency-Key` is reused with a different request |

Any `POST` can carry an `Idempotency-Key` header. Sending the same request again
with the same key returns the original response (with `Idempotent-Replayed: true`)
and does not move money a second time.

Try it:

```bash
curl -X POST localhost:8000/accounts -H 'Content-Type: application/json' -d '{"name":"Asha"}'
curl -X POST localhost:8000/accounts -H 'Content-Type: application/json' -d '{"name":"Ravi"}'
curl -X POST localhost:8000/accounts/1/deposit -H 'Content-Type: application/json' -d '{"amount":10000}'
curl -X POST localhost:8000/transfers -H 'Content-Type: application/json' \
     -H 'Idempotency-Key: pay-ravi-1' -d '{"from_account":1,"to_account":2,"amount":2500}'
curl localhost:8000/accounts/1
```

## How it works

The code worth reading is three files in `wallet_api/`:

- **`services.py`** holds every rule about money. A transfer debits with one
  conditional statement, `UPDATE ... SET balance = balance - amount WHERE id = ? AND balance >= amount`.
  If that touches zero rows, the transfer is refused. The check and the debit
  can't be pulled apart by another request, because they are the same statement.
  The debit, the credit and the ledger entry happen in one database transaction,
  so a transfer either fully happens or doesn't happen at all.
- **`models.py`** has a database `CHECK (balance >= 0)` constraint as a second
  line of defence, and an append-only `LedgerEntry` table recording every deposit
  and transfer.
- **`idempotency.py`** looks up the key, runs the operation and stores the
  response, all in one transaction. Two copies of the same request arriving at
  once are therefore queued: the second waits, then finds the first's stored
  response. Refusals are stored too, so retrying a refused transfer gives the
  same refusal. A new attempt needs a new key.

SQLite runs with `transaction_mode: IMMEDIATE`, so each transaction takes the
write lock when it starts. Without it, concurrent transfers fail with
"database is locked" (I checked: the concurrency tests fail when it is switched off).

## Tests

`wallet_api/tests/`:

- **`conftest.py`**: an `api` fixture that wraps pytest-django's `client` with
  `create_account`, `deposit`, `transfer` and `balance` helpers.
- **`test_core.py`**: the brief's two tests (`test_transfer_that_works`,
  `test_transfer_refused_when_it_would_go_below_zero`), plus deposits, bad
  amounts, unknown accounts, self-transfers, and the database constraint.
- **`test_idempotency.py`**: a repeated transfer or deposit applies once; a
  reused key with a different body is rejected; a refusal is replayed.
- **`test_concurrency.py`** (marked `django_db(transaction=True)`, so each
  thread's connection sees committed data): 10 threads run 200 random transfers at once
  through the full HTTP stack. Total money is unchanged, no balance is negative,
  and there is exactly one ledger entry per successful transfer. A second test
  fires 50 withdrawals of 100 paise at an account holding 1,000: exactly 10
  succeed. A third sends the same idempotency key 20 times at once: money moves once.
- **`test_persistence.py`**: starts the real server on a temporary database,
  writes, kills the process, starts a new one and reads the balances back.

## One thing I'd change

**Move to PostgreSQL and make the concurrency test meaningful there.** SQLite
locks the whole database for every write, so transfers are effectively run one
at a time. That keeps this version correct, but it also means the concurrency
test can't catch a real race: I swapped in a naive "read balance, check, write"
transfer and the test still passed, because SQLite's lock hid the bug. On
Postgres, transfers between different accounts run in parallel, and the
conditional `UPDATE` (or `SELECT ... FOR UPDATE`, locking both accounts in id
order to avoid deadlocks) is what actually keeps balances correct. I'd run the
same concurrency test against Postgres in CI, so it fails if someone removes that
protection.

Smaller things I'd add with more time: authentication (right now anyone can move
any account's money), expiry for stored idempotency keys, a
`GET /accounts/{id}/transactions` endpoint over the ledger, and a check that the
ledger sums match each account's balance.
