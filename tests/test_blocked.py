"""tools/blocked.py: the short list of hosts the scout never fetches."""
from tools import blocked


def test_the_short_list_names_every_host_in_the_record(capsys):
    record = {site["host"].lower() for site in blocked.load_yaml(blocked.BLOCKED)["sites"]}
    assert blocked.main([]) == 0
    printed = capsys.readouterr().out
    assert set(printed.split(": ", 1)[1].split()) == record
    assert len(printed) < blocked.BLOCKED.stat().st_size / 4


def test_a_listed_host_covers_its_subdomains_and_nothing_else():
    listed = ["example.com", "jobs.other.com"]
    assert blocked.blocking("https://www.example.com/careers", listed) == "example.com"
    assert blocked.blocking("ir.example.com", listed) == "example.com"
    assert blocked.blocking("https://notexample.com", listed) is None
    assert blocked.blocking("https://other.com", listed) is None
    assert blocked.blocking("HTTPS://JOBS.OTHER.COM:443/a", listed) == "jobs.other.com"


def test_check_exits_1_when_an_address_is_blocked(capsys):
    host = blocked.hosts()[0]
    assert blocked.main(["check", f"https://{host}/x", "https://unlisted.invalid"]) == 1
    out = capsys.readouterr().out
    assert f"BLOCKED by {host}" in out and "ok  https://unlisted.invalid" in out
    assert blocked.main(["check", "https://unlisted.invalid"]) == 0
