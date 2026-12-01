"""Stretch: transfers running at the same time never create or destroy money.

These use real threads, each with its own database connection, hitting the
full HTTP stack through Django's test client.
"""
import random
import threading

from django.db import connection
from django.db.models import Sum
import pytest
from django.test import Client

from wallet_api.models import Account, IdempotencyRecord, LedgerEntry


def run_in_threads(jobs, n_threads):
    """Run callables across threads, all released at the same moment."""
    results, errors = [], []
    lock = threading.Lock()
    start = threading.Barrier(n_threads)
    chunks = [jobs[i::n_threads] for i in range(n_threads)]

    def worker(chunk):
        client = Client()
        start.wait()
        try:
            for job in chunk:
                status = job(client)
                with lock:
                    results.append(status)
        except Exception as exc:  # surfaced by the assertion below
            with lock:
                errors.append(exc)
        finally:
            connection.close()

    threads = [threading.Thread(target=worker, args=(c,)) for c in chunks]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return results, errors


def transfer_job(from_id, to_id, amount, key=None):
    def job(client):
        headers = {"Idempotency-Key": key} if key else {}
        res = client.post(
            "/transfers",
            {"from_account": from_id, "to_account": to_id, "amount": amount},
            content_type="application/json",
            headers=headers,
        )
        return res.status_code
    return job


# Real threads need real commits, so these tests use transactional_db.
@pytest.mark.django_db(transaction=True)
def test_random_concurrent_transfers_conserve_money():
    accounts = [Account.objects.create(name=f"acc{i}", balance=10_000) for i in range(5)]
    ids = [a.id for a in accounts]
    total_before = Account.objects.aggregate(t=Sum("balance"))["t"]

    rng = random.Random(42)
    jobs = []
    for _ in range(200):
        a, b = rng.sample(ids, 2)
        jobs.append(transfer_job(a, b, rng.randint(1, 6_000)))

    results, errors = run_in_threads(jobs, n_threads=10)

    assert errors == []
    assert len(results) == 200
    assert set(results) <= {201, 422}, set(results)
    assert 201 in results
    # No money appeared or disappeared, and nobody went negative.
    assert Account.objects.aggregate(t=Sum("balance"))["t"] == total_before
    assert not Account.objects.filter(balance__lt=0).exists()
    # Every successful transfer, and only those, left a ledger entry.
    assert LedgerEntry.objects.count() == results.count(201)


@pytest.mark.django_db(transaction=True)
def test_concurrent_drain_of_one_account_never_overdraws():
    source = Account.objects.create(name="source", balance=1_000)
    sink = Account.objects.create(name="sink", balance=0)

    # 50 attempts to take 100 paise from an account holding 1,000.
    jobs = [transfer_job(source.id, sink.id, 100) for _ in range(50)]
    results, errors = run_in_threads(jobs, n_threads=10)

    assert errors == []
    assert results.count(201) == 10
    assert results.count(422) == 40
    source.refresh_from_db()
    sink.refresh_from_db()
    assert source.balance == 0
    assert sink.balance == 1_000


@pytest.mark.django_db(transaction=True)
def test_same_idempotency_key_sent_concurrently_applies_once():
    source = Account.objects.create(name="source", balance=10_000)
    sink = Account.objects.create(name="sink", balance=0)

    jobs = [transfer_job(source.id, sink.id, 700, key="same-key") for _ in range(20)]
    results, errors = run_in_threads(jobs, n_threads=10)

    assert errors == []
    assert results == [201] * 20
    sink.refresh_from_db()
    assert sink.balance == 700
    assert IdempotencyRecord.objects.count() == 1
