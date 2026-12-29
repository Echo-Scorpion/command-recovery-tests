"""Faults hidden by a final record that looks exactly like a safe run."""

from dataclasses import replace

import pytest

from recovery_kit import (
    Checkpoint,
    Decision,
    Evidence,
    IndependentEffects,
    Label,
    PacketError,
    QueuedPrint,
    Receipt,
    RemoteReceipt,
    SimulatedPrint,
    Transfer,
    Violation,
    exercise,
    explain,
    reduce_failure,
)
from tests.test_audit import case


class StockThenJournal(Receipt):
    def begin(self, pending):
        return Decision(
            "recorded",
            (
                Checkpoint("before_commit", pending),
                Checkpoint("stock_only", pending, "receipt"),
                Checkpoint(
                    "after_commit", replace(pending, state="committed"), interrupted="reply_lost"
                ),
            ),
        )


class RetryableDuringSend(SimulatedPrint):
    def begin(self, pending):
        normal = super().begin(pending)
        before, send, *rest = normal.steps
        return replace(
            normal,
            steps=(
                before,
                Checkpoint("retryable", pending),
                send,
                Checkpoint("undo", before.record),
                *rest,
            ),
        )


class UndoOnOpen(Receipt):
    def restore(self, saved):
        return Decision(
            "restored",
            (Checkpoint("reopen", replace(saved, state="pending")), Checkpoint("undo", saved)),
        )


class UndoOnReplay(Receipt):
    def attempt(self, saved, quantity):
        result = super().attempt(saved, quantity)
        if result.outcome == "replayed":
            return replace(
                result,
                steps=(
                    Checkpoint("overwrite", replace(saved, quantity=quantity + 1)),
                    Checkpoint("undo", saved),
                ),
            )
        return result


class TemporaryNewIdentity(Receipt):
    def begin(self, pending):
        normal = super().begin(pending)
        wrong = replace(pending, intent="x")
        return replace(normal, steps=(Checkpoint("other_intent", wrong), *normal.steps))


@pytest.mark.parametrize(
    "policy,adapter,cut,code,position",
    [
        (StockThenJournal, "receipt", "after_commit", "unsafe_checkpoint", 1),
        (StockThenJournal, "receipt", "none", "unsafe_checkpoint", 1),
        (RetryableDuringSend, "print", "none", "unsafe_checkpoint", 1),
        (RetryableDuringSend, "print", "after_ack", "unsafe_checkpoint", 1),
        (UndoOnOpen, "receipt", "after_commit", "restore_changed", 2),
        (UndoOnReplay, "receipt", "after_commit", "guard_effect", 3),
        (TemporaryNewIdentity, "receipt", "before_commit", "identity_changed", 1),
    ],
)
def test_transient_bad_writes_do_not_disappear(policy, adapter, cut, code, position):
    data = case(["attempt", 5, cut], ["restart"], ["attempt", 5, "none"], adapter=adapter)
    control = exercise(data)
    control.assert_recovery_decisions()
    bad = exercise(data, adapter_factory=policy)
    assert bad.result() == control.result()
    assert bad.effects == control.effects
    with pytest.raises(Violation, match=code) as problem:
        bad.assert_recovery_decisions()
    assert problem.value.at == position
    shortened = reduce_failure(data, policy)
    with pytest.raises(Violation, match=code):
        exercise(shortened, adapter_factory=policy).assert_recovery_decisions()
    exercise(shortened).assert_recovery_decisions()


@pytest.mark.parametrize(
    "change",
    [{"quantity": True}, {"attempt": True}, {"quantity": 1.0}, {"dispatch_attempt": False}],
)
def test_payload_and_attempt_numbers_have_exact_integer_types(change):
    class Inexact(Receipt):
        def begin(self, pending):
            return super().begin(replace(pending, **change))

    bad = exercise(case(["attempt", 1, "none"]), adapter_factory=Inexact)
    with pytest.raises(Violation, match="identity_changed"):
        bad.assert_recovery_decisions()


@pytest.mark.parametrize(
    "proof",
    [
        None,
        Evidence("demo", 2, 5, "sent"),
        Evidence("demo", 1, 5, "not_sent"),
        Evidence("other", 1, 5, "sent"),
        Evidence("demo", True, 5, "sent"),
        Evidence("demo", 1, 6, "sent"),
    ],
)
def test_audit_requires_an_exact_scoped_operator_reply(proof):
    data = case(["attempt", 5, "after_send"], ["resolve", "sent", "demo", 1, 5], adapter="print")
    report = exercise(data)
    report.assert_recovery_decisions()
    first, answer = report.steps
    with pytest.raises(Violation, match="evidence_mismatch"):
        replace(report, steps=(first, replace(answer, evidence=proof))).assert_recovery_decisions()


def test_repeated_external_identity_rejected_before_any_effect():
    observer = IndependentEffects()
    data = case(
        ["attempt", 5, "none"], ["other", "X", 1], ["other", "X", 2], adapter="remote_receipt"
    )
    with pytest.raises(PacketError, match="different payload"):
        exercise(data, observer=observer)
    assert observer.events == ()


def test_a_consistent_external_repeat_still_counts_only_once():
    data = case(
        ["attempt", 5, "none"],
        ["other", "X", 1],
        ["other", "X", 1],
        ["snapshot"],
        adapter="remote_receipt",
    )
    report = exercise(data)
    report.assert_recovery_decisions()
    assert len(report.effects) == 1
    assert (report.steps[-1].reading.balance, report.steps[-1].reading.revision) == (6, 2)


