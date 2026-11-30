"""Tests run on synthetic data only: no test may open a database connection or leave the machine."""

from __future__ import annotations

import socket
import time

import pytest

from app.rv import skills

_LOCAL = ("127.0.0.1", "::1", "localhost")


@pytest.fixture(autouse=True)
def synthetic_data_only(monkeypatch):
    attempts: list[str] = []

    def refuse_database(*args, **kwargs):
        attempts.append("database")
        raise RuntimeError("Tests must not connect to a database")

    real_connect = socket.socket.connect

    def local_only(self, address):
        if isinstance(address, tuple) and address[0] not in _LOCAL:
            attempts.append("network")
            raise OSError("Tests must not open network connections")
        return real_connect(self, address)

    try:
        import pyodbc
    except ImportError:
        pass
    else:
        monkeypatch.setattr(pyodbc, "connect", refuse_database)
    monkeypatch.setattr(socket.socket, "connect", local_only)
    # An empty, already-fresh skills cache, so building an employee page never queries the skills view.
    monkeypatch.setattr(skills, "_state", {"snapshot": skills.SkillsSnapshot(), "checked": time.monotonic()})
    yield
    assert not attempts, f"A test tried to open a real connection: {attempts}"
