"""Idempotency keys: a request sent twice with the same key has the effect of one.

The lookup, the operation and the saving of its result all happen in one
database transaction. Two copies of the same request racing each other are
therefore serialised: the second one waits, then finds the first one's record.
"""
import hashlib
import json

from django.db import transaction
from rest_framework.response import Response

from .models import IdempotencyRecord
from .services import WalletError

HEADER = "Idempotency-Key"
MAX_KEY_LENGTH = 255


def _fingerprint(request, payload):
    raw = json.dumps(
        {"method": request.method, "path": request.path, "body": payload},
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(raw.encode()).hexdigest()


def _run(operation, success_status):
    """Run the operation in a savepoint. Turn refusals into a response,
    rolling back anything the refused operation had started."""
    try:
        with transaction.atomic():
            return success_status, operation()
    except WalletError as err:
        return err.status_code, err.as_body()


def respond(request, payload, operation, success_status=200):
    """Run `operation` (which returns a response body or raises WalletError),
    honouring the Idempotency-Key header if one was sent.

    `payload` is the validated request body; it is what identifies "the same
    request" when a key is reused.
    """
    key = request.headers.get(HEADER)

    if key is None:
        status, body = _run(operation, success_status)
        return Response(body, status=status)

    if not key or len(key) > MAX_KEY_LENGTH:
        return Response(
            {"error": {"code": "invalid_idempotency_key",
                       "message": f"{HEADER} must be 1 to {MAX_KEY_LENGTH} characters."}},
            status=400,
        )

    fingerprint = _fingerprint(request, payload)
    with transaction.atomic():
        record = IdempotencyRecord.objects.filter(key=key).first()
        if record is not None:
            if record.request_fingerprint != fingerprint:
                return Response(
                    {"error": {"code": "idempotency_key_reused",
                               "message": "This Idempotency-Key was already used for a different request."}},
                    status=422,
                )
            return Response(
                record.response_body,
                status=record.status_code,
                headers={"Idempotent-Replayed": "true"},
            )

        # Refusals (e.g. insufficient funds) are stored too: a retry of a
        # refused transfer gets the same refusal, even if money arrived since.
        status, body = _run(operation, success_status)
        IdempotencyRecord.objects.create(
            key=key, request_fingerprint=fingerprint, status_code=status, response_body=body
        )
    return Response(body, status=status)