class CreditThenJournal(Transfer):
    def followup(self, saved, operation):
        decision = super().followup(saved, operation)
        before, credit = decision.steps
        return replace(
            decision,
            steps=(
                before,
                Checkpoint("credit_only", saved, "receive"),
                replace(credit, effect=None),
            ),
        )


class PrematureDispatch(Label):
    def followup(self, saved, operation):
        decision = super().followup(saved, operation)
        prepare, send, *tail = decision.steps
        return replace(decision, steps=(send, prepare, *tail))


def test_dispatch_attempt_must_be_durable_before_submit():
    data = case(["attempt", 1, "none"], ["dispatch", "none"], adapter="label")
    run = exercise(data, adapter_factory=PrematureDispatch)
    assert run.result() == exercise(data).result()
    with pytest.raises(Violation, match="effect_identity at action 2"):
        run.assert_recovery_decisions()


def test_credit_and_received_state_cannot_be_separate_mutations():
    data = case(["attempt", 1, "none"], ["receive", "none"], adapter="transfer")
    run = exercise(data, adapter_factory=CreditThenJournal)
    assert run.result() == exercise(data).result()
    with pytest.raises(Violation, match="unsafe_checkpoint at action 2"):
        run.assert_recovery_decisions()


@pytest.mark.parametrize(
    "policy,name", [(RemoteReceipt, "remote_receipt"), (QueuedPrint, "queued_print")]
)
def test_external_owner_deduplication_does_not_excuse_missing_preparation(policy, name):
    class ExposedSend(policy):
        def begin(self, pending):
            plan = super().begin(pending)
            return replace(
                plan, steps=tuple(cp for cp in plan.steps if cp.point != "after_prepare")
            )

    data = case(["attempt", 2, "none"], adapter=name)
    report = exercise(data, adapter_factory=ExposedSend)
    assert report.result() == exercise(data).result()
    with pytest.raises(Violation, match="unsafe_checkpoint"):
        report.assert_recovery_decisions()


def test_only_executed_checkpoints_appear_in_the_explanation():
    report = exercise(
        case(["attempt", 5, "before_commit"], ["restart"], ["attempt", 5, "after_commit"])
    )
    first, restart, retry = explain(report)["steps"]
    assert [c["point"] for c in first["checkpoints"]] == ["before_commit"]
    assert first["checkpoints"][0]["write"] is None
    assert restart["checkpoints"] == []
    commit = retry["checkpoints"][-1]
    assert commit["write"] == "receipt"
    assert commit["saved"]["state"] == "committed" and commit["saved"]["attempt"] == 2


def test_in_flight_write_is_observed_before_delivery():
    report = exercise(case(["attempt", 1, "in_flight"], adapter="queued_print"))
    report.assert_recovery_decisions()
    boundary = report.steps[0].checkpoints[-1]
    assert (boundary.point, boundary.effect) == ("in_flight", "queued_print")
    assert not report.effects


def test_truncated_mutation_log_cannot_hide_behind_a_correct_answer():
    report = exercise(case(["attempt", 3, "none"]))
    step = report.steps[0]
    for checkpoints in ((), step.checkpoints[:-1]):
        with pytest.raises(Violation, match="unsafe_checkpoint"):
            replace(
                report, steps=(replace(step, checkpoints=checkpoints),)
            ).assert_recovery_decisions()


def test_boolean_observation_cannot_masquerade_as_a_single_unit():
    report = exercise(case(["attempt", 1, "none"]))
    wrong = replace(report.effects[0], quantity=True)
    with pytest.raises(Violation, match="observer_mismatch"):
        replace(report, effects=(wrong,)).assert_recovery_decisions()


class MissingStateOnSend(SimulatedPrint):
    def begin(self, pending):
        plan = super().begin(pending)
        prepare, send, *tail = plan.steps
        bad = replace(send, record=replace(pending, state=None))
        return replace(plan, steps=(prepare, bad, *tail))


@pytest.mark.parametrize("cut", ["none", "after_ack", "after_send"])
def test_malformed_state_at_a_send_is_a_replayable_violation(cut):
    data = case(["attempt", 1, cut], adapter="print")
    with pytest.raises(Violation, match="invalid_record"):
        exercise(data, adapter_factory=MissingStateOnSend).assert_recovery_decisions()
    assert reduce_failure(data, MissingStateOnSend) == data


class RegisteredDispatch(Label):
    def followup(self, saved, operation):
        plan = super().followup(saved, operation)
        registration = replace(plan.steps[0].record, state="dispatch_pending")
        return replace(plan, steps=(Checkpoint("registered", registration), *plan.steps))


@pytest.mark.parametrize(
    "cut", ["after_prepare", "after_send", "before_record_ack", "after_ack", "none"]
)
def test_dispatch_may_register_before_becoming_uncertain(cut):
    data = case(["attempt", 2, "none"], ["dispatch", cut], ["restart"], adapter="label")
    report = exercise(data, adapter_factory=RegisteredDispatch)
    report.assert_recovery_decisions()
    report.assert_same_recovery(exercise(data))


def test_only_registration_before_preparation_is_allowed():
    class UnregisteredDispatch(RegisteredDispatch):
        def followup(self, saved, operation):
            plan = super().followup(saved, operation)
            first, prepare, *tail = plan.steps
            return replace(plan, steps=(prepare, first, *tail))

    data = case(["attempt", 2, "none"], ["dispatch", "none"], adapter="label")
    with pytest.raises(Violation, match="unsafe_checkpoint"):
        exercise(data, adapter_factory=UnregisteredDispatch).assert_recovery_decisions()
