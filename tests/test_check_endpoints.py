"""Tests for the endpoint re-check (scripts/13_check_endpoints.py)."""

import importlib.util
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "check_endpoints",
    Path(__file__).resolve().parent.parent / "scripts" / "13_check_endpoints.py")
ce = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ce)


def test_endpoint_is_valid_only_if_every_check_agrees():
    assert ce.classify([True, True, True]) is None
    assert ce.classify([False, False, False]) == "collision"
    assert ce.classify([True, False, True]) == "flicker"


SPEC14 = importlib.util.spec_from_file_location(
    "integrity", Path(__file__).resolve().parent.parent / "scripts" / "14_integrity_check.py")
ic = importlib.util.module_from_spec(SPEC14)
SPEC14.loader.exec_module(ic)


def test_integrity_classification():
    s, u = True, False
    assert ic.classify({"solved": s, "checks": 10}, {"solved": s, "checks": 10}) == "identical"
    assert ic.classify({"solved": u, "checks": 90}, {"solved": u, "checks": 70}) == "time_only"
    assert ic.classify({"solved": s, "checks": 90}, {"solved": u, "checks": 70}) == "budget_flip"
    assert ic.classify({"solved": s, "checks": 50}, {"solved": u, "checks": 70}) == "inconsistent"
    assert ic.classify({"solved": s, "checks": 50}, {"solved": s, "checks": 51}) == "inconsistent"
