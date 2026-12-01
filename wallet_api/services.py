"""Business rules for moving money. Views call these; nothing else touches balances.

Each function must be called inside transaction.atomic(). Balances are changed
with a single conditional UPDATE ("subtract only if the balance is big enough"),
so the check and the write cannot be split apart by another request.
"""
from django.db import transaction
from django.db.models import F

from .models import Account, LedgerEntry


class WalletError(Exception):
    """A request we understood but refuse, e.g. not enough money."""

    def __init__(self, status_code, code, message):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message

    def as_body(self):
        return {"error": {"code": self.code, "message": self.message}}


def account_body(account):
    return {"id": account.id, "name": account.name, "balance": account.balance}


def get_account(account_id):
    try:
        return Account.objects.get(pk=account_id)
    except Account.DoesNotExist:
        raise WalletError(404, "account_not_found", f"Account {account_id} does not exist.")


def create_account(name):
    account = Account.objects.create(name=name, balance=0)
    return account_body(account)


def deposit(account_id, amount):
    with transaction.atomic():
        updated = Account.objects.filter(pk=account_id).update(balance=F("balance") + amount)
        if not updated:
            raise WalletError(404, "account_not_found", f"Account {account_id} does not exist.")
        LedgerEntry.objects.create(kind=LedgerEntry.DEPOSIT, to_account_id=account_id, amount=amount)
        return account_body(Account.objects.get(pk=account_id))


def transfer(from_id, to_id, amount):
    if from_id == to_id:
        raise WalletError(400, "same_account", "Cannot transfer to the same account.")

    with transaction.atomic():
        found = set(Account.objects.filter(pk__in=[from_id, to_id]).values_list("pk", flat=True))
        for account_id in (from_id, to_id):
            if account_id not in found:
                raise WalletError(404, "account_not_found", f"Account {account_id} does not exist.")

        # The balance check and the debit are one statement. If another
        # transfer drained the account first, this matches zero rows.
        debited = Account.objects.filter(pk=from_id, balance__gte=amount).update(
            balance=F("balance") - amount
        )
        if not debited:
            raise WalletError(
                422,
                "insufficient_funds",
                f"Account {from_id} does not have {amount} paise available.",
            )
        Account.objects.filter(pk=to_id).update(balance=F("balance") + amount)

        entry = LedgerEntry.objects.create(
            kind=LedgerEntry.TRANSFER, from_account_id=from_id, to_account_id=to_id, amount=amount
        )
        balances = dict(Account.objects.filter(pk__in=[from_id, to_id]).values_list("pk", "balance"))
        return {
            "transfer_id": entry.id,
            "from_account": {"id": from_id, "balance": balances[from_id]},
            "to_account": {"id": to_id, "balance": balances[to_id]},
            "amount": amount,
        }
