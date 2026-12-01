"""Keep-awake: the request is taken for the block and released after it, even on an error."""
from __future__ import annotations

import pytest

from tools import keep_awake


def test_the_request_is_held_inside_the_block_and_released_after():
    calls = []

    def set_state(flags):
        calls.append(flags)
        return True

    with keep_awake.awake(set_state) as held:
        assert held is True
        assert calls == [keep_awake.ES_CONTINUOUS | keep_awake.ES_SYSTEM_REQUIRED]
    assert calls[-1] == keep_awake.ES_CONTINUOUS          # back to normal: the PC may sleep again


def test_it_is_released_when_the_block_fails():
    calls = []
    with pytest.raises(RuntimeError):
        with keep_awake.awake(lambda flags: calls.append(flags) or True):
            raise RuntimeError("a step crashed")
    assert calls[-1] == keep_awake.ES_CONTINUOUS


def test_nothing_to_release_where_the_request_is_not_available():
    calls = []
    with keep_awake.awake(lambda flags: calls.append(flags) or False) as held:
        assert held is False
    assert len(calls) == 1


def test_the_command_waits_for_the_file_to_go(tmp_path, monkeypatch):
    lock = tmp_path / "refresh.lock"
    lock.write_text("x", encoding="utf-8")
    monkeypatch.setattr(keep_awake, "_set_state", lambda flags: False)
    monkeypatch.setattr(keep_awake.time, "sleep", lambda s: lock.unlink())
    assert keep_awake.main(["--while-exists", str(lock), "--every", "0"]) == 0
    assert not lock.exists()
