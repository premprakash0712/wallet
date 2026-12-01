"""The core brief: create, deposit, transfer, balance, and no negative balances."""
import pytest
from django.db import IntegrityError, transaction

from wallet_api.models import Account


# --- accounts and deposits ---------------------------------------------------

def test_new_account_starts_at_zero(api):
    account_id = api.create_account()
    assert api.balance(account_id) == 0


def test_deposit_adds_to_balance(api):
    account_id = api.create_account(deposit=10_000)
    res = api.deposit(account_id, 550)
    assert res.json()["balance"] == 10_550
    assert api.balance(account_id) == 10_550


def test_unknown_account_is_404(api, client):
    assert client.get("/accounts/999").status_code == 404
    assert api.deposit(999, 1).status_code == 404


@pytest.mark.parametrize("bad", [0, -5, 10.5, "100", True, None, 10**16])
def test_amount_must_be_positive_whole_paise(api, bad):
    account_id = api.create_account()
    res = api.deposit(account_id, bad)
    assert res.status_code == 400, f"amount={bad!r} should be rejected"
    assert api.balance(account_id) == 0


def test_malformed_json_gets_the_standard_error_shape(api, client):
    res = client.post("/transfers", "{not json", content_type="application/json")
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "parse_error"


# --- transfers ---------------------------------------------------------------

def test_transfer_that_works(api):
    alice = api.create_account("Alice", deposit=10_000)  # Rs 100.00
    bob = api.create_account("Bob")

    res = api.transfer(alice, bob, 2_500)

    assert res.status_code == 201, res.content
    assert res.json()["from_account"]["balance"] == 7_500
    assert res.json()["to_account"]["balance"] == 2_500
    assert api.balance(alice) == 7_500
    assert api.balance(bob) == 2_500


def test_transfer_refused_when_it_would_go_below_zero(api):
    alice = api.create_account("Alice", deposit=1_000)
    bob = api.create_account("Bob", deposit=300)

    res = api.transfer(alice, bob, 1_001)

    assert res.status_code == 422, res.content
    assert res.json()["error"]["code"] == "insufficient_funds"
    # Nothing moved.
    assert api.balance(alice) == 1_000
    assert api.balance(bob) == 300


def test_transfer_of_entire_balance_is_allowed(api):
    alice = api.create_account("Alice", deposit=1_000)
    bob = api.create_account("Bob")
    assert api.transfer(alice, bob, 1_000).status_code == 201
    assert api.balance(alice) == 0


def test_transfer_to_same_account_is_refused(api):
    alice = api.create_account("Alice", deposit=1_000)
    assert api.transfer(alice, alice, 10).status_code == 400
    assert api.balance(alice) == 1_000


def test_transfer_with_missing_account_is_404_and_moves_nothing(api):
    alice = api.create_account("Alice", deposit=1_000)
    assert api.transfer(alice, 999, 10).status_code == 404
    assert api.transfer(999, alice, 10).status_code == 404
    assert api.balance(alice) == 1_000


@pytest.mark.django_db
def test_database_refuses_negative_balance_even_if_code_is_bypassed():
    account = Account.objects.create(name="Direct", balance=0)
    with pytest.raises(IntegrityError), transaction.atomic():
        Account.objects.filter(pk=account.pk).update(balance=-1)
