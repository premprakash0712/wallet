"""Shared fixtures: a small API helper on top of pytest-django's `client`."""
import pytest


class WalletAPI:
    def __init__(self, client):
        self.client = client

    def create_account(self, name="Asha", deposit=0):
        res = self.client.post("/accounts", {"name": name}, content_type="application/json")
        assert res.status_code == 201, res.content
        account_id = res.json()["id"]
        if deposit:
            res = self.deposit(account_id, deposit)
            assert res.status_code == 200, res.content
        return account_id

    def deposit(self, account_id, amount, **headers):
        return self.client.post(
            f"/accounts/{account_id}/deposit", {"amount": amount},
            content_type="application/json", headers=headers,
        )

    def balance(self, account_id):
        res = self.client.get(f"/accounts/{account_id}")
        assert res.status_code == 200, res.content
        return res.json()["balance"]

    def transfer(self, from_id, to_id, amount, **headers):
        return self.client.post(
            "/transfers",
            {"from_account": from_id, "to_account": to_id, "amount": amount},
            content_type="application/json",
            headers=headers,
        )


@pytest.fixture
def api(client, db):
    return WalletAPI(client)
