"""Stretch: data survives a restart.

Starts the real server as a separate process on a temporary database file,
writes to it, kills the process, starts a fresh one, and reads the data back.
No database fixture: this test runs real server processes against its own
temporary SQLite file, not the pytest-django test database.
"""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
import pytest

PROJECT_DIR = Path(__file__).resolve().parents[2]


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def call(port, method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}{path}", data=data, method=method,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=5) as res:
        return json.loads(res.read())


@pytest.fixture
def server_env(tmp_path):
    env = {**os.environ, "WALLET_DB_PATH": str(tmp_path / "wallet.sqlite3")}
    subprocess.run(
        [sys.executable, "manage.py", "migrate", "--noinput", "-v", "0"],
        cwd=PROJECT_DIR, env=env, check=True,
    )
    return env


def start_server(env):
    port = free_port()
    proc = subprocess.Popen(
        [sys.executable, "manage.py", "runserver", f"127.0.0.1:{port}", "--noreload"],
        cwd=PROJECT_DIR, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    deadline = time.time() + 15
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return proc, port
        except OSError:
            time.sleep(0.1)
    proc.kill()
    pytest.fail("server did not start")


def stop_server(proc):
    proc.kill()  # kill -9 style: no graceful shutdown
    proc.wait(timeout=10)


def test_balances_survive_restart(server_env):
    proc, port = start_server(server_env)
    try:
        alice = call(port, "POST", "/accounts", {"name": "Alice"})["id"]
        bob = call(port, "POST", "/accounts", {"name": "Bob"})["id"]
        call(port, "POST", f"/accounts/{alice}/deposit", {"amount": 5_000})
        call(port, "POST", "/transfers", {"from_account": alice, "to_account": bob, "amount": 1_200})
    finally:
        stop_server(proc)

    proc, port = start_server(server_env)
    try:
        assert call(port, "GET", f"/accounts/{alice}")["balance"] == 3_800
        assert call(port, "GET", f"/accounts/{bob}")["balance"] == 1_200
    finally:
        stop_server(proc)
