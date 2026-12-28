"""The daily refresh: steps in order, a stop at the first failure, and the lock."""
from __future__ import annotations

import io
import json
import os
import subprocess
from types import SimpleNamespace

from tools import added, refresh


def test_steps_run_in_order_and_stop_at_the_first_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(refresh, "ROOT", tmp_path)
    calls = []

    def runner(args, cwd, stdout, stderr):
        calls.append(args[3] if args[2] == "-m" else args)   # the module name
        assert args[1] == "-u" and stderr is subprocess.STDOUT
        return SimpleNamespace(returncode=1 if args[3] == "pipeline.tag" else 0)

    result = refresh.run(refresh.STEPS, tmp_path / "logs" / "r.log", runner=runner)
    assert calls == ["pipeline.collect", "pipeline.tag"]
    assert result["status"] == "failed at tag" and [s["exit"] for s in result["steps"]] == [0, 1]
    assert "===== collect" in (tmp_path / "logs" / "r.log").read_text(encoding="utf-8")


def test_all_steps_pass(tmp_path, monkeypatch):
    monkeypatch.setattr(refresh, "ROOT", tmp_path)
    result = refresh.run(refresh.STEPS, tmp_path / "r.log", runner=lambda *a, **k: SimpleNamespace(returncode=0))
    assert result["status"] == "ok" and [s["step"] for s in result["steps"]] == ["collect", "tag", "validate", "publish", "shared"]
    # The shared build carries pay grades (decision 27) and writes outside site/, which the local board serves.
    shared = dict(refresh.STEPS)["shared"]
    assert "--no-grades" not in shared and str(refresh.SHARED / "board.json") in shared


def test_the_lock_keeps_a_second_refresh_out_until_it_goes_stale(tmp_path):
    lock = tmp_path / "state" / "refresh.lock"
    assert refresh.take_lock(lock) is True
    assert refresh.take_lock(lock) is False
    old = lock.stat().st_mtime - (refresh.LOCK_STALE_HOURS * 3600 + 60)
    os.utime(lock, (old, old))
    assert refresh.take_lock(lock) is True       # left over from a run that died


def test_a_run_whose_lock_was_taken_over_leaves_the_new_one(tmp_path):
    lock = tmp_path / "refresh.lock"
    lock.write_text("2026-12-01T20:11:21+00:00", encoding="utf-8")       # the old run's
    lock.write_text("2026-12-02T09:42:23+00:00", encoding="utf-8")       # taken over when stale
    refresh.release_lock("2026-12-01T20:11:21+00:00", lock)
    assert lock.read_text(encoding="utf-8") == "2026-12-02T09:42:23+00:00"
    refresh.release_lock("2026-12-02T09:42:23+00:00", lock)
    assert not lock.exists()
    refresh.release_lock("2026-12-02T09:42:23+00:00", lock)                # already gone: no error


def test_everything_it_writes_is_ignored_by_git():
    # data/state/ is git-ignored: the log, the lock, the status and the shared build never get committed.
    for path in (refresh.LOGS, refresh.LOCK, refresh.STATUS, refresh.SHARED):
        assert path.is_relative_to(refresh.STATE)
    assert "data/state/" in (refresh.ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()


def _snap(roles, companies):
    return {"generated_at": "2026-12-27T10:00:00Z",
            "roles": {key: {"company": co, "title": title, "places": places} for key, co, title, places in roles},
            "companies": {cid: {"name": name, "categories": [cat], "default": cat == "Clean tech"} for cid, name, cat in companies}}


BEFORE = _snap([("r1", "acme", "Welder", ["Reno, NV"])], [("acme", "Acme", "Clean tech"), ("bolt", "Bolt", "Defense")])
AFTER = _snap([("r1", "acme", "Welder", ["Reno, NV"]), ("r2", "acme", "Test Engineer", []),
               ("r3", "bolt", "Ingénieur ≥2 ans", ["A", "B", "C", "D"])],
              [("acme", "Acme", "Clean tech"), ("bolt", "Bolt", "Defense"), ("cell", "Cell", "Clean tech")])


def test_added_lists_new_roles_new_companies_and_companies_newly_hiring():
    found = added.added(BEFORE, AFTER)
    assert set(found["roles"]) == {"r2", "r3"} and found["hiring"] == ["bolt"] and found["listed"] == ["cell"]
    text = added.report(found)
    assert "2 roles at 2 companies" in text and "Cell [Clean tech]: no roles read" in text and "Bolt [Defense]: 1 role\n" in text
    assert "    - Ingénieur ≥2 ans (A; B; C; +1 more)" in text and "Welder" not in text
    assert text.index("- Test Engineer") < text.index("- Ingénieur")          # clean tech first
    nothing = added.report(added.added(AFTER, AFTER))
    assert "0 roles at 0 companies" in nothing and "    - " not in nothing


def test_the_additions_are_printed_logged_and_counted(tmp_path, monkeypatch):
    screen = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")               # a redirected Windows console
    monkeypatch.setattr("sys.stdout", screen)
    result, log = {}, tmp_path / "r.log"
    refresh.show_added(BEFORE, AFTER, result, log)
    screen.flush()
    assert "Ingénieur ?2 ans" in screen.buffer.getvalue().decode("cp1252")
    assert "===== added" in log.read_text(encoding="utf-8") and "≥2 ans" in log.read_text(encoding="utf-8")
    assert result["added"] == {"since": BEFORE["generated_at"], "roles": 2, "companies_new": 1, "companies_newly_hiring": 1}


def test_a_first_refresh_or_a_broken_build_says_the_additions_are_not_known(tmp_path):
    assert added.snapshot(tmp_path) is None
    (tmp_path / "board.json").write_text("{", encoding="utf-8")
    assert added.snapshot(tmp_path) is None
    result = {}
    refresh.show_added(None, AFTER, result, tmp_path / "r.log")
    assert "added" not in result and "not known" in (tmp_path / "r.log").read_text(encoding="utf-8")


def test_a_finished_refresh_reports_and_a_failed_one_does_not(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(refresh, "ROOT", tmp_path)
    for name in ("LOGS", "LOCK", "STATUS", "SHARED"):
        monkeypatch.setattr(refresh, name, tmp_path / name.lower())
    take, release = refresh.take_lock, refresh.release_lock                  # their default is the real lock file
    monkeypatch.setattr(refresh, "take_lock", lambda: take(refresh.LOCK))
    monkeypatch.setattr(refresh, "release_lock", lambda mine: release(mine, refresh.LOCK))
    snaps = iter([BEFORE, AFTER, BEFORE])
    monkeypatch.setattr(refresh.added, "snapshot", lambda folder: next(snaps))
    monkeypatch.setattr(refresh, "run", lambda steps, log: {"status": "ok"})
    assert refresh.main([]) == 0
    assert "Roles added: 2" in capsys.readouterr().out and json.loads((tmp_path / "status").read_text())["added"]["roles"] == 2
    monkeypatch.setattr(refresh, "run", lambda steps, log: {"status": "failed at tag"})
    assert refresh.main([]) == 1 and "Roles added" not in capsys.readouterr().out
