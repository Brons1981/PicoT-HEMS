"""Candidate-owned supplemental goals; no ranking, persistence or execution."""

from dataclasses import replace
from hashlib import sha256

from picot.domain.daily_reference_charge_window import DailyMainChargeWindow
from picot.domain.daily_reference_intent import DailyStorageIntent
from picot.domain.execution_primitive import ExecutionPrimitive
from picot.domain.supplemental_charge import SupplementalChargeAssignment
from picot.v2.contracts import PlanningInputSnapshot
from picot.v2.daily_bridge import DailyBridgeTrigger


def attach_supplemental_goals(
    window: DailyMainChargeWindow,
    snapshot: PlanningInputSnapshot,
    trigger: DailyBridgeTrigger | None = None,
) -> DailyMainChargeWindow | None:
    """Admit only routes that preserve every still-open supplemental target."""
    context = snapshot.daily_charge_context
    if context is None:
        if trigger is not None:
            raise ValueError("supplemental discovery requires restored ownership")
        return window
    if not context.supplemental_assignments and trigger is None:
        return window
    storage = next(
        s
        for s in snapshot.current_storage_states
        if s.execution_scope_id
        == next(
            a.execution_scope_id
            for a in context.assignments
            if a.assignment_id == window.assignment_id
        )
    )
    pending = tuple(
        a
        for a in context.supplemental_assignments
        if a.execution_scope_id == storage.execution_scope_id
        and a.completed_at is None
        and a.required_by > snapshot.captured_at
    )
    runs: list[list[int]] = []
    old_boundaries = {at for g in pending for at in (g.starts_at, g.ends_at)}
    bridge_goal = next(
        (
            goal for goal in pending
            if trigger is not None
            and goal.assignment_id == trigger.supplemental_shortfall_id
            and goal.starts_at <= snapshot.captured_at < goal.ends_at
            and all(
                goal.ends_at not in (other.starts_at, other.ends_at)
                for other in pending if other.assignment_id != goal.assignment_id
            )
        ),
        None,
    )
    for n, (intent, energy) in enumerate(
        zip(window.schedule.intervals, window.projection.intervals, strict=True)
    ):
        main = any(
            s.starts_at < intent.ends_at and intent.starts_at < s.ends_at
            for s in window.main_segments
        ) or any(
            r.segment.starts_at < intent.ends_at and intent.starts_at < r.segment.ends_at
            for r in window.retained_main_segments
        )
        if main or intent.intent not in {
            DailyStorageIntent.NOM,
            DailyStorageIntent.GRID_REQUIREMENT,
        }:
            continue
        # An active bridge goal may need a little more energy than fits in its
        # retained window. Keep consecutive grid charging together at its end.
        extends_bridge_goal = (
            bridge_goal is not None
            and intent.starts_at == bridge_goal.ends_at
            and intent.intent is DailyStorageIntent.GRID_REQUIREMENT
            and energy.storage_energy_at_start_wh + 1e-6
            < bridge_goal.target_soc * storage.usable_capacity_wh
        )
        if (
            not runs
            or runs[-1][-1] != n - 1
            or window.schedule.intervals[n - 1].intent is not intent.intent
            or (intent.starts_at in old_boundaries and not extends_bridge_goal)
            or (
                (
                    window.projection.intervals[n - 1].storage_energy_at_end_wh
                    > window.projection.intervals[n - 1].storage_energy_at_start_wh
                )
                != (energy.storage_energy_at_end_wh > energy.storage_energy_at_start_wh)
            )
        ):
            runs.append([])
        runs[-1].append(n)
    goals = []
    used: set[int] = set()
    for old in pending:
        found = False
        original_grid = tuple(
            s for p in context.main_plans if p.plan_id == old.plan_id
            for s in p.segments if s.segment_id in old.segment_ids
            and s.primitive is ExecutionPrimitive.CHARGE_AT_POWER)
        retained_grid = tuple(i for i in window.schedule.intervals
                              if i.intent is DailyStorageIntent.GRID_REQUIREMENT
                              and any(s.starts_at <= i.starts_at and i.ends_at <= s.ends_at
                                      for s in original_grid))
        # Prefer the actual bound window. An unrelated earlier NOM interval
        # with already-high SOC is not execution of this charge assignment.
        ordered_runs = sorted(enumerate(runs), key=lambda item: not (
            window.projection.intervals[item[1][0]].starts_at < old.ends_at
            and old.starts_at < window.projection.intervals[item[1][-1]].ends_at
        ))
        for k, run in ordered_runs:
            if k in used:
                continue
            first = window.projection.intervals[run[0]]
            last = window.projection.intervals[run[-1]]
            overlaps_original = first.starts_at < old.ends_at and old.starts_at < last.ends_at
            # A surviving old grid command must retain its own goal. Rebinding
            # to earlier PV while leaving that command anonymous is not repair.
            if retained_grid and not any(first.starts_at <= i.starts_at
                                         and i.ends_at <= last.ends_at for i in retained_grid):
                continue
            if not overlaps_original and (
                first.storage_energy_at_start_wh + 1e-6
                >= old.target_soc * storage.usable_capacity_wh
            ):
                continue
            hit = next(
                (
                    i.ends_at
                    for n in run
                    if (
                        (i := window.projection.intervals[n]).ends_at <= old.required_by
                        and i.storage_energy_at_end_wh
                        > first.storage_energy_at_start_wh + 1e-6
                        and i.storage_energy_at_end_wh + 1e-6
                        >= old.target_soc * storage.usable_capacity_wh
                    )
                ),
                None,
            )
            if hit is None or first.starts_at >= old.required_by:
                continue
            # Keep the identity/target/latest energy time; only the route is revised.
            goals.append(
                replace(old, starts_at=first.starts_at, ends_at=hit, plan_id="", segment_ids=())
            )
            used.add(k)
            found = True
            break
        if not found:
            return None
    if trigger is not None:
        for k, run in enumerate(runs):
            if k in used:
                continue
            first = window.projection.intervals[run[0]]
            last = window.projection.intervals[run[-1]]
            if last.ends_at > trigger.next_starts_at or (
                last.storage_energy_at_end_wh <= first.storage_energy_at_start_wh + 1e-6
            ):
                continue
            due = next(
                (
                    i.starts_at
                    for i in trigger.deficits
                    if i.deficit_wh > 1e-6 and i.starts_at >= last.ends_at
                ),
                trigger.next_starts_at,
            )
            identity = (
                "supplemental:"
                + sha256(
                    repr(
                        (
                            window.assignment_id,
                            window.schedule.schedule_id,
                            first.starts_at,
                            last.ends_at,
                        )
                    ).encode()
                ).hexdigest()[:20]
            )
            goals.append(
                SupplementalChargeAssignment(
                    identity,
                    window.assignment_id,
                    storage.execution_scope_id,
                    min(1.0, last.storage_energy_at_end_wh / storage.usable_capacity_wh),
                    first.starts_at,
                    last.ends_at,
                    due,
                )
            )
    # Future commanded charging from an old supplemental route may disappear
    # or be explicitly owned in the new candidate, never survive anonymously.
    old_grid = tuple(s for old in pending for p in context.main_plans if p.plan_id == old.plan_id
                     for s in p.segments if s.segment_id in old.segment_ids
                     and s.primitive is ExecutionPrimitive.CHARGE_AT_POWER)
    for interval in window.schedule.intervals:
        if interval.intent is not DailyStorageIntent.GRID_REQUIREMENT or not any(
            s.starts_at <= interval.starts_at and interval.ends_at <= s.ends_at for s in old_grid
        ):
            continue
        if not (any(g.starts_at <= interval.starts_at and interval.ends_at <= g.ends_at
                    for g in goals)
                or any(s.starts_at <= interval.starts_at and interval.ends_at <= s.ends_at
                       for s in window.main_segments)
                or any(r.segment.starts_at <= interval.starts_at
                       and interval.ends_at <= r.segment.ends_at
                       for r in window.retained_main_segments)):
            return None
    return replace(window, supplemental_assignments=tuple(goals))
