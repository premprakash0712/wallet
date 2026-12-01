from django.db import models
from django.db.models import Q


class Account(models.Model):
    """A wallet. The balance is whole paise, never a float."""

    name = models.CharField(max_length=100)
    balance = models.BigIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            # Last line of defence: even if application code is wrong,
            # the database refuses to store a negative balance.
            models.CheckConstraint(
                condition=Q(balance__gte=0), name="balance_never_negative"
            ),
        ]


class LedgerEntry(models.Model):
    """An append-only record of every movement of money.

    A deposit has no source account. A transfer has both.
    """

    DEPOSIT = "deposit"
    TRANSFER = "transfer"
    KINDS = [(DEPOSIT, "Deposit"), (TRANSFER, "Transfer")]

    kind = models.CharField(max_length=10, choices=KINDS)
    from_account = models.ForeignKey(
        Account, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    to_account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="+")
    amount = models.BigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="amount_positive"),
        ]


class IdempotencyRecord(models.Model):
    """The stored outcome of a request sent with an Idempotency-Key header.

    A retry with the same key gets this stored response back instead of
    running the operation a second time.
    """

    key = models.CharField(max_length=255, unique=True)
    request_fingerprint = models.CharField(max_length=64)
    status_code = models.PositiveSmallIntegerField()
    response_body = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)
