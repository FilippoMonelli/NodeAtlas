"""Pure inventory rules: which asset a scanned host is, and the status along the hierarchy."""

from types import SimpleNamespace

import pytest

from inventory.hierarchy import combine, effective_states
from inventory.matching import AssetIndex, short_name


def a(pk, ip=None, mac="", hostname="", name=""):
    return SimpleNamespace(pk=pk, ip_addresses=[ip] if ip else [], mac=mac, hostname=hostname, name=name)


# ---- matching ------------------------------------------------------------------------------------

def test_mac_wins_even_when_the_ip_changed():
    index = AssetIndex([a(1, "10.0.0.5", "AA:AA:AA:AA:AA:01"), a(2, "10.0.0.6")])
    found, how = index.match({"ip": "10.0.0.6", "mac": "aa:aa:aa:aa:aa:01"})
    assert (found.pk, how) == (1, "mac")


def test_ip_matches_when_the_macs_do_not_disagree():
    index = AssetIndex([a(1, "10.0.0.5"), a(2, "10.0.0.6", "AA:AA:AA:AA:AA:02")])
    assert index.match({"ip": "10.0.0.5", "mac": "BB:BB:BB:BB:BB:01"})[0].pk == 1  # the asset knows no MAC
    assert index.match({"ip": "10.0.0.6", "mac": ""})[0].pk == 2                  # the scan saw no MAC
    # another device took the address: not the same asset
    assert index.match({"ip": "10.0.0.6", "mac": "CC:CC:CC:CC:CC:03"}) == (None, "")


def test_host_name_matches_only_when_it_is_unambiguous():
    index = AssetIndex([a(1, hostname="srv-db.example.local"), a(2, name="PC-01"), a(3, name="pc-02"), a(4, name="PC-02")])
    assert index.match({"ip": "10.0.0.9", "hostname": "SRV-DB"}) == (index.by_name["srv-db"], "hostname")
    assert index.match({"ip": "10.0.0.9", "hostname": "pc-01.lan"})[0].pk == 2
    assert index.match({"ip": "10.0.0.9", "hostname": "pc-02"}) == (None, "")  # two assets with that name


def test_names_that_are_addresses_are_not_names():
    assert short_name("192.168.1.10") == "" and short_name("Host.Domain.") == "host" and short_name("") == ""


def test_no_match_at_all():
    assert AssetIndex([]).match({"ip": "10.0.0.1", "mac": "", "hostname": ""}) == (None, "")


# ---- hierarchy -----------------------------------------------------------------------------------

def states(**items):
    """srv="up", vm="down:srv" -> {srv: {state: up, parent: None}, vm: {state: down, parent: srv}}"""
    out = {}
    for key, value in items.items():
        state, _, parent = value.partition(":")
        out[key] = {"state": state, "parent": parent or None}
    return effective_states(out)


@pytest.mark.parametrize("group, expected", [
    ([], None), (["unmonitored", "unknown"], None), (["up", "up"], "up"), (["down", "down"], "down"),
    (["up", "down"], "degraded"), (["up", "degraded"], "degraded"), (["up", "unmonitored"], "up"),
])
def test_combine(group, expected):
    assert combine(group) == expected


def test_a_host_that_answers_with_a_problem_inside_is_degraded():
    result = states(srv="up", vm1="up:srv", vm2="down:srv")
    assert result["srv"]["state"] == "degraded" and result["srv"]["reason"] == "children"
    assert result["srv"]["children"] == {"up": 1, "down": 1}
    assert result["vm2"]["state"] == "down" and result["vm1"]["state"] == "up"


def test_problems_climb_more_than_one_level():
    result = states(srv="up", vm="up:srv", web="down:vm")
    assert result["vm"]["state"] == "degraded" and result["srv"]["state"] == "degraded"


def test_a_host_that_is_down_takes_down_what_has_no_check_of_its_own():
    result = states(srv="down", vm="unmonitored:srv", svc="unknown:vm", vm2="up:srv")
    assert result["vm"]["state"] == "down" and result["vm"]["reason"] == "parent"
    assert result["svc"]["state"] == "down" and result["svc"]["reason"] == "parent"
    assert result["vm2"]["state"] == "up"  # its own check still answers: trusted


def test_an_unmonitored_host_takes_the_colour_of_what_it_hosts():
    assert states(srv="unmonitored", a="up:srv", b="up:srv")["srv"]["state"] == "up"
    assert states(srv="unmonitored", a="down:srv", b="down:srv")["srv"]["state"] == "down"
    assert states(srv="unmonitored", a="up:srv", b="down:srv")["srv"]["state"] == "degraded"
    assert states(srv="unmonitored", a="unmonitored:srv")["srv"]["state"] == "unmonitored"  # grey stays grey


def test_own_states_are_kept_when_there_is_no_hierarchy():
    result = states(a="up", b="degraded", c="down", d="unknown", e="unmonitored")
    assert {k: v["state"] for k, v in result.items()} == {"a": "up", "b": "degraded", "c": "down", "d": "unknown", "e": "unmonitored"}
    assert all(v["reason"] == "" for v in result.values())


def test_loops_and_missing_parents_do_not_break_anything():
    result = states(a="up:b", b="down:a", c="up:ghost")
    assert set(result) == {"a", "b", "c"} and result["c"]["state"] == "up"
