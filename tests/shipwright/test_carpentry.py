"""The carpentry library (shipyard/carpentry): every claim has a source, every joint names real parts, and the audit finds planted faults."""
import json
import os

import pytest

from shipwright import carpentry


@pytest.fixture(scope="module")
def lib():
    return carpentry.Carpentry()


def test_the_library_has_no_faults(lib):
    assert lib.faults() == []


def test_a_bad_entry_is_found(lib):
    broken = carpentry.Carpentry()
    broken.joints.append({"a": "keel", "b": "no-such-part", "kind": "glue", "shape": "", "fastening": "", "sources": []})
    broken.rules.append({"id": "r", "text": "", "scope": "general", "check": None, "sources": ["rumour p1"]})
    text = " ".join(broken.faults())
    assert "no part 'no-such-part'" in text and "kind 'glue'" in text and "no source" in text and "rumour" in text


def test_what_must_the_mast_step_touch(lib):
    assert {o for o, _ in lib.touching("mast-step")} == {"mast-step-buttress", "main-mast", "mast-step-chock"}
    assert lib.parts["mast-step"]["partOf"] == "keelson"


def test_sizes_follow_the_beam(lib):
    s = lib.scaled("red-bay-24m", "sternpost", 15.12)            # twice her beam
    assert s["length"] == pytest.approx(11.3) and s["leanDegrees"] == 69


def test_general_rules_do_not_rest_on_one_wreck_silently(lib):
    """A rule seen at Red Bay only says so in its scope, unless it is stated as general on purpose with its source."""
    assert {r["scope"] for r in lib.rules} == {"general", "period", "red-bay"}


BUILD = {"flatStern": True, "overrides": {"missing: hearth": "not yet"},
         "parts": [["keel", "keel"], ["keelson", "keelson"], ["step", "mast-step"], ["valve", "pump-valve"], ["floor .*", "floor-crotch"], ["floor", "floor-flat"]]}


def test_audit_names_missing_parts_joints_and_halves(lib):
    names = dict.fromkeys(["keel", "keelson", "step", "valve", "floor", "floor port", "floor starboard", "a rope"], "timber")
    joints = [("keelson", "floor", "fay"), ("floor", "keel", "notch"), ("valve", "floor", "fay")]
    rows = carpentry.audit(lib, BUILD, names, joints, carpentry._sided)
    found = {f"{w}: {s}" for w, s, _, _ in rows}
    assert {"missing: foot-wale", "missing: hearth", "separate: mast-step", "not joined: pump-valve + keel",
            "other joint: keelson + floor-flat", "in halves: floor-crotch"} <= found
    assert "not joined: floor-flat + keel" not in found and "missing: keel" not in found
    assert [why for w, s, _, why in rows if f"{w}: {s}" == "missing: hearth"] == ["not yet"]


def test_a_part_cut_from_another_timber_is_there_and_joined_as_that_timber(lib):
    build = {"parts": [["keelson", "keelson"], ["buttress", "mast-step-buttress"], ["mast", "main-mast"]], "within": {"mast-step": "keelson"}}
    found = {f"{w}: {s}" for w, s, _, _ in carpentry.audit(lib, build, dict.fromkeys(["keelson", "buttress", "mast"], "timber"), [("keelson", "buttress", "butt")])}
    assert not {"missing: mast-step", "separate: mast-step", "not joined: mast-step + mast-step-buttress"} & found
    assert "not joined: main-mast + mast-step" in found


def test_a_pattern_may_ask_for_the_kind():
    build = {"parts": [["wale/.*", "wale"], ["plank/.*", "hull-plank"]]}
    assert carpentry.sort_timbers({"strake 1": "plank", "strake 2": "wale"}, build) == {"strake 1": "hull-plank", "strake 2": "wale"}


def test_build_files_name_real_parts_and_ships(lib):
    folder = os.path.join(carpentry.ROOT, "builds")
    for n in os.listdir(folder):
        b = lib.build(n[:-5])
        assert b["follows"] in lib.ships
        assert {p for _, p in b["parts"]} <= set(lib.parts), n
        assert os.path.isdir(os.path.join(os.path.dirname(os.path.dirname(carpentry.ROOT)), *b["ship"].split("/"))), n
        json.dumps(b)
