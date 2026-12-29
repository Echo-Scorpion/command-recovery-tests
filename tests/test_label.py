import pytest

from recovery_kit import PacketError, exercise
from tests.pilot import (
    acceptance,
    domain,
    helper_start,
    kit,
    maintained_control,
    maintained_helper,
    maintenance,
    timings,
)
from tests.test_recovery import packet


def audited_trial(data):
    report = exercise(data)
    report.assert_recovery_decisions()
    return report.result()


@pytest.mark.parametrize("run", [domain.run, kit.run, helper_start.run, audited_trial])
def test_pilot_arms_and_the_integrated_kit_share_the_same_contract(run):
    acceptance.test(run, extended=True)


MAINTAINED = [maintained_control.run, maintained_helper.run, audited_trial]


@pytest.mark.parametrize("run", MAINTAINED)
def test_both_maintenance_tasks_match_the_integrated_kit(run):
    acceptance.test(run, extended=True)
    maintenance.check(run, 2)


def test_reported_first_trial_changes_follow_the_elapsed_times():
    first = timings.first_trial()
    assert round(timings.compare(*first["initial adapter"]), 1) == 24.7
    assert round(timings.compare(*first["additional interruption"]), 1) == -67.0


def test_setup_payback_requires_a_positive_saving_and_rounds_up():
    assert timings.payback((1, 9), (10, 11)) is None
    assert timings.payback((1, 9), (10, 10)) is None
    assert timings.payback((1, 9), (10, 7)) == 3


def test_untimed_contradictory_refusal_exposes_a_limit_of_the_control():
    # Outside the measured workload, reusing the identity after an impossible
    # negative proof buys twice in the retained standalone implementation.
    data = {
        "adapter": "label",
        "intent": "BOX-07",
        "actions": [
            ["attempt", 3, "after_buy"],
            ["resolve", "not_bought", "BOX-07", 1, 3],
            ["attempt", 3, "none"],
        ],
    }
    control = maintained_control.run(data)
    assert (control["effects"], control["units"]) == (2, 6)
    for run in (maintained_helper.run, audited_trial):
        with pytest.raises(PacketError, match="inconsistent"):
            run(data)


def test_reported_followup_preserves_both_changes_and_excludes_setup():
    second = timings.followup_trial()
    assert second["setup"] == pytest.approx((0.2402687, 10.1687573))
    assert second["both changes"] == pytest.approx((38.745393, 55.5946406))
    assert [
        round(timings.compare(*second[k]), 1) for k in ("unknown", "scoped", "both changes")
    ] == [
        -110.7,
        -6.0,
        -43.5,
    ]
    assert timings.payback(second["setup"], second["both changes"]) is None


@pytest.mark.parametrize("error", ["unknown_means_clear", "drop_scope"])
@pytest.mark.parametrize("run", MAINTAINED)
def test_maintenance_suite_rejects_unsafe_proof_interpretations(error, run):
    def misread(data):
        def change(action):
            if action[0] == "resolve":
                if error == "unknown_means_clear" and action[1] == "unknown":
                    return ["resolve", "not_bought"]
                if error == "drop_scope":
                    return action[:2]
            return action

        return run({**data, "actions": [change(a) for a in data["actions"]]})

    with pytest.raises(AssertionError):
        maintenance.check(misread, 2)


@pytest.mark.parametrize("run", [domain.run, kit.run, audited_trial])
@pytest.mark.parametrize("error", ["duplicate", "retry", "volatile"])
def test_same_pilot_workload_detects_each_bad_answer(run, error):
    def corrupted(data):
        result = run(data)
        if error == "duplicate" and "replayed" in result["outcomes"]:
            result["effects"] += 1
            result["units"] += data["actions"][0][1]
        if error == "retry" and result["state"] == "uncertain":
            result["next_action"] = "retry_same"
        if error == "volatile" and data["actions"][0][2] == "before_record_ack":
            result["state"] = "confirmed"
        return result

    with pytest.raises(AssertionError):
        acceptance.test(corrupted, extended=True)


def test_purchase_proof_does_not_prove_dispatch():
    before = exercise(packet("27-label-unknown"))
    after = exercise(packet("28-label-purchased"))
    assert [s.record for s in before.steps] == [s.record for s in after.steps]
    assert [len(r.effects) for r in (before, after)] == [0, 1]
    trace = exercise(packet("29-label-dispatch"))
    assert trace.steps[2].record.state == "confirmed"
    assert trace.steps[5].next_action == "reconcile"
    assert [e.kind for e in trace.effects] == ["label", "dispatch"]
    assert trace.steps[7].next_action == "reconcile"
    assert trace.steps[-1].next_action == "done"


def test_dispatch_and_purchase_have_separate_attempts():
    report = exercise(packet("30-label-clearance"))
    assert report.steps[5].record.attempt == 2
    assert report.steps[5].record.dispatch_attempt == 1
    assert report.steps[7].next_action == "retry_dispatch"
    assert [e.attempt for e in report.effects] == [2, 2]
    report = exercise(packet("32-stale-dispatch-proof"))
    assert report.steps[4].next_action == "reconcile"
    assert [e.attempt for e in report.effects] == [1, 2]


@pytest.mark.parametrize(
    "adapter,point,proof",
    [
        ("print", "after_send", "not_sent"),
        ("print", "after_prepare", "sent"),
        ("label", "after_buy", "not_bought"),
        ("label", "before_buy", "bought"),
    ],
)
def test_impossible_operator_evidence_is_outside_the_fixture_model(adapter, point, proof):
    data = {
        "adapter": adapter,
        "intent": "X",
        "actions": [["attempt", 2, point], ["resolve", proof]],
    }
    with pytest.raises(PacketError, match="inconsistent"):
        exercise(data)
