"""0600 secrets file (D37)."""

from __future__ import annotations

import json
import os
import stat
import sys
from pathlib import Path

import pytest

from clinic_voice_agent.adapters.persistence.secrets import FileSecretStore


def test_set_get_and_reload(tmp_path: Path) -> None:
    path = tmp_path / "secrets.json"
    store = FileSecretStore(path)
    assert store.get("identity_salt") is None
    assert store.configured("identity_salt") is False

    store.set("identity_salt", "salt-value")
    store.set("ami_secret", "ami-value")
    assert store.get("identity_salt") == "salt-value"
    assert store.configured("ami_secret") is True

    reloaded = FileSecretStore(path)
    assert reloaded.get("identity_salt") == "salt-value"
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw == {"identity_salt": "salt-value", "ami_secret": "ami-value"}


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permissions only")
def test_file_permissions_are_owner_only(tmp_path: Path) -> None:
    path = tmp_path / "secrets.json"
    store = FileSecretStore(path)
    store.set("openai_api_key", "sk-test-value")
    mode = stat.S_IMODE(os.stat(path).st_mode)
    assert mode == 0o600


def test_set_overwrites_and_never_leaks_in_repr(tmp_path: Path) -> None:
    path = tmp_path / "secrets.json"
    store = FileSecretStore(path)
    store.set("openai_api_key", "sk-super-secret")
    store.set("openai_api_key", "sk-new-secret")
    assert store.get("openai_api_key") == "sk-new-secret"
    assert "sk-super-secret" not in repr(store)
    assert "sk-new-secret" not in repr(store)


def test_corrupt_file_is_treated_as_empty(tmp_path: Path) -> None:
    path = tmp_path / "secrets.json"
    path.write_text("not-json", encoding="utf-8")
    store = FileSecretStore(path)
    assert store.get("identity_salt") is None
    store.set("identity_salt", "new")
    assert FileSecretStore(path).get("identity_salt") == "new"


def test_delete(tmp_path: Path) -> None:
    path = tmp_path / "secrets.json"
    store = FileSecretStore(path)
    store.set("ami_secret", "x")
    assert store.delete("ami_secret") is True
    assert store.delete("ami_secret") is False
    assert store.get("ami_secret") is None
