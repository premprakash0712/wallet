"""Stretch: a request sent twice with the same Idempotency-Key has the effect of one."""


def key(k):
    return {"Idempotency-Key": k}


def test_repeated_transfer_moves_money_once(api):
    alice = api.create_account("Alice", deposit=10_000)
    bob = api.create_account("Bob")

    first = api.transfer(alice, bob, 1_000, **key("t-1"))
    second = api.transfer(alice, bob, 1_000, **key("t-1"))

    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json() == second.json()
    assert second.headers.get("Idempotent-Replayed") == "true"
    assert api.balance(alice) == 9_000
    assert api.balance(bob) == 1_000


def test_repeated_deposit_adds_once(api):
    account_id = api.create_account()
    for _ in range(3):
        assert api.deposit(account_id, 500, **key("d-1")).status_code == 200
    assert api.balance(account_id) == 500


def test_different_keys_are_different_requests(api):
    alice = api.create_account("Alice", deposit=10_000)
    bob = api.create_account("Bob")
    api.transfer(alice, bob, 1_000, **key("a"))
    api.transfer(alice, bob, 1_000, **key("b"))
    assert api.balance(bob) == 2_000


def test_reusing_a_key_for_a_different_request_is_rejected(api):
    alice = api.create_account("Alice", deposit=10_000)
    bob = api.create_account("Bob")
    api.transfer(alice, bob, 1_000, **key("k"))

    res = api.transfer(alice, bob, 2_000, **key("k"))

    assert res.status_code == 422
    assert res.json()["error"]["code"] == "idempotency_key_reused"
    assert api.balance(bob) == 1_000


def test_a_refusal_is_replayed_too(api):
    """Retrying a refused transfer gives the same refusal, even after the
    account is topped up. A new attempt needs a new key."""
    alice = api.create_account("Alice", deposit=100)
    bob = api.create_account("Bob")

    assert api.transfer(alice, bob, 500, **key("r")).status_code == 422
    api.deposit(alice, 1_000)
    assert api.transfer(alice, bob, 500, **key("r")).status_code == 422
    assert api.balance(bob) == 0
    assert api.transfer(alice, bob, 500, **key("r2")).status_code == 201
