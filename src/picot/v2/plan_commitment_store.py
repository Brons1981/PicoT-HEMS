"""Durable active execution commitment state required by V2ADR-052."""

from __future__ import annotations

import json
import os
from copy import deepcopy
from dataclasses import asdict, dataclass, replace
from datetime import UTC, date, datetime
from hashlib import sha256
from math import isfinite
from pathlib import Path
from typing import Any, cast

from picot.architecture_ownership import architecture_ownership
from picot.domain.charge_source_policy import ChargeSourcePolicy
from picot.domain.daily_reference_charge_window import DailyMainChargeWindow
from picot.domain.energy_path import ProjectedEnergyState, RetainedExecutionOrigin, SocConstraint
from picot.domain.evaluation import EvaluationRecord
from picot.domain.execution_plan import ExecutionPlan, ExecutionPlanLifecycle, ExecutionPlanSegment
from picot.domain.execution_primitive import ExecutionPrimitive
from picot.domain.market_daily_assignment import MarketAssignmentStatus, MarketDailyAssignment
from picot.domain.market_execution import MarketExecutionProgress
from picot.domain.market_plan_binding import MarketPlanBinding
from picot.domain.market_plan_revision import MarketPlanRevision
from picot.domain.market_user_rule import MarketUserRule
from picot.domain.supplemental_charge import SupplementalChargeAssignment
from picot.planner.market_route_admission import MarketAdmission
from picot.v2.completed_route_history import is_reset_household_route, passive_remainder_available
from picot.v2.daily_bridge import BridgeEnergyInterval, DailyBridgeState, DailyBridgeTrigger
from picot.v2.daily_charge_assignment import (
    DailyChargeAssignment,
    DailyChargeRevisionReason,
    DailyChargeSegment,
    DailyMainShortfallTrigger,
    published_assignments,
)
from picot.v2.daily_pv_comparison import (
    DailyMainPVSurplusTrigger,
    DailyPVComparisonBasis,
    DailyPVComparisonState,
)
from picot.v2.daily_recalculation import (
    DailyMainRecalculationTrigger,
    DailyPlanRecalculationRequest,
)
from picot.v2.json_file_cache import JSONFileCache
from picot.v2.route_choice import RouteChoiceStoreMixin

ARCHITECTURE_OWNERSHIP = architecture_ownership("plan_store", __name__)
COMMITMENT_METHOD_VERSION = "household-energy-path-commitment:v9"
COMPARISON_PREVIOUS_COMMITMENT_METHOD_VERSION = "household-energy-path-commitment:v7"
MATERIALITY_PREVIOUS_COMMITMENT_METHOD_VERSION = "household-energy-path-commitment:v6"
TIMING_PREVIOUS_COMMITMENT_METHOD_VERSION = "household-energy-path-commitment:v5"
DEFECTIVE_COMMITMENT_METHOD_VERSION = "household-energy-path-commitment:v4"
PREVIOUS_COMMITMENT_METHOD_VERSION = "household-energy-path-commitment:v3"
EARLIER_COMMITMENT_METHOD_VERSION = "household-energy-path-commitment:v2"
LEGACY_COMMITMENT_METHOD_VERSION = "legacy-pre-household-simulation"


@dataclass(frozen=True, slots=True)
class JointEVAcceptance:
    """Explicit ED user acceptance; never created by passive advice calculation."""

    selection_id: str
    session_id: str
    request_revision: int
    accepted_at: datetime

    def __post_init__(self) -> None:
        if (not self.selection_id or not self.session_id
                or type(self.request_revision) is not int or self.request_revision < 1
                or self.accepted_at.utcoffset() is None):
            raise ValueError("joint EV acceptance requires explicit identity and aware time")


@dataclass(frozen=True, slots=True)
class CommittedPlanSegment:
    """Canonical segment retained as part of the durable incumbent path."""

    starts_at: datetime
    ends_at: datetime
    primitive: str
    source_policy: str | None
    storage_export_target_wh: float | None = None

    def __post_init__(self) -> None:
        for value in (self.starts_at, self.ends_at):
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError("committed segment timestamps must be timezone-aware")
        if self.starts_at >= self.ends_at:
            raise ValueError("committed segment start must precede end")
        if not self.primitive.strip():
            raise ValueError("committed segment primitive must be explicit")
        if self.source_policy is not None and not self.source_policy.strip():
            raise ValueError("committed segment source policy must be explicit")
        if self.storage_export_target_wh is not None:
            if self.storage_export_target_wh <= 0.0:
                raise ValueError("committed export target must be positive")
            if self.primitive != "discharge_at_power":
                raise ValueError("only committed discharge may carry an export target")


@dataclass(frozen=True, slots=True)
class CommittedHouseholdLoadInterval:
    """Frozen household forecast evidence used by the admitted plan."""

    interval_id: str
    starts_at: datetime
    ends_at: datetime
    expected_energy_wh: float
    confidence: float
    source_reference: str
    method_version: str

    battery_excluded_energy_wh: float = 0.0

    def __post_init__(self) -> None:
        if not 0 <= self.battery_excluded_energy_wh <= self.expected_energy_wh:
            raise ValueError("committed excluded demand must be a physical subset")
        if any(
            not value.strip()
            for value in (
                self.interval_id,
                self.source_reference,
                self.method_version,
            )
        ):
            raise ValueError("committed household-load lineage must be explicit")
        for value in (self.starts_at, self.ends_at):
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError(
                    "committed household-load timestamps must be timezone-aware"
                )
        if self.starts_at >= self.ends_at:
            raise ValueError("committed household-load interval must be positive")
        if self.expected_energy_wh < 0.0:
            raise ValueError("committed household energy must be non-negative")
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError("committed household confidence must be bounded")


@dataclass(frozen=True, slots=True)
class CommittedStorageEnergyCheckpoint:
    """Frozen lower/central/upper storage corridor for one plan checkpoint."""

    at: datetime
    lower_energy_wh: float
    central_energy_wh: float
    upper_energy_wh: float

    def __post_init__(self) -> None:
        if self.at.tzinfo is None or self.at.utcoffset() is None:
            raise ValueError("committed storage checkpoint must be timezone-aware")
        if not (
            0.0
            <= self.lower_energy_wh
            <= self.central_energy_wh
            <= self.upper_energy_wh
        ):
            raise ValueError("committed storage corridor must be ordered")


@dataclass(frozen=True, slots=True)
class ActivePlanCommitment:
    execution_scope_id: str
    plan_id: str
    plan_revision: int
    primitive: str
    source_policy: str
    starts_at: datetime
    ends_at: datetime
    target_energy_wh: float
    selection_method_version: str = COMMITMENT_METHOD_VERSION
    planner_id: str = "canonical"
    schedule_id: str | None = None
    worst_case_financial_result_eur: float | None = None
    average_charge_window_price_eur_per_kwh: float | None = None
    minimum_confidence: float | None = None
    reserve_respected_across_scenarios: bool | None = None
    target_held_across_scenarios: bool | None = None
    minimum_storage_energy_at_horizon_end_wh: float | None = None
    segments: tuple[CommittedPlanSegment, ...] = ()
    selection_reason: str | None = None
    replaced_plan_id: str | None = None
    selected_at: datetime | None = None
    household_load_intervals: tuple[CommittedHouseholdLoadInterval, ...] = ()
    storage_energy_checkpoints: tuple[CommittedStorageEnergyCheckpoint, ...] = ()
    candidate_family: str | None = None
    pv_preservation_dates: tuple[date, ...] = ()

    def __post_init__(self) -> None:
        if any(
            not value.strip()
            for value in (
                self.execution_scope_id,
                self.plan_id,
                self.primitive,
                self.source_policy,
                self.selection_method_version,
                self.planner_id,
            )
        ):
            raise ValueError("active plan commitment fields must be explicit")
        if self.plan_revision < 1:
            raise ValueError("plan revision must be positive")
        if self.target_energy_wh <= 0.0:
            raise ValueError("commitment target energy must be positive")
        for value in (self.starts_at, self.ends_at):
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError("commitment timestamps must be timezone-aware")
        if self.starts_at >= self.ends_at:
            raise ValueError("commitment start must precede end")
        if self.schedule_id is not None and not self.schedule_id.strip():
            raise ValueError("commitment schedule id must be explicit")
        for evidence_value in (self.selection_reason, self.replaced_plan_id):
            if evidence_value is not None and not evidence_value.strip():
                raise ValueError("commitment replacement evidence must be explicit")
        if self.candidate_family is not None and not self.candidate_family.strip():
            raise ValueError("commitment candidate family must be explicit")
        if self.selected_at is not None:
            if (
                self.selected_at.tzinfo is None
                or self.selected_at.utcoffset() is None
            ):
                raise ValueError("commitment selection time must be timezone-aware")
            if self.selected_at >= self.ends_at:
                raise ValueError("commitment selection must precede plan end")
        if (
            self.household_load_intervals or self.storage_energy_checkpoints
        ) and self.selected_at is None:
            raise ValueError("commitment monitoring baselines require selection time")
        if any(
            left.ends_at > right.starts_at
            for left, right in zip(self.segments, self.segments[1:], strict=False)
        ):
            raise ValueError("committed plan segments must not overlap")
        if self.minimum_confidence is not None and not (
            0.0 <= self.minimum_confidence <= 1.0
        ):
            raise ValueError("commitment confidence must be bounded")
        if (
            self.minimum_storage_energy_at_horizon_end_wh is not None
            and self.minimum_storage_energy_at_horizon_end_wh < 0.0
        ):
            raise ValueError("commitment horizon energy must be non-negative")
        if any(
            left.ends_at > right.starts_at
            for left, right in zip(
                self.household_load_intervals,
                self.household_load_intervals[1:],
                strict=False,
            )
        ):
            raise ValueError("committed household-load intervals must not overlap")
        checkpoint_times = tuple(
            checkpoint.at for checkpoint in self.storage_energy_checkpoints
        )
        if checkpoint_times != tuple(sorted(set(checkpoint_times))):
            raise ValueError(
                "committed storage checkpoints must be unique and ordered"
            )
        if self.pv_preservation_dates != tuple(
            sorted(set(self.pv_preservation_dates))
        ):
            raise ValueError("PV preservation dates must be unique and ordered")


def active_pv_preservation_dates(
    commitment: ActivePlanCommitment,
    *,
    captured_at: datetime,
) -> tuple[date, ...]:
    """Return active User Rule dates, including pre-DEV.235 commitments."""

    current_date = captured_at.date()
    derived = {
        segment.starts_at.date()
        for segment in commitment.segments
        if segment.primitive == "charge_at_power"
        and segment.starts_at.date() >= current_date
    }
    derived.update(
        item for item in commitment.pv_preservation_dates if item >= current_date
    )
    return tuple(sorted(derived))


class ActivePlanCommitmentStore(RouteChoiceStoreMixin):
    """Atomically persist at most one active commitment per execution scope."""

    def __init__(self, path: Path, *, incident_path: Path | None = None) -> None:
        self._path = path
        self._incident_path = incident_path
        self._read_cache = JSONFileCache(path)

    def load_plan_history(self) -> dict[str, object]:
        """Return detached, bounded records; never restore or revise historical plans."""
        payload = self._read_payload()
        for key in ("active_execution_plan_ids", "execution_plans", "daily_main_history",
                    "daily_assignments"):
            if not isinstance(payload.get(key, {}), dict):
                raise ValueError("invalid plan history collection")
        active = set(payload.get("active_execution_plan_ids", {}).values())
        records = dict(payload.get("execution_plans", {}))
        reasons = {}
        omitted = 0
        for record in payload.get("daily_main_history", {}).values():
            if not isinstance(record, dict):
                omitted += 1
                continue
            plan = record.get("plan", {})
            owner = record.get("assignment", {})
            if not isinstance(plan, dict) or not isinstance(owner, dict):
                omitted += 1
                continue
            plan_id = plan.get("plan_id")
            if isinstance(plan_id, str) and plan_id:
                records.setdefault(plan_id, plan)
                if owner.get("route_plan_id") == plan_id:
                    reasons[plan_id] = owner.get("revision_reason")
        for owner in payload.get("daily_assignments", {}).values():
            if isinstance(owner, dict) and isinstance(owner.get("route_plan_id"), str):
                reasons[owner["route_plan_id"]] = owner.get("revision_reason")
        ordered = []
        for plan_id, plan in records.items():
            try:
                created = datetime.fromisoformat(plan["created_at"])
                if created.utcoffset() is None or plan.get("plan_id") != plan_id:
                    raise ValueError("invalid plan history identity")
                parts = plan.get("segments")
                if not isinstance(parts, list) or not parts:
                    raise ValueError("missing historical segments")
                for part in parts[:512]:
                    if not isinstance(part, dict) or any(
                        isinstance(part.get(key), (list, dict)) for key in (
                            "starts_at", "ends_at", "primitive", "purpose",
                            "requested_power_w", "charge_source_policy",
                        )
                    ):
                        raise ValueError("invalid historical segment")
                    start = datetime.fromisoformat(part["starts_at"])
                    end = datetime.fromisoformat(part["ends_at"])
                    if start.utcoffset() is None or end.utcoffset() is None or end <= start:
                        raise ValueError("invalid historical interval")
                ordered.append((plan_id in active, created, plan_id, plan))
            except (KeyError, ValueError, TypeError, AttributeError):
                omitted += 1
        ordered.sort(key=lambda row: row[:3], reverse=True)
        plans = []
        for is_active, _, plan_id, plan in ordered[:20]:
            segments = [{key: part.get(key) for key in (
                "starts_at", "ends_at", "primitive", "purpose", "requested_power_w",
                "charge_source_policy",
            )} for part in plan.get("segments", [])[:512]]
            plans.append({
                "plan_id": plan_id, "created_at": plan["created_at"],
                "execution_scope_id": plan.get("execution_scope_id"),
                "energy_path_id": plan.get("winning_energy_path_id"),
                "revision_reason": reasons.get(plan_id), "active": is_active,
                "segments": segments, "segments_truncated": len(plan.get("segments", [])) > 512,
            })
        return {"status": "available" if plans else "unavailable", "plans": plans,
                "truncated": len(ordered) > 20, "omitted_invalid_records": omitted}

    def load_ev_exclusion_scopes(self) -> set[str]:
        """Restore physical exclusion independently of replaceable economic plans."""
        raw = self._read_payload().get("ev_exclusion_scopes", [])
        if not isinstance(raw, list) or any(not isinstance(v, str) or not v for v in raw):
            raise ValueError("invalid persisted EV exclusion scopes")
        return set(raw)

    def save_ev_exclusion_scopes(self, scopes: set[str]) -> None:
        if any(not isinstance(v, str) or not v for v in scopes):
            raise ValueError("invalid EV exclusion scope")
        payload = self._load_payload()
        value = sorted(scopes)
        if payload.get("ev_exclusion_scopes", []) != value:
            payload["ev_exclusion_scopes"] = value
            self._write(payload)

    def load(self, execution_scope_id: str) -> ActivePlanCommitment | None:
        if not self._path.exists():
            return None
        try:
            payload = json.loads(self._path.read_text(encoding="utf-8"))
            commitments = payload["commitments"]
            raw = commitments.get(execution_scope_id)
            return _deserialize(raw) if raw is not None else None
        except (json.JSONDecodeError, KeyError, OSError, TypeError, ValueError) as exc:
            self._record_incident("commitment_store_unreadable", exc)
            return None

    def save(self, commitment: ActivePlanCommitment) -> None:
        payload = self._load_payload()
        serialized = asdict(commitment)
        serialized["starts_at"] = commitment.starts_at.isoformat()
        serialized["ends_at"] = commitment.ends_at.isoformat()
        serialized["selected_at"] = (
            commitment.selected_at.isoformat()
            if commitment.selected_at is not None
            else None
        )
        serialized["pv_preservation_dates"] = [
            item.isoformat() for item in commitment.pv_preservation_dates
        ]
        serialized["segments"] = [
            {
                "starts_at": segment.starts_at.isoformat(),
                "ends_at": segment.ends_at.isoformat(),
                "primitive": segment.primitive,
                "source_policy": segment.source_policy,
                "storage_export_target_wh": segment.storage_export_target_wh,
            }
            for segment in commitment.segments
        ]
        serialized["household_load_intervals"] = [
            {
                "interval_id": interval.interval_id,
                "starts_at": interval.starts_at.isoformat(),
                "ends_at": interval.ends_at.isoformat(),
                "expected_energy_wh": interval.expected_energy_wh,
                "confidence": interval.confidence,
                "source_reference": interval.source_reference,
                "method_version": interval.method_version,
            }
            for interval in commitment.household_load_intervals
        ]
        serialized["storage_energy_checkpoints"] = [
            {
                "at": checkpoint.at.isoformat(),
                "lower_energy_wh": checkpoint.lower_energy_wh,
                "central_energy_wh": checkpoint.central_energy_wh,
                "upper_energy_wh": checkpoint.upper_energy_wh,
            }
            for checkpoint in commitment.storage_energy_checkpoints
        ]
        payload["commitments"][commitment.execution_scope_id] = serialized
        self._write(payload)

    def load_daily_assignments(self) -> tuple[DailyChargeAssignment, ...]:
        """Load durable daily tasks without treating corrupt state as a new day."""
        payload = self._read_payload()
        try:
            records = payload.get("daily_assignments", {})
            if not isinstance(records, dict):
                raise ValueError("daily assignments must be an object")
            assignments = tuple(_deserialize_daily(item) for item in records.values())
            if any(key != item.assignment_id for key, item in zip(
                records, assignments, strict=True
            )):
                raise ValueError("daily assignment identity does not match its storage key")
            return assignments
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            self._record_incident("daily_charge_state_unreadable", exc)
            raise ValueError("daily charge state unreadable; refusing to recreate tasks") from exc

    def reconcile_daily_publication(
        self, *, now: datetime, timezone: str, execution_scope_id: str,
        price_intervals: tuple[tuple[datetime, datetime], ...],
    ) -> tuple[DailyChargeAssignment, ...]:
        """Create missing daily identities once, including after an offline start.

        This entry point consumes canonical price coverage; it neither selects
        windows nor binds legacy execution segments to the new main task.
        """
        existing = self.load_daily_assignments()
        reconciled = published_assignments(
            now=now, timezone=timezone, execution_scope_id=execution_scope_id,
            price_intervals=price_intervals, existing=existing,
        )
        previous = {a.assignment_id: a for a in existing}
        additions = tuple(a for a in reconciled if a.assignment_id not in previous)
        if additions:
            payload = self._load_payload()
            records = payload.setdefault("daily_assignments", {})
            for assignment in additions:
                records[assignment.assignment_id] = _serialize_daily(assignment)
            self._write(payload)
        return reconciled

    def save_daily_assignment(self, assignment: DailyChargeAssignment) -> None:
        """Persist one lifecycle transition using the existing single-writer store.

        A stale route or duplicate publication cannot reset completion. Active
        execution-plan resets intentionally do not remove daily goal history.
        """
        existing = {a.assignment_id: a for a in self.load_daily_assignments()}
        previous = existing.get(assignment.assignment_id)
        if previous == assignment:
            return
        if previous is not None:
            if previous.completed_at is not None:
                raise ValueError("completed daily assignment cannot be overwritten")
            if assignment.created_at != previous.created_at:
                raise ValueError("daily assignment creation identity cannot be replaced")
            if assignment.revision == previous.revision:
                expected = replace(previous, completed_at=assignment.completed_at,
                                   completion_evidence_id=assignment.completion_evidence_id,
                                   completion_segment_id=assignment.completion_segment_id,
                                   historical_completion_segment=assignment.historical_completion_segment,
                                   historical_completion_plan_id=assignment.historical_completion_plan_id)
                if assignment != expected:
                    raise ValueError("route changes require a new daily revision")
            elif assignment.revision != previous.revision + 1:
                raise ValueError("stale or skipped daily assignment revision")
            elif previous.revised_at is not None and (
                assignment.revised_at is None or assignment.revised_at < previous.revised_at
            ):
                raise ValueError("daily assignment revision time cannot move backwards")
        payload = self._load_payload()
        payload.setdefault("daily_assignments", {})[assignment.assignment_id] = _serialize_daily(
            assignment
        )
        self._write(payload)

    def bind_daily_main_plan(
        self,
        *,
        plan: ExecutionPlan,
        window: DailyMainChargeWindow,
        activate: bool = False,
        optimisation_trigger: (
            DailyMainShortfallTrigger | DailyMainPVSurplusTrigger | DailyBridgeTrigger
            | DailyMainRecalculationTrigger | None
        ) = None,
        bridge_deficits: tuple[BridgeEnergyInterval, ...] = (),
        pv_comparison_basis: DailyPVComparisonBasis | None = None,
        market_binding: MarketPlanBinding | None = None,
        market_admission: MarketAdmission | None = None,
        market_revisions: tuple[MarketPlanRevision, ...] = (),
        joint_ev_acceptance: JointEVAcceptance | None = None,
    ) -> DailyChargeAssignment:
        """Bind explicit winning source segments, never infer ownership from mode.

        The canonical Plan Builder supplies the plan and its source-path IDs.
        The full immutable execution plan and ownership are written atomically.
        This does not admit execution or complete the daily goal from a forecast.
        """
        if market_revisions and (
            not activate or market_binding is not None or market_admission is not None
        ):
            raise ValueError("market revision requires exclusive atomic active publication")
        assignment = next(
            (a for a in self.load_daily_assignments() if a.assignment_id == window.assignment_id),
            None,
        )
        if assignment is None:
            raise ValueError("daily assignment must exist before binding its winning plan")
        if joint_ev_acceptance is not None:
            if (not activate or not isinstance(optimisation_trigger, DailyMainRecalculationTrigger)
                    or optimisation_trigger.request.request_id
                    != "joint-ev:" + joint_ev_acceptance.selection_id
                    or optimisation_trigger.request.assignment_ids != (assignment.assignment_id,)
                    or optimisation_trigger.request.route_choice_token is not None
                    or optimisation_trigger.request.requested_at > joint_ev_acceptance.accepted_at
                    or self.load_daily_recalculation_request() is not None):
                raise ValueError("joint EV acceptance requires its own current scoped revision")
        if plan.snapshot_id != window.projection.snapshot_id:
            raise ValueError("winning plan and main window snapshot must match")
        if plan.execution_scope_id != assignment.execution_scope_id:
            raise ValueError("winning main plan belongs to another execution scope")
        owned = {s.segment_id: s for s in window.main_segments}
        matched = tuple(s for s in plan.segments if s.source_path_segment_id in owned)
        if len(matched) != len(owned) or {s.source_path_segment_id for s in matched} != set(owned):
            raise ValueError("winning plan must preserve every explicit main source segment")
        for segment in matched:
            source = owned[segment.source_path_segment_id]
            if (segment.starts_at, segment.ends_at) != (source.starts_at, source.ends_at):
                raise ValueError("winning plan must preserve main segment boundaries")
            if segment.main_assignment_id not in (None, assignment.assignment_id):
                raise ValueError("winning main segment belongs to another daily assignment")
            if segment.retained_execution_origin is not None:
                raise ValueError("new main goal cannot claim another route's execution origin")
        main_segments = tuple(
            DailyChargeSegment(s.segment_id, s.starts_at, s.ends_at) for s in matched
        )
        same_binding = (
            assignment.route_plan_id == plan.plan_id and assignment.main_segments == main_segments
        )
        if same_binding and (plan.evaluation_id, plan.created_at) != (
            assignment.revision_evidence_id, assignment.revised_at,
        ):
            raise ValueError("winning plan does not match the stored daily revision evidence")
        if same_binding and market_revisions:
            payload = self._load_payload()
            recorded = payload.get("market_plan_revisions", {}).get(plan.plan_id, ())
            if (not activate or self.load_active_daily_main_plan(plan.execution_scope_id) != plan
                    or [r["evidence"] for r in recorded]
                    != [self._market_revision_evidence(r) for r in market_revisions]):
                raise ValueError("repeated market revision must match its admitted evidence")
            for revision in market_revisions:
                revision.validate_plan(plan)
            return assignment
        if optimisation_trigger is not None:
            optimisation_trigger.validate(assignment, plan.snapshot_id, plan.created_at)
            if isinstance(optimisation_trigger, DailyMainRecalculationTrigger):
                if (joint_ev_acceptance is None
                        and self.load_daily_recalculation_request()
                        != optimisation_trigger.request):
                    raise ValueError("manual recalculation request is no longer pending")
            if optimisation_trigger.target_wh != window.target_storage_energy_wh:
                raise ValueError("shortfall trigger and revised target must match")
            active_plan = self.load_active_daily_main_plan(plan.execution_scope_id)
            if active_plan is None or active_plan.plan_id != optimisation_trigger.active_plan_id:
                raise ValueError("shortfall trigger active plan has changed")
            if not activate:
                raise ValueError("a main revision must atomically activate its execution plan")
        elif assignment.revision and not same_binding:
            raise ValueError("bound daily main route requires an explicit optimisation trigger")
        if isinstance(optimisation_trigger, DailyBridgeTrigger):
            if optimisation_trigger.supplemental_shortfall_id is not None:
                goal = next((a for a in self.load_supplemental_assignments()
                             if a.assignment_id == optimisation_trigger.supplemental_shortfall_id),
                            None)
                if goal is None or goal.completed_at is not None or (
                    goal.next_assignment_id != assignment.assignment_id
                    or goal.plan_id != optimisation_trigger.active_plan_id
                    or goal.required_by <= plan.created_at
                ):
                    raise ValueError("supplemental shortfall requires current open ownership")
            completed = next(
                (a for a in self.load_daily_assignments()
                 if a.assignment_id == optimisation_trigger.completed_assignment_id), None,
            )
            if (completed is None or completed.completed_at is None
                    or completed.completed_at > plan.created_at
                    or completed.execution_scope_id != assignment.execution_scope_id
                    or completed.delivery_date >= assignment.delivery_date):
                raise ValueError("bridge requires a proven completed daily goal")
            if optimisation_trigger.historical_completion_id is not None:
                recovered_id = optimisation_trigger.historical_completion_id
                recovered = next((a for a in self.load_daily_assignments()
                                  if a.assignment_id == recovered_id), None)
                if (recovered is None or recovered.historical_completion_segment is None
                        or recovered.execution_scope_id != assignment.execution_scope_id):
                    raise ValueError("reconciliation requires historical completion evidence")
            previous_plan = self.load_daily_main_plan(assignment.assignment_id)
            assert previous_plan is not None
            # A bridge can lie between main blocks of the same daily goal.
            # Elapsed blocks remain in daily_main_history, not in the new
            # future execution horizon. Ongoing and future blocks stay protected.
            originals = tuple(s for s in previous_plan.segments
                              if s.segment_id in {m.segment_id for m in assignment.main_segments}
                              and s.ends_at > plan.created_at)
            if not originals or len(matched) != len(originals) or any(
                any(getattr(a, field) != getattr(b, field) for field in (
                    "starts_at", "ends_at", "primitive", "requested_power_w", "soc_constraint",
                    "capability_id", "charge_source_policy", "energy_profile_id",
                )) for a, b in zip(matched, originals, strict=True)
            ):
                raise ValueError("bridge cannot move or change the next main session")
            if (not bridge_deficits
                    or bridge_deficits[-1].ends_at != optimisation_trigger.next_starts_at):
                raise ValueError("bridge requires remaining deficit evidence to its endpoint")
            DailyBridgeState(assignment.assignment_id, plan.plan_id,
                             optimisation_trigger.next_starts_at, bridge_deficits)
            if bridge_deficits[0].starts_at != plan.created_at or (
                optimisation_trigger.next_starts_at != min(s.starts_at for s in originals)
            ):
                raise ValueError("bridge must cover now to the unchanged next main start")
        elif bridge_deficits:
            raise ValueError("bridge evidence requires an explicit reserve trigger")
        active_reserve_origin = self.load_active_daily_main_plan(plan.execution_scope_id)
        if active_reserve_origin is not None:
            self._retains_reserve_instructions(active_reserve_origin, plan)
        if not same_binding:
            self._validate_retained_main_segments(plan, window)
        bound = assignment if same_binding else assignment.bind_main_route(
            plan_id=plan.plan_id,
            segments=main_segments,
            at=plan.created_at,
            reason=(optimisation_trigger.revision_reason if optimisation_trigger is not None
                    else DailyChargeRevisionReason.INITIAL),
            evidence_id=plan.evaluation_id,
        )
        payload = self._load_payload()
        plans = payload.setdefault("daily_execution_plans", {})
        if not isinstance(plans, dict):
            raise ValueError("daily execution plans must be an object")
        serialized = _serialize_execution_plan(plan)
        previous = plans.get(bound.assignment_id)
        if previous is not None and _deserialize_execution_plan(previous) != plan:
            if optimisation_trigger is None:
                raise ValueError("stored daily execution plan is immutable; revision required")
            history = payload.setdefault("daily_main_history", {})
            if not isinstance(history, dict):
                raise ValueError("daily main history must be an object")
            record = {"assignment": _serialize_daily(assignment), "plan": previous}
            if assignment.route_plan_id in history and history[assignment.route_plan_id] != record:
                raise ValueError("historical daily main revision is immutable")
            history[assignment.route_plan_id] = record
            triggers = payload.setdefault("daily_main_revision_triggers", {})
            triggers[plan.plan_id] = {
                **asdict(optimisation_trigger),
                "assessed_at": optimisation_trigger.assessed_at.isoformat(),
                **({"request": {
                    **asdict(optimisation_trigger.request),
                    "requested_at": optimisation_trigger.request.requested_at.isoformat(),
                }} if isinstance(optimisation_trigger, DailyMainRecalculationTrigger) else {}),
                **({
                    "next_starts_at": optimisation_trigger.next_starts_at.isoformat(),
                    "deficits": [
                        {"starts_at": i.starts_at.isoformat(), "ends_at": i.ends_at.isoformat(),
                         "deficit_wh": i.deficit_wh} for i in optimisation_trigger.deficits
                    ],
                } if isinstance(optimisation_trigger, DailyBridgeTrigger) else {}),
            }
        if same_binding and previous is not None:
            return bound
        pv_records = payload.setdefault("daily_pv_comparison", {})
        if pv_comparison_basis is not None:
            if assignment.revision or (
                pv_comparison_basis.assignment_id != assignment.assignment_id
                or pv_comparison_basis.snapshot_id != plan.snapshot_id
                or pv_comparison_basis.captured_at != plan.created_at
                or (pv_comparison_basis.day_starts_at, pv_comparison_basis.day_ends_at)
                != (assignment.starts_at, assignment.ends_at)
            ):
                raise ValueError("PV reference must belong to the first main binding")
            if assignment.assignment_id in pv_records:
                raise ValueError("initial PV comparison reference is immutable")
            pv_records[assignment.assignment_id] = {
                "basis": pv_comparison_basis.to_payload(), "assessed": {},
            }
        if isinstance(optimisation_trigger, DailyMainPVSurplusTrigger):
            pv_state = self.load_daily_pv_comparison(assignment.assignment_id)
            if pv_state.basis is None or pv_state.basis.basis_id != optimisation_trigger.basis_id:
                raise ValueError("PV trigger requires the saved initial reference")
            if optimisation_trigger.comparison_evidence_id in pv_state.assessed_evidence_ids:
                raise ValueError("PV comparison evidence was already assessed")
            prior_plan = self.load_active_daily_main_plan(plan.execution_scope_id)
            assert prior_plan is not None
            protected_market_segments = {
                sid for binding in self.load_market_plan_bindings() for sid in binding.segment_ids
            }
            supplemental_ids: set[str] = set()
            supplemental_segment_ids: set[str] = set()
            for goal in self.load_supplemental_assignments():
                if (goal.completed_at is not None
                        or goal.next_assignment_id != assignment.assignment_id
                        or goal.starts_at <= plan.created_at or goal.plan_id != prior_plan.plan_id
                        or not goal.segment_ids):
                    continue
                parts = tuple(s for s in prior_plan.segments if s.segment_id in goal.segment_ids)
                if len(parts) == len(goal.segment_ids) and all(
                    s.starts_at > plan.created_at and s.main_assignment_id is None
                    and s.segment_id not in protected_market_segments and s.primitive in {
                        ExecutionPrimitive.CHARGE_AT_POWER,
                        ExecutionPrimitive.BALANCE_BIDIRECTIONAL,
                    } for s in parts
                ):
                    supplemental_ids.add(goal.assignment_id)
                    supplemental_segment_ids.update(goal.segment_ids)
            prior_grid = tuple(
                s for s in prior_plan.segments
                if (s.main_assignment_id == assignment.assignment_id
                    or s.segment_id in supplemental_segment_ids)
                and s.primitive is ExecutionPrimitive.CHARGE_AT_POWER
                and s.ends_at > plan.created_at
            )
            proposed_grid = tuple(
                s for s in plan.segments
                if (s.main_assignment_id == assignment.assignment_id
                    or s.purpose in supplemental_ids)
                and s.primitive is ExecutionPrimitive.CHARGE_AT_POWER
            )
            if any(s.requested_power_w is None for s in prior_grid) or any(
                s.requested_power_w is None for s in proposed_grid
            ):
                raise ValueError("PV revision requires explicit grid power")
            prior_grid_wh = sum(
                float(s.requested_power_w)
                * (s.ends_at - max(s.starts_at, plan.created_at)).total_seconds() / 3600
                for s in prior_grid if s.requested_power_w is not None
            )
            if abs(prior_grid_wh - optimisation_trigger.prior_grid_input_wh) > 1e-6:
                raise ValueError("PV trigger must match the active remaining grid charge")
            new_grid_wh = sum(
                float(part.requested_power_w)
                * (part.ends_at - part.starts_at).total_seconds() / 3600
                for part in proposed_grid if part.requested_power_w is not None
            )
            if new_grid_wh >= optimisation_trigger.prior_grid_input_wh - 1e-6:
                raise ValueError("PV revision must reduce the owned future grid charge")
            assessed = pv_records[assignment.assignment_id]["assessed"]
            assessed[optimisation_trigger.comparison_evidence_id] = {
                "outcome": "route_revised", "plan_id": plan.plan_id,
            }
        if isinstance(optimisation_trigger, DailyBridgeTrigger):
            payload.setdefault("daily_bridge_states", {})[bound.assignment_id] = {
                "plan_id": plan.plan_id,
                "next_starts_at": optimisation_trigger.next_starts_at.isoformat(),
                "accepted_deficits": [
                    {"starts_at": i.starts_at.isoformat(), "ends_at": i.ends_at.isoformat(),
                     "deficit_wh": i.deficit_wh} for i in bridge_deficits
                ],
            }
        if activate:
            self._apply_market_revisions(payload, plan, market_revisions)
            self._preserve_market_bindings(
                payload, plan,
                revised_ids=frozenset(r.previous_binding.assignment_id for r in market_revisions),
            )
        self._bind_supplemental(payload, plan, window)
        if market_binding is not None:
            if not activate or market_admission is None:
                raise ValueError("combined market publication requires active admission")
            market_day = next(
                (
                    a
                    for a in self.load_market_daily_assignments()
                    if a.assignment_id == market_binding.assignment_id
                ),
                None,
            )
            if (
                market_day is None
                or market_day.status != "pending"
                or any(
                    b.assignment_id == market_binding.assignment_id
                    for b in self.load_market_plan_bindings()
                )
            ):
                raise ValueError("combined market publication requires an unbound daily action")
            self._validate_market_binding(market_binding, market_day, plan)
            limit = self.market_transition_export_limit(market_binding.assignment_id)
            if limit is not None and market_binding.expected_export_wh > limit + 1e-6:
                raise ValueError("transition cannot replenish released export")
            if market_admission.status != "admissible" or (
                market_admission.assignment_id,
                market_admission.snapshot_id,
                market_admission.expected_export_wh,
            ) != (
                market_binding.assignment_id,
                plan.snapshot_id,
                market_binding.expected_export_wh,
            ):
                raise ValueError("combined market publication requires matching admission")
            if not isinstance(optimisation_trigger, DailyMainShortfallTrigger) or (
                optimisation_trigger.extra_load_assignment_id != market_binding.assignment_id
            ):
                raise ValueError("combined charge optimisation requires its explicit user load")
            payload.setdefault("market_plan_bindings", {})[market_binding.assignment_id] = asdict(
                market_binding
            )
        elif market_admission is not None or (
            isinstance(optimisation_trigger, DailyMainShortfallTrigger)
            and optimisation_trigger.extra_load_assignment_id is not None
        ):
            raise ValueError("user-load revision cannot omit its market binding")
        plans[bound.assignment_id] = serialized
        payload.setdefault("daily_assignments", {})[bound.assignment_id] = _serialize_daily(bound)
        if activate:
            active = payload.setdefault("active_daily_main_assignments", {})
            if not isinstance(active, dict):
                raise ValueError("active daily main assignments must be an object")
            active[plan.execution_scope_id] = bound.assignment_id
            payload.setdefault("active_execution_plan_ids", {})[plan.execution_scope_id] = (
                plan.plan_id
            )
            payload.setdefault("execution_plans", {})[plan.plan_id] = serialized
        if isinstance(optimisation_trigger, DailyMainRecalculationTrigger):
            if joint_ev_acceptance is not None:
                previous_request = payload.get("daily_recalculation")
                if previous_request is not None:
                    payload.setdefault("daily_recalculation_history", {})[
                        previous_request["request_id"]] = previous_request
                request = optimisation_trigger.request
                payload["daily_recalculation"] = {
                    "request_id": request.request_id,
                    "requested_at": request.requested_at.isoformat(),
                    "status": "pending", "pending_assignment_ids": list(request.assignment_ids),
                    "results": {}, "history_preserved": True,
                }
            if optimisation_trigger.request.route_choice_token:
                self._accept_route_choice(payload, optimisation_trigger, bound, plan)
            self._finish_daily_recalculation(
                payload, request_id=optimisation_trigger.request.request_id,
                assignment_id=bound.assignment_id, status="replanned",
                reason=optimisation_trigger.revision_reason.value, plan_id=plan.plan_id,
                snapshot_id=plan.snapshot_id,
            )
        recovery = payload.get("daily_recalculation", {})
        if recovery.get("mode") == "recovery_reset" and recovery.get("status") == "pending":
            recovery["status"] = "completed"
            recovery["results"][bound.assignment_id] = {
                "status": "replanned", "reason": "explicit_planning_recovery",
                "plan_id": plan.plan_id, "snapshot_id": plan.snapshot_id,
            }
        if joint_ev_acceptance is not None:
            self._put_joint_ev_receipt(payload, joint_ev_acceptance, plan)
        self._write(payload)
        return bound

    @staticmethod
    def _put_joint_ev_receipt(
        payload: dict[str, Any], acceptance: JointEVAcceptance, plan: ExecutionPlan,
    ) -> None:
        receipts = payload.setdefault("joint_ev_receipts", {})
        receipt = {
            "selection_id": acceptance.selection_id, "session_id": acceptance.session_id,
            "request_revision": acceptance.request_revision,
            "battery_plan_id": plan.plan_id, "execution_scope_id": plan.execution_scope_id,
            "committed_at": acceptance.accepted_at.isoformat(), "execution_status": "committed",
        }
        if acceptance.selection_id in receipts and receipts[acceptance.selection_id] != receipt:
            raise ValueError("joint EV receipt identity is immutable")
        receipts[acceptance.selection_id] = receipt
        # Receipts support retry/restart, not an unbounded second plan history.
        for key in sorted(receipts, key=lambda k: receipts[k]["committed_at"])[:-30]:
            del receipts[key]

    def load_joint_ev_receipt(self, selection_id: str) -> dict[str, Any] | None:
        receipt = self._read_payload().get("joint_ev_receipts", {}).get(selection_id)
        return deepcopy(receipt) if isinstance(receipt, dict) else None

    def preview_retained_market_bindings(
        self, plan: ExecutionPlan,
    ) -> tuple[MarketPlanBinding, ...]:
        """Validate unchanged market ownership for fresh pre-publication simulation."""
        payload = self._load_payload()
        self._preserve_market_bindings(payload, plan)
        result = []
        for raw in payload.get("market_plan_bindings", {}).values():
            data = dict(raw)
            for key in ("segment_ids", "segment_export_wh", "original_segment_ids"):
                data[key] = tuple(data.get(key, ()))
            result.append(MarketPlanBinding(**data))
        return tuple(result)

    def retain_joint_ev_plan(
        self, *, acceptance: JointEVAcceptance, plan: ExecutionPlan,
    ) -> dict[str, Any]:
        """Record accepted unchanged route only while that exact route is active."""
        if self.load_active_daily_main_plan(plan.execution_scope_id) != plan:
            raise ValueError("joint EV retained route changed before acceptance")
        payload = self._load_payload()
        self._put_joint_ev_receipt(payload, acceptance, plan)
        self._write(payload)
        receipts: dict[str, dict[str, Any]] = payload["joint_ev_receipts"]
        return deepcopy(receipts[acceptance.selection_id])

    def load_supplemental_assignments(self) -> tuple[SupplementalChargeAssignment, ...]:
        try:
            payload = self._read_payload()
            records = payload.get("supplemental_assignments", {})
            result = []
            for key, value in records.items():
                data = dict(value)
                for field in ("starts_at", "ends_at", "required_by", "completed_at"):
                    data[field] = datetime.fromisoformat(data[field]) if data.get(field) else None
                data["segment_ids"] = tuple(data["segment_ids"])
                goal = SupplementalChargeAssignment(**data)
                if goal.assignment_id != key or not goal.plan_id:
                    raise ValueError("supplemental binding is invalid")
                plan_record = next(
                    (
                        p
                        for p in payload.get("daily_execution_plans", {}).values()
                        if p.get("plan_id") == goal.plan_id
                    ),
                    None,
                )
                if plan_record is None:
                    plan_record = payload.get("execution_plans", {}).get(goal.plan_id)
                if plan_record is None:
                    plan_record = (
                        payload.get("daily_main_history", {}).get(goal.plan_id, {}).get("plan")
                    )
                if plan_record is None:
                    raise ValueError("supplemental execution plan is missing")
                plan = _deserialize_execution_plan(plan_record)
                parts = tuple(s for s in plan.segments if s.segment_id in goal.segment_ids)
                if (
                    plan.execution_scope_id != goal.execution_scope_id
                    or len(parts) != len(goal.segment_ids)
                    or not parts
                    or parts[0].starts_at != goal.starts_at
                    or parts[-1].ends_at != goal.ends_at
                    or any(
                        s.purpose != goal.assignment_id or s.main_assignment_id is not None
                        for s in parts
                    )
                ):
                    raise ValueError("supplemental execution lineage is invalid")
                result.append(goal)
            return tuple(sorted(result, key=lambda a: (a.starts_at, a.assignment_id)))
        except (KeyError, TypeError, AttributeError, ValueError) as exc:
            raise ValueError("saved supplemental assignment is invalid") from exc

    @staticmethod
    def _supplemental_record(goal: SupplementalChargeAssignment) -> dict[str, Any]:
        data = asdict(goal)
        for field in ("starts_at", "ends_at", "required_by", "completed_at"):
            value = data[field]
            data[field] = value.isoformat() if value is not None else None
        return data

    def _bind_supplemental(
        self, payload: dict[str, Any], plan: ExecutionPlan, window: DailyMainChargeWindow
    ) -> None:
        previous = {
            a.assignment_id: a
            for a in self.load_supplemental_assignments()
            if a.execution_scope_id == plan.execution_scope_id
        }
        proposed = {a.assignment_id: a for a in window.supplemental_assignments}
        if len(proposed) != len(window.supplemental_assignments):
            raise ValueError("duplicate supplemental ownership")
        retired = set(window.supplemental_retirements)
        if len(retired) != len(window.supplemental_retirements):
            raise ValueError("duplicate supplemental retirement")
        if retired & proposed.keys():
            raise ValueError("supplemental retirement cannot retain the same goal")
        if proposed.keys() & payload.get("supplemental_retirements", {}).keys():
            raise ValueError("retired supplemental assignment cannot be reopened")
        for key in retired:
            old = previous.get(key)
            if old is None or old.completed_at is not None or old.starts_at <= plan.created_at:
                raise ValueError("supplemental retirement requires an unstarted open goal")
            if any(s.purpose == key for s in plan.segments):
                raise ValueError("retired supplemental execution cannot remain in the plan")
        if any(
            a.completed_at is None and a.required_by > plan.created_at and key not in proposed
            and key not in retired
            for key, a in previous.items()
        ):
            raise ValueError("open supplemental assignment cannot be discarded")
        for key, goal in proposed.items():
            old = previous.get(key)
            if old is not None and (
                old.completed_at is not None
                or (old.target_soc, old.required_by, old.next_assignment_id)
                != (goal.target_soc, goal.required_by, goal.next_assignment_id)
            ):
                raise ValueError("supplemental target and required time must be retained")
            if goal.execution_scope_id != plan.execution_scope_id or goal.completed_at is not None:
                raise ValueError("candidate cannot complete a supplemental goal")
            parts = tuple(s for s in plan.segments if s.purpose == key)
            if (
                not parts
                or parts[0].starts_at != goal.starts_at
                or parts[-1].ends_at != goal.ends_at
            ):
                raise ValueError("supplemental window must match its execution segments")
            if any(
                s.main_assignment_id is not None
                or s.primitive
                not in {
                    ExecutionPrimitive.BALANCE_BIDIRECTIONAL,
                    ExecutionPrimitive.CHARGE_AT_POWER,
                }
                for s in parts
            ) or any(a.ends_at != b.starts_at for a, b in zip(parts, parts[1:], strict=False)):
                raise ValueError("supplemental execution must be a separate contiguous charge")
            if old is not None:
                payload.setdefault("supplemental_history", {}).setdefault(key, []).append(
                    self._supplemental_record(old)
                )
            bound_goal = replace(
                goal, plan_id=plan.plan_id, segment_ids=tuple(s.segment_id for s in parts)
            )
            payload.setdefault("supplemental_assignments", {})[key] = self._supplemental_record(
                bound_goal
            )
        # The selected candidate owns the need decision. Store only validates its
        # lifecycle and commits retirement alongside the replacement route.
        for key in sorted(retired):
            record = self._supplemental_record(previous[key])
            payload.setdefault("supplemental_history", {}).setdefault(key, []).append(record)
            payload.setdefault("supplemental_retirements", {})[key] = {
                "assignment": record,
                "retired_at": plan.created_at.isoformat(),
                "replacement_plan_id": plan.plan_id,
                "reason": "bridge_need_no_longer_present",
            }
            del payload["supplemental_assignments"][key]

    def observe_supplemental_completion(
        self,
        *,
        execution_scope_id: str,
        plan_id: str,
        segment_id: str,
        confirmed_since: datetime,
        observed_at: datetime,
        measured_at: datetime,
        soc: float,
        evidence_id: str,
        state_read_at: datetime | None = None,
        state_valid_since: datetime | None = None,
        confirmed_until: datetime | None = None,
    ) -> SupplementalChargeAssignment | None:
        plan = self.load_active_daily_main_plan(execution_scope_id)
        if plan is None or plan.plan_id != plan_id or not evidence_id:
            return None
        segment = next((s for s in plan.segments if s.segment_id == segment_id), None)
        if segment is None or segment.main_assignment_id is not None:
            return None
        goal = next(
            (
                a
                for a in self.load_supplemental_assignments()
                if a.assignment_id == segment.purpose
                and a.plan_id == plan_id
                and segment_id in a.segment_ids
            ),
            None,
        )
        if (
            goal is None
            or goal.completed_at is not None
            or not isfinite(soc)
            or not goal.target_soc <= soc <= 1
        ):
            return goal if goal is not None and goal.completed_at is not None else None
        if not segment.starts_at <= confirmed_since <= min(observed_at, segment.ends_at):
            return None
        if observed_at > segment.ends_at and not (
            confirmed_until is not None and confirmed_until.utcoffset() is not None
            and confirmed_since <= measured_at <= min(confirmed_until, segment.ends_at)
            and confirmed_until <= observed_at
        ):
            return None
        at = measured_at
        fresh = confirmed_since <= measured_at <= observed_at
        if not fresh:
            if not (
                state_read_at is not None
                and state_valid_since is not None
                and state_valid_since <= measured_at <= state_read_at <= observed_at
                and state_valid_since <= goal.starts_at <= state_read_at
                and segment.starts_at <= state_read_at <= segment.ends_at
            ):
                return None
            at = state_read_at
        if not goal.starts_at <= at <= goal.ends_at:
            return None
        done = replace(
            goal,
            completed_at=at,
            completion_evidence_id=(
                f"confirmed-supplemental:{plan_id}:{segment_id}:{evidence_id}:"
                f"measured={measured_at.isoformat()}:read={state_read_at}:since={state_valid_since}:"
                f"received={observed_at.isoformat()}:confirmed_until={confirmed_until}"
            ),
        )
        payload = self._load_payload()
        payload["supplemental_assignments"][goal.assignment_id] = self._supplemental_record(done)
        self._write(payload)
        return done

    def load_daily_bridge_state(self, assignment_id: str) -> DailyBridgeState | None:
        try:
            raw = self._read_payload().get("daily_bridge_states", {}).get(assignment_id)
            if raw is None:
                return None
            return DailyBridgeState(
                assignment_id,
                raw["plan_id"],
                datetime.fromisoformat(raw["next_starts_at"]),
                tuple(
                    BridgeEnergyInterval(
                        datetime.fromisoformat(i["starts_at"]),
                        datetime.fromisoformat(i["ends_at"]),
                        float(i["deficit_wh"]),
                    )
                    for i in raw["accepted_deficits"]
                ),
            )
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise ValueError("saved bridge assessment is invalid") from exc

    def record_retained_bridge_assessment(
        self, *, trigger: DailyBridgeTrigger, snapshot_id: str, assessed_at: datetime,
        deficits: tuple[BridgeEnergyInterval, ...], evaluation_record: EvaluationRecord,
    ) -> None:
        """Persist a selected incumbent's bridge evidence without changing its plan."""
        owner = next((a for a in self.load_daily_assignments()
                      if a.assignment_id == trigger.assignment_id), None)
        if owner is None:
            raise ValueError("retained bridge assessment requires its daily owner")
        trigger.validate(owner, snapshot_id, assessed_at)
        active = self.load_active_daily_main_plan(owner.execution_scope_id)
        record = evaluation_record
        if (active is None or active.plan_id != trigger.active_plan_id
                or (record.snapshot_id, record.created_at) != (snapshot_id, assessed_at)
                or record.winning_candidate_id is None
                or record.winning_candidate_id not in record.evaluated_candidate_ids
                or any(i.candidate_id == record.winning_candidate_id
                       for i in record.invalid_candidates)
                or not deficits or deficits[0].starts_at != assessed_at
                or min((s.starts_at for s in owner.main_segments
                        if s.starts_at > assessed_at), default=None) != trigger.next_starts_at):
            raise ValueError("retained bridge assessment must match current selected ownership")
        DailyBridgeState(owner.assignment_id, active.plan_id, trigger.next_starts_at, deficits)
        payload = self._load_payload()
        state = {
            "plan_id": active.plan_id,
            "next_starts_at": trigger.next_starts_at.isoformat(),
            "accepted_deficits": [
                {"starts_at": i.starts_at.isoformat(), "ends_at": i.ends_at.isoformat(),
                 "deficit_wh": i.deficit_wh} for i in deficits
            ],
            "evaluation_id": record.evaluation_id,
            "snapshot_id": snapshot_id,
            "assessed_at": assessed_at.isoformat(),
            "winning_candidate_id": record.winning_candidate_id,
        }
        states = payload.setdefault("daily_bridge_states", {})
        if states.get(owner.assignment_id) != state:
            states[owner.assignment_id] = state
            self._write(payload)

    def load_daily_pv_comparison(self, assignment_id: str) -> DailyPVComparisonState:
        """Unavailable optional comparison evidence cannot erase the main route."""
        try:
            raw = self._read_payload().get("daily_pv_comparison", {}).get(assignment_id)
            if raw is None:
                return DailyPVComparisonState(assignment_id, None,
                                              unavailable_reason="initial_reference_unavailable")
            basis = DailyPVComparisonBasis.from_payload(raw["basis"])
            if basis.assignment_id != assignment_id:
                raise ValueError("PV reference belongs to another daily assignment")
            assessed = raw["assessed"]
            if not isinstance(assessed, dict) or any(not isinstance(k, str) for k in assessed):
                raise ValueError("PV assessment history is invalid")
            return DailyPVComparisonState(assignment_id, basis, tuple(sorted(assessed)))
        except (ValueError, KeyError, TypeError, AttributeError, OSError) as exc:
            self._record_incident("daily_pv_comparison_unreadable", exc)
            return DailyPVComparisonState(assignment_id, None,
                                          unavailable_reason="initial_reference_unreadable")

    def record_daily_pv_assessment(
        self, *, assignment_id: str, basis_id: str, evidence_id: str, outcome: str,
    ) -> None:
        state = self.load_daily_pv_comparison(assignment_id)
        if state.basis is None or state.basis.basis_id != basis_id:
            raise ValueError("PV assessment requires its saved initial reference")
        if evidence_id in state.assessed_evidence_ids:
            return
        if not evidence_id or not outcome:
            raise ValueError("PV assessment requires explicit evidence and outcome")
        payload = self._load_payload()
        assessed = payload["daily_pv_comparison"][assignment_id]["assessed"]
        assessed[evidence_id] = {"outcome": outcome}
        self._write(payload)

    def load_active_daily_main_plan(self, execution_scope_id: str) -> ExecutionPlan | None:
        """Read the explicit active pointer; never guess from plan timestamps."""
        payload = self._read_payload()
        pointers = payload.get("active_execution_plan_ids", {})
        if not isinstance(pointers, dict):
            raise ValueError("active execution plan pointers must be an object")
        if execution_scope_id in pointers:
            plan_id = pointers[execution_scope_id]
            plan = _registered_execution_plan(payload, plan_id)
            if plan.plan_id != plan_id or plan.execution_scope_id != execution_scope_id:
                raise ValueError("active execution plan identity or scope invalid")
            if plan_id in self.load_completed_route_plan_ids():
                return plan
            owners = self.load_daily_assignments()
            owner = next((a for a in owners if a.route_plan_id == plan_id), None)
            if owner is not None:
                # Keep all original daily lineage validation, including old pointers.
                if payload.get("active_daily_main_assignments", {}).get(execution_scope_id) != (
                    owner.assignment_id
                ) or self.load_daily_main_plan(owner.assignment_id) != plan:
                    raise ValueError("active daily main plan scope or binding invalid")
            else:
                if (not any(b.plan_id == plan_id for b in self.load_market_plan_bindings())
                        and plan_id not in self.load_market_transition_plan_ids()
                        and plan_id not in self.load_reserve_plan_ids()):
                    raise ValueError("active shared execution plan has no market owner")
                seen = {plan_id}
                shared = plan
                while shared.plan_id in payload.get("shared_plan_origins", {}):
                    origin_id = payload["shared_plan_origins"][shared.plan_id]
                    if origin_id in seen:
                        raise ValueError("shared plan origin cycle")
                    seen.add(origin_id)
                    origin = _registered_execution_plan(payload, origin_id)
                    if origin.plan_id != origin_id:
                        raise ValueError("shared plan origin identity mismatch")
                    transition = next((r for r in payload.get(
                        "market_window_transitions", {}).values()
                                       if r["plan_id"] == shared.plan_id), None)
                    if transition is not None:
                        self.load_market_transition_plan_ids()
                    elif shared.plan_id in payload.get("reserve_plan_bindings", {}):
                        self.load_reserve_plan_ids()
                    else:
                        self._retains_shared_charge_plan(origin, shared)
                    shared = origin
                if shared.plan_id in self.load_completed_route_plan_ids():
                    return plan
                owner = next((a for a in owners if a.route_plan_id == shared.plan_id), None)
                if owner is None or self.load_daily_main_plan(owner.assignment_id) != shared:
                    raise ValueError("shared plan must resolve to its original charge plan")
            return plan
        active = payload.get("active_daily_main_assignments", {})
        if not isinstance(active, dict):
            raise ValueError("active daily main assignments must be an object")
        assignment_id = active.get(execution_scope_id)
        if assignment_id is None:
            return None
        if not isinstance(assignment_id, str):
            raise ValueError("active daily main assignment must be an identity")
        legacy_plan = self.load_daily_main_plan(assignment_id)
        if legacy_plan is None or legacy_plan.execution_scope_id != execution_scope_id:
            raise ValueError("active daily main plan scope or binding invalid")
        return legacy_plan

    def recover_historical_main_completion(
        self, *, assignment_id: str, measured_at: datetime, observed_at: datetime,
        soc: float, evidence_id: str,
    ) -> DailyChargeAssignment | None:
        """Recover a real full sample inside a previously admitted main window.

        Historical route validity ends at its successor's admission. No vendor
        execution claim is inferred, and no plan is edited by this transition.
        """
        owner = next((a for a in self.load_daily_assignments()
                      if a.assignment_id == assignment_id), None)
        if owner is None or owner.completed_at is not None:
            return owner
        if (soc != 1.0 or not evidence_id.strip() or measured_at.utcoffset() is None
                or observed_at.utcoffset() is None or measured_at > observed_at):
            return None
        revisions = [owner]
        for row in self._load_payload().get("daily_main_history", {}).values():
            previous = _deserialize_daily(row["assignment"])
            if previous.assignment_id == assignment_id:
                revisions.append(previous)
        revisions.sort(key=lambda a: a.revision)
        for index, revision in enumerate(revisions):
            if revision.revised_at is None or revision.route_plan_id is None:
                continue
            until = (revisions[index + 1].revised_at if index + 1 < len(revisions)
                     else observed_at)
            if until is None or not revision.revised_at <= measured_at <= until:
                continue
            segment = next((s for s in revision.main_segments
                            if s.starts_at <= measured_at <= s.ends_at), None)
            if segment is None:
                continue
            completed = replace(
                owner, completed_at=measured_at, completion_segment_id=segment.segment_id,
                completion_evidence_id=evidence_id,
                historical_completion_segment=segment,
                historical_completion_plan_id=revision.route_plan_id,
            )
            self.save_daily_assignment(completed)
            return completed
        return None

    def observe_daily_main_completion(
        self, *, execution_scope_id: str, plan_id: str, segment_id: str,
        confirmed_since: datetime, observed_at: datetime, measured_at: datetime,
        soc: float, evidence_id: str,
        state_read_at: datetime | None = None,
        state_valid_since: datetime | None = None,
        confirmed_until: datetime | None = None,
    ) -> DailyChargeAssignment | None:
        """Resolve validated execution origin after the runtime confirms the mode.

        A dispatch acknowledgement or old SOC sample alone cannot complete a goal.
        Fresh HA state reads can separately prove full-at-main-start while keeping
        the original sensor timestamp. Runtime guards and main ownership still apply.
        """
        if not confirmed_since <= observed_at or measured_at > observed_at:
            return None
        plan = self.load_active_daily_main_plan(execution_scope_id)
        if plan is None or plan.plan_id != plan_id:
            return None
        segment = next((s for s in plan.segments if s.segment_id == segment_id), None)
        if segment is None or segment.main_assignment_id is None:
            return None
        if observed_at > segment.ends_at and not (
            confirmed_until is not None and confirmed_until.utcoffset() is not None
            and confirmed_since <= measured_at <= min(confirmed_until, segment.ends_at)
            and confirmed_until <= observed_at
        ):
            return None
        owner = next((a for a in self.load_daily_assignments()
                      if a.assignment_id == segment.main_assignment_id), None)
        if owner is None:
            raise ValueError("confirmed main segment has no daily owner")
        origin = segment.retained_execution_origin
        original_segment_id = origin.segment_id if origin is not None else segment_id
        original_main = next((s for s in owner.main_segments
                              if s.segment_id == original_segment_id), None)
        current_full_at_start = (
            original_main is not None and soc == 1.0
            and state_read_at is not None and state_valid_since is not None
            and state_valid_since <= measured_at <= state_read_at <= observed_at
            and state_valid_since <= original_main.starts_at <= state_read_at
            and segment.starts_at <= confirmed_since <= observed_at < segment.ends_at
        )
        if not current_full_at_start and not (
            confirmed_since <= measured_at <= observed_at
            and segment.starts_at <= measured_at <= segment.ends_at
        ):
            return None
        completed = owner.observe_completion(
            measured_at=measured_at, soc=soc, execution_allowed=True,
            plan_id=origin.plan_id if origin is not None else plan_id,
            segment_id=origin.segment_id if origin is not None else segment_id,
            state_read_at=state_read_at if current_full_at_start else None,
            state_valid_since=state_valid_since if current_full_at_start else None,
            evidence_id=(f"confirmed-execution:{plan_id}:{segment_id}:"
                         f"{confirmed_since.isoformat()}:{evidence_id}:"
                         f"measured={measured_at.isoformat()}:"
                         f"state_read={state_read_at}:state_since={state_valid_since}:"
                         f"received={observed_at.isoformat()}:confirmed_until={confirmed_until}"),
        )
        if completed != owner:
            self.save_daily_assignment(completed)
        return completed

    def _validate_retained_main_segments(
        self, plan: ExecutionPlan, window: DailyMainChargeWindow,
    ) -> None:
        expected = {}
        for owner in self.load_daily_assignments():
            if (
                owner.assignment_id == window.assignment_id
                or owner.historical_completion_segment is not None
                or owner.execution_scope_id != plan.execution_scope_id
            ):
                continue
            for main in owner.main_segments:
                if main.ends_at <= plan.valid_from or main.starts_at >= plan.valid_until:
                    continue
                original_plan = self.load_daily_main_plan(owner.assignment_id)
                assert original_plan is not None
                original = next(
                    s for s in original_plan.segments if s.segment_id == main.segment_id
                )
                expected[(original_plan.plan_id, main.segment_id)] = (owner, original)
        declared = {(r.plan_id, r.segment.segment_id): r for r in window.retained_main_segments}
        if set(declared) != set(expected):
            raise ValueError("new horizon must preserve every overlapping daily main segment")
        for key, (owner, original) in expected.items():
            reference = declared[key]
            if reference.assignment_id != owner.assignment_id or reference.segment != original:
                raise ValueError("retained main reference differs from its stored origin")
            origin = RetainedExecutionOrigin(*key)
            remaining = sorted(
                (s for s in plan.segments if s.retained_execution_origin == origin),
                key=lambda s: s.starts_at,
            )
            cursor = max(plan.valid_from, original.starts_at)
            end = min(plan.valid_until, original.ends_at)
            for segment in remaining:
                if segment.main_assignment_id != owner.assignment_id or segment.starts_at != cursor:
                    raise ValueError("retained main execution has changed ownership or a gap")
                if segment.ends_at > end or any(
                    getattr(segment, field) != getattr(original, field) for field in (
                        "primitive", "capability_id", "requested_power_w", "soc_constraint",
                        "charge_source_policy", "energy_profile_id",
                    )
                ):
                    raise ValueError("retained main execution changed without an explicit revision")
                cursor = segment.ends_at
            if cursor != end:
                raise ValueError("new horizon omits remaining main execution")
        for segment in plan.segments:
            actual_origin = segment.retained_execution_origin
            if actual_origin is None and segment.main_assignment_id not in (
                None, window.assignment_id,
            ):
                raise ValueError("other main ownership requires a verified execution origin")
            if actual_origin is not None and (
                actual_origin.plan_id, actual_origin.segment_id
            ) not in expected:
                raise ValueError("execution refers to an unverified retained main origin")

    def load_daily_main_plan(self, assignment_id: str) -> ExecutionPlan | None:
        """Recover the exact main route, without selecting or admitting execution.

        A bound assignment without its plan is an explicit recovery error, not
        permission to replace the route. Older identity-only records are kept.
        """
        assignments = self.load_daily_assignments()
        assignment = next((a for a in assignments if a.assignment_id == assignment_id), None)
        if assignment is None:
            raise ValueError("daily assignment does not exist")
        try:
            records = self._read_payload().get("daily_execution_plans", {})
            if not isinstance(records, dict):
                raise ValueError("daily execution plans must be an object")
            raw = records.get(assignment_id)
            if assignment.route_plan_id is None:
                if raw is not None:
                    raise ValueError("unbound daily assignment has an execution plan")
                return None
            if raw is None:
                raise ValueError("bound daily assignment has no stored execution plan")
            plan = _deserialize_execution_plan(raw)
            if (plan.plan_id, plan.execution_scope_id, plan.evaluation_id, plan.created_at) != (
                assignment.route_plan_id, assignment.execution_scope_id,
                assignment.revision_evidence_id, assignment.revised_at,
            ):
                raise ValueError("stored execution plan does not match daily ownership")
            segments = {s.segment_id: s for s in plan.segments}
            for main in assignment.main_segments:
                segment = segments.get(main.segment_id)
                if segment is None or (segment.starts_at, segment.ends_at) != (
                    main.starts_at, main.ends_at,
                ):
                    raise ValueError("stored execution plan does not preserve main segments")
                if segment.main_assignment_id not in (None, assignment_id):
                    raise ValueError("stored main segment belongs to another assignment")
                if segment.retained_execution_origin is not None:
                    raise ValueError("stored own main segment cannot claim a retained origin")
            for segment in plan.segments:
                origin = segment.retained_execution_origin
                if origin is None:
                    continue
                owner = next((a for a in assignments
                              if a.assignment_id == segment.main_assignment_id), None)
                if owner is None:
                    raise ValueError("stored retained main origin no longer matches its owner")
                if owner.route_plan_id == origin.plan_id:
                    original_plan = _deserialize_execution_plan(records[owner.assignment_id])
                else:
                    historical = self._read_payload().get("daily_main_history", {}).get(
                        origin.plan_id,
                    )
                    if historical is None:
                        raise ValueError("stored retained main origin has no historical revision")
                    historical_owner = _deserialize_daily(historical["assignment"])
                    original_plan = _deserialize_execution_plan(historical["plan"])
                    if (historical_owner.assignment_id != owner.assignment_id
                        or historical_owner.route_plan_id != origin.plan_id
                        or original_plan.evaluation_id != historical_owner.revision_evidence_id
                        or original_plan.created_at != historical_owner.revised_at):
                        raise ValueError("historical main revision lineage mismatch")
                    owner = historical_owner
                if original_plan.plan_id != origin.plan_id or (
                    original_plan.execution_scope_id != plan.execution_scope_id
                ):
                    raise ValueError("stored retained plan identity or scope does not match")
                original = next((s for s in original_plan.segments
                                 if s.segment_id == origin.segment_id), None)
                if original is None or not any(
                    s.segment_id == origin.segment_id for s in owner.main_segments
                ):
                    raise ValueError("stored retained origin is not an owned main segment")
                if not (
                    original.starts_at <= segment.starts_at < segment.ends_at <= original.ends_at
                ):
                    raise ValueError("stored retained main interval exceeds its original bounds")
                if any(getattr(segment, field) != getattr(original, field) for field in (
                    "primitive", "capability_id", "requested_power_w", "soc_constraint",
                    "charge_source_policy", "energy_profile_id",
                )):
                    raise ValueError("stored retained main action differs from its original")
            return plan
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            self._record_incident("daily_main_plan_unreadable", exc)
            raise ValueError(
                "daily main plan unreadable; refusing to invent a replacement"
            ) from exc

    def clear(self, execution_scope_id: str) -> None:
        payload = self._load_payload()
        if payload["commitments"].pop(execution_scope_id, None) is not None:
            self._write(payload)

    def clear_all(self) -> tuple[ActivePlanCommitment, ...]:
        """Atomically remove all commitments and return the removed records."""

        payload = self._load_payload()
        removed = tuple(
            _deserialize(item)
            for item in payload["commitments"].values()
        )
        if removed:
            payload["commitments"] = {}
            self._write(payload)
        return removed

    def daily_recalculation_status(self) -> dict[str, Any]:
        record = self._read_payload().get("daily_recalculation")
        if record is None:
            return {"status": "idle"}
        if not isinstance(record, dict) or record.get("status") not in {
            "pending", "completed", "failed", "not_applicable",
        } or not isinstance(record.get("results"), dict):
            raise ValueError("daily recalculation state is unreadable")
        return deepcopy(cast(dict[str, Any], record))

    def load_daily_recalculation_request(self) -> DailyPlanRecalculationRequest | None:
        record = self.daily_recalculation_status()
        if record["status"] != "pending" or record.get("mode") == "recovery_reset":
            return None
        try:
            if not isinstance(record["pending_assignment_ids"], list):
                raise ValueError("remaining daily owners must be a list")
            return DailyPlanRecalculationRequest(
                request_id=record["request_id"],
                requested_at=datetime.fromisoformat(record["requested_at"]),
                assignment_ids=tuple(record["pending_assignment_ids"]),
                route_choice_token=record.get("route_choice_token"),
            )
        except (KeyError, TypeError, AttributeError, ValueError) as exc:
            raise ValueError("saved recalculation request is invalid") from exc

    def request_daily_recalculation(
        self, *, request_id: str, requested_at: datetime,
    ) -> dict[str, Any]:
        """Persist user intent; do not erase a goal or release an execution plan."""
        if not request_id.strip() or requested_at.utcoffset() is None:
            raise ValueError("recalculation requires explicit identity and aware time")
        existing = self.daily_recalculation_status()
        if existing.get("request_id") == request_id or existing["status"] == "pending":
            return existing
        archived = self._load_payload().get("daily_recalculation_history", {}).get(request_id)
        if archived is not None:
            return cast(dict[str, Any], archived)
        owners = tuple(sorted((a for a in self.load_daily_assignments()
                               if a.completed_at is None and a.route_plan_id is not None
                               and a.ends_at > requested_at),
                              key=lambda a: (a.delivery_date, a.execution_scope_id)))
        # Validate the real current owners before acknowledging the request.
        for owner in owners:
            self.load_daily_main_plan(owner.assignment_id)
            if self.load_active_daily_main_plan(owner.execution_scope_id) is None:
                raise ValueError("recalculation requires a current execution plan")
        record: dict[str, Any] = {
            "request_id": request_id, "requested_at": requested_at.isoformat(),
            "status": "pending" if owners else "not_applicable",
            "pending_assignment_ids": [a.assignment_id for a in owners],
            "results": {}, "history_preserved": True,
        }
        payload = self._load_payload()
        if existing.get("request_id"):
            payload.setdefault("daily_recalculation_history", {})[existing["request_id"]] = existing
        payload["daily_recalculation"] = record
        self._write(payload)
        return record

    def request_planning_recovery(
        self, *, request_id: str, requested_at: datetime,
    ) -> dict[str, Any]:
        """Explicitly release planner obligations, preserving their full audit history."""
        if not request_id.strip() or requested_at.utcoffset() is None:
            raise ValueError("recovery reset requires identity and aware time")
        payload = self._load_payload()
        history = payload.setdefault("planning_recovery_history", {})
        if request_id in history:
            return self.daily_recalculation_status()
        assignments = self.load_daily_assignments()
        history[request_id] = {
            "requested_at": requested_at.isoformat(),
            "previous_state": {k: v for k, v in payload.items()
                               if k != "planning_recovery_history"},
        }
        for key in (
            "commitments", "active_daily_main_assignments", "active_execution_plan_ids",
            "daily_execution_plans", "daily_bridge_states", "daily_pv_comparison",
            "daily_main_revision_triggers", "market_daily_assignments",
            "market_execution_progress", "market_plan_bindings", "market_plan_revisions",
            "market_window_transitions", "shared_plan_origins", "supplemental_assignments",
            "reserve_plan_bindings",
        ):
            payload[key] = {}
        payload["daily_assignments"] = {
            a.assignment_id: _serialize_daily(a if a.completed_at is not None else replace(
                a, route_plan_id=None, main_segments=(), revision=0, revised_at=None,
                revision_reason=None, revision_evidence_id=None,
            )) for a in assignments
        }
        # Completed owners retain their route for truthful historical completion.
        previous = history[request_id]["previous_state"]
        payload["daily_execution_plans"] = {
            a.assignment_id: previous.get("daily_execution_plans", {})[a.assignment_id]
            for a in assignments if a.completed_at is not None
            and a.assignment_id in previous.get("daily_execution_plans", {})
        }
        payload["daily_recalculation"] = {
            "request_id": request_id, "requested_at": requested_at.isoformat(),
            "mode": "recovery_reset", "status": "pending",
            "pending_assignment_ids": [], "results": {}, "history_preserved": True,
        }
        self._write(payload)
        return self.daily_recalculation_status()

    def deferred_recovery_assignment_ids(self) -> frozenset[str]:
        return frozenset(self._read_payload().get("recovery_unreachable_assignments", {}))

    def defer_unreachable_recovery_goal(
        self, *, assignment_id: str, snapshot_id: str, assessed_at: datetime,
    ) -> None:
        """Record a proven unreachable current day without fabricating completion."""
        payload = self._load_payload()
        record = payload.get("daily_recalculation", {})
        owner = next(a for a in self.load_daily_assignments() if a.assignment_id == assignment_id)
        if (record.get("mode") != "recovery_reset" or record.get("status") != "pending"
                or owner.completed_at is not None
                or not owner.starts_at <= assessed_at < owner.ends_at):
            raise ValueError("only an explicit recovery can defer the current unreachable day")
        payload.setdefault("recovery_unreachable_assignments", {})[assignment_id] = {
            "request_id": record["request_id"], "snapshot_id": snapshot_id,
            "assessed_at": assessed_at.isoformat(),
            "reason": "insufficient_remaining_charge_capacity", "completed": False,
        }
        self._write(payload)

    @staticmethod
    def _finish_daily_recalculation(
        payload: dict[str, Any], *, request_id: str, assignment_id: str,
        status: str, reason: str, plan_id: str | None, snapshot_id: str,
    ) -> None:
        record = payload.get("daily_recalculation", {})
        if record.get("request_id") != request_id or (
            assignment_id not in record.get("pending_assignment_ids", ())
        ) or status not in {"replanned", "retained", "failed"}:
            raise ValueError("recalculation result must match a pending daily request")
        record["results"][assignment_id] = {
            "status": status, "reason": reason, "plan_id": plan_id,
            "snapshot_id": snapshot_id,
        }
        record["pending_assignment_ids"].remove(assignment_id)
        if not record["pending_assignment_ids"]:
            record["status"] = "failed" if any(
                item["status"] == "failed" for item in record["results"].values()
            ) else "completed"

    def finish_daily_recalculation(
        self, *, request_id: str, assignment_id: str, status: str,
        reason: str, plan_id: str | None, snapshot_id: str,
    ) -> None:
        payload = self._load_payload()
        self._finish_daily_recalculation(
            payload, request_id=request_id, assignment_id=assignment_id,
            status=status, reason=reason, plan_id=plan_id, snapshot_id=snapshot_id,
        )
        self._write(payload)

    def record_manual_reset(
        self,
        *,
        reset_id: str,
        removed: tuple[ActivePlanCommitment, ...],
    ) -> None:
        if not reset_id.strip():
            raise ValueError("reset_id must be explicit")
        self._record_incident(
            "manual_planning_reset_requested",
            ValueError(
                json.dumps(
                    {
                        "reset_id": reset_id,
                        "removed_plan_ids": [item.plan_id for item in removed],
                        "removed_scope_ids": [
                            item.execution_scope_id for item in removed
                        ],
                    },
                    sort_keys=True,
                    separators=(",", ":"),
                )
            ),
        )

    def record_recovery_rejection(self, reason: str) -> None:
        if not reason.strip():
            raise ValueError("recovery rejection reason must be explicit")
        self._record_incident(
            "commitment_recovery_rejected",
            ValueError(reason),
        )

    def load_market_progress(self, assignment_id: str) -> MarketExecutionProgress | None:
        raw = self._read_payload().get("market_execution_progress", {}).get(assignment_id)
        if raw is None:
            return None
        try:
            values = dict(raw)
            for field in ("started_at", "stop_requested_at", "stopped_at"):
                values[field] = datetime.fromisoformat(values[field]) if values.get(field) else None
            progress = MarketExecutionProgress(**values)
            if progress.assignment_id != assignment_id:
                raise ValueError("market progress identity differs")
            return progress
        except (ValueError, TypeError, KeyError) as exc:
            raise ValueError("stored market execution progress is invalid") from exc

    def save_market_progress(self, progress: MarketExecutionProgress) -> None:
        assignment = next(
            (
                a
                for a in self.load_market_daily_assignments()
                if a.assignment_id == progress.assignment_id
            ),
            None,
        )
        if assignment is None:
            raise ValueError("market progress requires its daily assignment")
        previous = self.load_market_progress(progress.assignment_id)
        if progress == previous and not (
            assignment.status == "pending" and progress.started_at is None
            and progress.stop_requested_at is not None
        ):
            return
        if assignment.status != "pending":
            raise ValueError("closed market execution cannot be overwritten")
        if previous is not None and (
            previous.started_at is not None
            and progress.started_at != previous.started_at
            or previous.stop_requested_at is not None
            and progress.stop_requested_at != previous.stop_requested_at
            or previous.stopped_at is not None
            and progress.stopped_at != previous.stopped_at
        ):
            raise ValueError("market execution cannot forget its start or stop")
        payload = self._load_payload()
        values = asdict(progress)
        for field in ("started_at", "stop_requested_at", "stopped_at"):
            value = getattr(progress, field)
            values[field] = value.isoformat() if value is not None else None
        payload.setdefault("market_execution_progress", {})[progress.assignment_id] = values
        if progress.started_at is None and progress.stop_requested_at is not None:
            assignment = assignment.close(
                status="skipped",
                at=progress.stop_requested_at,
                evidence_id=f"market-skipped:{progress.reason}",
            )
        elif progress.stopped_at is not None and (
            progress.measured_export_wh is not None or progress.measurement_unavailable
        ):
            assert progress.started_at is not None
            binding = next(
                b
                for b in self.load_market_plan_bindings()
                if b.assignment_id == progress.assignment_id
            )
            assignment = assignment.close(
                status="completed"
                if progress.measured_export_wh is not None
                and progress.measured_export_wh >= binding.approved_export_wh
                else "stopped",
                at=progress.stopped_at,
                measured_export_wh=progress.measured_export_wh,
                evidence_id=f"market-execution-ended:{progress.started_at.isoformat()}:{progress.stopped_at.isoformat()}:{progress.reason}:measurement_unavailable={progress.measurement_unavailable}",
            )
        payload["market_daily_assignments"][assignment.assignment_id] = (
            self._market_assignment_payload(assignment)
        )
        self._write(payload)

    def load_market_plan_bindings(self) -> tuple[MarketPlanBinding, ...]:
        payload = self._read_payload()
        records = payload.get("market_plan_bindings", {})
        if not isinstance(records, dict):
            raise ValueError("market plan bindings must be an object")
        assignments = {a.assignment_id: a for a in self.load_market_daily_assignments()}
        result = []
        for key, raw in records.items():
            try:
                data = dict(raw)
                data["segment_ids"] = tuple(data["segment_ids"])
                data["segment_export_wh"] = tuple(data["segment_export_wh"])
                data["original_segment_ids"] = tuple(data.get("original_segment_ids", ()))
                binding = MarketPlanBinding(**data)
                assignment = assignments[key]
                plan = _deserialize_execution_plan(payload["execution_plans"][binding.plan_id])
                if binding.assignment_id != key:
                    raise ValueError("market binding identity mismatch")
                self._validate_market_binding(binding, assignment, plan)
                if binding.original_plan_id is not None:
                    original = _registered_execution_plan(payload, binding.original_plan_id)
                    original_parts = tuple(
                        s for s in original.segments if s.segment_id in binding.original_segment_ids
                    )
                    if (
                        original.execution_scope_id != binding.execution_scope_id
                        or tuple(s.segment_id for s in original_parts)
                        != binding.original_segment_ids
                        or any(s.purpose != binding.assignment_id for s in original_parts)
                    ):
                        raise ValueError("original market execution lineage is invalid")
            except (KeyError, TypeError, ValueError, AttributeError) as exc:
                raise ValueError("invalid stored market plan binding") from exc
            result.append(binding)
        self._validate_market_revision_history(payload, assignments, tuple(result))
        return tuple(sorted(result, key=lambda b: b.assignment_id))

    def _validate_market_revision_history(
        self, payload: dict[str, Any], assignments: dict[str, MarketDailyAssignment],
        bindings: tuple[MarketPlanBinding, ...],
    ) -> None:
        """Restart checks selected lineage and volume, never repeats economic selection."""
        history = payload.get("market_plan_revisions", {})
        latest: dict[str, tuple[datetime, MarketPlanBinding]] = {}

        def binding_from(raw: dict[str, Any]) -> MarketPlanBinding:
            values = dict(raw)
            for field in ("segment_ids", "segment_export_wh", "original_segment_ids"):
                values[field] = tuple(values.get(field, ()))
            return MarketPlanBinding(**values)

        try:
            if not isinstance(history, dict):
                raise ValueError("market revision history must be an object")
            for plan_id, records in history.items():
                plan = _registered_execution_plan(payload, plan_id)
                seen = set()
                if not records:
                    raise ValueError("market revision history cannot omit selected evidence")
                for record in records:
                    evidence = record["evidence"]
                    evaluation = evidence["evaluation_record"]
                    old = binding_from(evidence["previous_binding"])
                    if old.assignment_id in seen:
                        raise ValueError("market revision history duplicates assignment ownership")
                    seen.add(old.assignment_id)
                    assignment = assignments[old.assignment_id]
                    self._validate_market_binding(
                        old, assignment, _registered_execution_plan(payload, old.plan_id),
                    )
                    if (evaluation["evaluation_id"], evaluation["snapshot_id"],
                        evaluation["strategy_version"], evaluation["winning_candidate_id"],
                        evaluation["created_at"], evidence["winning_energy_path_id"]) != (
                            plan.evaluation_id, plan.snapshot_id, plan.strategy_version,
                            plan.winning_candidate_id, plan.created_at.isoformat(),
                            plan.winning_energy_path_id,
                    ) or (plan.winning_candidate_id not in evaluation["evaluated_candidate_ids"]
                          or any(i["candidate_id"] == plan.winning_candidate_id
                                 for i in evaluation["invalid_candidates"])):
                        raise ValueError("stored market revision differs from selected plan")
                    if any(not isfinite(record[f]) or record[f] < 0 for f in (
                        "elapsed_planned_export_wh", "cancelled_export_wh", "remaining_export_wh",
                    )) or abs(record["elapsed_planned_export_wh"]
                           + record["cancelled_export_wh"] + record["remaining_export_wh"]
                           - old.expected_export_wh) > 1e-6:
                        raise ValueError("stored market revision volume is inconsistent")
                    raw_bound = evidence["new_binding"]
                    if raw_bound is None:
                        if any(s.purpose == old.assignment_id for s in plan.segments):
                            raise ValueError("removed market revision still has execution")
                        progress = payload.get("market_execution_progress", {}).get(
                            old.assignment_id, {},
                        )
                        if not progress.get("stop_requested_at"):
                            raise ValueError("removed market revision requires stop evidence")
                    else:
                        bound = binding_from(raw_bound)
                        self._validate_market_binding(bound, assignment, plan)
                        if (bound.expected_export_wh != old.expected_export_wh
                                or bound.cancelled_export_wh < old.cancelled_export_wh
                                or bound.elapsed_planned_export_wh < old.elapsed_planned_export_wh
                                or abs(bound.cancelled_export_wh
                                       - record["cancelled_export_wh"]) > 1e-6
                                or abs(bound.elapsed_planned_export_wh
                                       - record["elapsed_planned_export_wh"]) > 1e-6):
                            raise ValueError("stored market revision replenishes its allocation")
                        known = latest.get(bound.assignment_id)
                        if known is None or plan.created_at >= known[0]:
                            latest[bound.assignment_id] = (plan.created_at, bound)
            for binding in bindings:
                transition = payload.get("market_window_transitions", {}).get(binding.assignment_id)
                if transition is not None:
                    if binding.expected_export_wh > transition["maximum_export_wh"] + 1e-6:
                        raise ValueError("transition cannot replenish released export")
                    boundary = datetime.fromisoformat(transition["created_at"])
                    prior = latest.get(binding.assignment_id)
                    if prior is not None and prior[0] <= boundary:
                        latest.pop(binding.assignment_id)
                previous = latest.get(binding.assignment_id)
                if previous is None:
                    if binding.cancelled_export_wh:
                        raise ValueError("cancelled market volume requires revision history")
                elif binding.cancelled_export_wh != previous[1].cancelled_export_wh or (
                    binding.plan_id == previous[1].plan_id and binding != previous[1]
                ):
                    raise ValueError("current market binding differs from revision history")
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise ValueError("invalid stored market revision history") from exc

    def load_market_bound_plan(self, assignment_id: str) -> ExecutionPlan:
        binding = next(
            b for b in self.load_market_plan_bindings() if b.assignment_id == assignment_id
        )
        return _registered_execution_plan(self._read_payload(), binding.plan_id)

    def load_market_original_plan(self, binding: MarketPlanBinding) -> ExecutionPlan:
        return _registered_execution_plan(
            self._read_payload(), binding.original_plan_id or binding.plan_id
        )

    @staticmethod
    def _validate_market_binding(
        binding: MarketPlanBinding, assignment: MarketDailyAssignment, plan: ExecutionPlan,
    ) -> None:
        parts = tuple(s for s in plan.segments if s.segment_id in binding.segment_ids)
        if (
            (binding.execution_scope_id, binding.plan_id, binding.snapshot_id)
            != (plan.execution_scope_id, plan.plan_id, plan.snapshot_id)
            or assignment.execution_scope_id != plan.execution_scope_id
            or binding.assignment_id != assignment.assignment_id
            or tuple(s.segment_id for s in parts) != binding.segment_ids
            or tuple(s.segment_id for s in plan.segments if s.purpose == binding.assignment_id)
            != binding.segment_ids
            or binding.expected_export_wh > assignment.battery_energy_wh + 1e-6
            or any(
                s.primitive is not ExecutionPrimitive.DISCHARGE_AT_POWER
                or s.purpose != assignment.assignment_id
                or s.main_assignment_id is not None
                or s.requested_power_w is None or s.requested_power_w <= 0
                or not assignment.starts_at <= s.starts_at < s.ends_at <= assignment.ends_at
                for s in parts
            )
            or any(a.ends_at != b.starts_at for a, b in zip(parts, parts[1:], strict=False))
            or any(energy > (s.requested_power_w or 0)
                   * (s.ends_at - s.starts_at).total_seconds() / 3600 + 1e-6
                   for s, energy in zip(parts, binding.segment_export_wh, strict=False))
        ):
            raise ValueError("market execution ownership or window invalid")

    @staticmethod
    def _retains_shared_charge_plan(previous: ExecutionPlan, proposed: ExecutionPlan) -> None:
        """A market-only publication cannot revise any existing charge instruction."""
        if (previous.execution_scope_id != proposed.execution_scope_id
                or previous.valid_from != proposed.valid_from
                or previous.valid_until != proposed.valid_until):
            raise ValueError("shared market publication must retain the existing horizon")
        cursor = proposed.valid_from
        for part in proposed.segments:
            if part.starts_at != cursor:
                raise ValueError("shared execution plan must have continuous coverage")
            cursor = part.ends_at
            old = next((s for s in previous.segments
                        if s.starts_at <= part.starts_at < part.ends_at <= s.ends_at), None)
            if old is None:
                raise ValueError("shared segment must preserve existing interval boundaries")
            market = part.primitive is ExecutionPrimitive.DISCHARGE_AT_POWER
            protected = old.main_assignment_id is not None or old.purpose.startswith(
                ("supplemental:", "reserve:")
            ) or old.primitive in {
                ExecutionPrimitive.CHARGE_AT_POWER, ExecutionPrimitive.DISCHARGE_AT_POWER,
            }
            if not market or protected:
                if any(getattr(part, f) != getattr(old, f) for f in (
                    "primitive", "capability_id", "requested_power_w", "soc_constraint",
                    "charge_source_policy", "energy_profile_id", "main_assignment_id", "purpose",
                )):
                    raise ValueError("market publication cannot change retained instructions")
                origin = old.retained_execution_origin
                if old.main_assignment_id is not None:
                    origin = origin or RetainedExecutionOrigin(previous.plan_id, old.segment_id)
                if part.retained_execution_origin != origin:
                    raise ValueError("shared main segment must retain original completion lineage")
            elif part.main_assignment_id is not None:
                raise ValueError("market export cannot own a charge goal")
        if cursor != proposed.valid_until:
            raise ValueError("shared execution plan omits remaining execution")

    @staticmethod
    def _market_revision_evidence(revision: MarketPlanRevision) -> dict[str, Any]:
        record = asdict(revision)
        record["evaluation_record"]["created_at"] = (
            revision.evaluation_record.created_at.isoformat()
        )
        # Persisted tuples are JSON arrays; normalize before idempotence comparisons.
        return cast(dict[str, Any], json.loads(json.dumps(record)))

    def _apply_market_revisions(
        self, payload: dict[str, Any], plan: ExecutionPlan,
        revisions: tuple[MarketPlanRevision, ...],
    ) -> None:
        if not revisions:
            return
        ids = [r.previous_binding.assignment_id for r in revisions]
        if len(ids) != len(set(ids)):
            raise ValueError("one selected revision per market assignment is required")
        active = self.load_active_daily_main_plan(plan.execution_scope_id)
        bindings = {b.assignment_id: b for b in self.load_market_plan_bindings()}
        assignments = {a.assignment_id: a for a in self.load_market_daily_assignments()}
        history = payload.setdefault("market_plan_revisions", {})
        if plan.plan_id in history or plan.plan_id in payload.get("execution_plans", {}):
            raise ValueError("market revision history is immutable")
        records = []
        for revision in revisions:
            revision.validate_plan(plan)
            old = revision.previous_binding
            assignment = assignments.get(old.assignment_id)
            progress = self.load_market_progress(old.assignment_id)
            if (active is None or active.plan_id != revision.previous_active_plan_id
                    or bindings.get(old.assignment_id) != old
                    or assignment is None or assignment.status != "pending"
                    or (progress is not None and progress.stop_requested_at is not None)):
                raise ValueError("market revision requires current pending ownership")
            old_plan = _registered_execution_plan(payload, old.plan_id)
            parts = tuple(s for s in old_plan.segments if s.segment_id in old.segment_ids)
            if parts[-1].ends_at <= plan.created_at:
                raise ValueError("market revision requires remaining execution")
            available = sum(
                amount * max(0.0, (s.ends_at - max(s.starts_at, plan.created_at)).total_seconds())
                / (s.ends_at - s.starts_at).total_seconds()
                for s, amount in zip(parts, old.segment_export_wh, strict=True)
            )
            elapsed = max(0.0, old.expected_export_wh - old.cancelled_export_wh - available)
            bound = revision.new_binding
            if bound is not None:
                self._validate_market_binding(bound, assignment, plan)
                retained = tuple(s for s in plan.segments if s.segment_id in bound.segment_ids)
                if (bound.original_plan_id != (old.original_plan_id or old.plan_id)
                        or bound.original_segment_ids
                        != (old.original_segment_ids or old.segment_ids)
                        or abs(bound.elapsed_planned_export_wh - elapsed) > 1e-6
                        or sum(bound.segment_export_wh) > available + 1e-6
                        or any(s.starts_at < plan.created_at for s in retained)
                        or (progress is not None and progress.started_at is not None
                            and retained[0].starts_at != max(parts[0].starts_at, plan.created_at))):
                    raise ValueError("market revision must preserve elapsed and remaining volume")
                for segment, amount in zip(retained, bound.segment_export_wh, strict=True):
                    source = next((p for p in parts if p.starts_at <= segment.starts_at
                                   < segment.ends_at <= p.ends_at), None)
                    if source is None or any(getattr(segment, f) != getattr(source, f) for f in (
                        "primitive", "capability_id", "requested_power_w", "soc_constraint",
                        "energy_profile_id", "charge_source_policy",
                    )):
                        raise ValueError("market revision can only retain or shorten export")
                    limit = old.segment_export_wh[old.segment_ids.index(source.segment_id)] * (
                        (segment.ends_at - segment.starts_at).total_seconds()
                        / (source.ends_at - source.starts_at).total_seconds()
                    )
                    if amount > limit + 1e-6:
                        raise ValueError("market revision cannot replenish a segment export target")
                cancelled = bound.cancelled_export_wh
                payload["market_plan_bindings"][old.assignment_id] = asdict(bound)
            else:
                if any(s.purpose == old.assignment_id for s in plan.segments):
                    raise ValueError("removed market revision cannot retain execution segments")
                cancelled = old.cancelled_export_wh + available
                previous_progress = progress or MarketExecutionProgress(old.assignment_id)
                stopped = replace(previous_progress, stop_requested_at=plan.created_at,
                                  reason=revision.reason)
                values = asdict(stopped)
                for field in ("started_at", "stop_requested_at", "stopped_at"):
                    value = getattr(stopped, field)
                    values[field] = value.isoformat() if value is not None else None
                payload.setdefault("market_execution_progress", {})[old.assignment_id] = values
                if stopped.started_at is None and plan.created_at < parts[0].starts_at:
                    assignment = assignment.close(
                        status="skipped", at=plan.created_at,
                        evidence_id=f"market-revision:{plan.evaluation_id}:{old.assignment_id}",
                    )
                    payload["market_daily_assignments"][old.assignment_id] = (
                        self._market_assignment_payload(assignment)
                    )
                # The old binding remains available to the existing measurement/stop
                # observer. It is no longer attached to the newly active plan.
            records.append({
                "evidence": self._market_revision_evidence(revision),
                "elapsed_planned_export_wh": elapsed,
                "cancelled_export_wh": cancelled,
                "remaining_export_wh": sum(bound.segment_export_wh) if bound else 0.0,
                "previous_progress": None if progress is None else {
                    **asdict(progress),
                    **{f: getattr(progress, f).isoformat() if getattr(progress, f) else None
                       for f in ("started_at", "stop_requested_at", "stopped_at")},
                },
            })
        history[plan.plan_id] = records

    def _preserve_market_bindings(
        self, payload: dict[str, Any], plan: ExecutionPlan,
        *, revised_ids: frozenset[str] = frozenset(),
    ) -> None:
        previous = self.load_active_daily_main_plan(plan.execution_scope_id)
        if previous is not None:
            self._retains_reserve_instructions(previous, plan)
        assignments = {a.assignment_id: a for a in self.load_market_daily_assignments()}
        for old in self.load_market_plan_bindings():
            if (old.execution_scope_id != plan.execution_scope_id
                    or old.assignment_id in revised_ids):
                continue
            original = _deserialize_execution_plan(payload["execution_plans"][old.plan_id])
            parts = tuple(s for s in original.segments if s.segment_id in old.segment_ids)
            progress = self.load_market_progress(old.assignment_id)
            if (
                (progress is not None and progress.stop_requested_at is not None)
                or (assignments[old.assignment_id].status != "pending")
                or (parts[-1].ends_at <= plan.created_at)
            ):
                continue
            retained = tuple(s for s in plan.segments if s.purpose == old.assignment_id)
            fields = (
                "primitive",
                "capability_id",
                "requested_power_w",
                "soc_constraint",
                "energy_profile_id",
                "charge_source_policy",
            )
            energy = []
            cursor = max(parts[0].starts_at, plan.valid_from)
            for segment in retained:
                source = next(
                    (
                        p
                        for p in parts
                        if p.starts_at <= segment.starts_at < segment.ends_at <= p.ends_at
                    ),
                    None,
                )
                if (
                    source is None
                    or segment.starts_at != cursor
                    or any(getattr(segment, f) != getattr(source, f) for f in fields)
                ):
                    raise ValueError("pending market window cannot be removed or relocated")
                amount = old.segment_export_wh[old.segment_ids.index(source.segment_id)]
                energy.append(
                    amount
                    * (segment.ends_at - segment.starts_at).total_seconds()
                    / (source.ends_at - source.starts_at).total_seconds()
                )
                cursor = segment.ends_at
            if not retained or cursor != parts[-1].ends_at:
                raise ValueError("pending market window cannot be removed or relocated")
            elapsed_export_wh = old.expected_export_wh - old.cancelled_export_wh - sum(energy)
            # Match the binding energy-balance tolerance; do not hide real over-allocation.
            if -1e-6 <= elapsed_export_wh < 0:
                elapsed_export_wh = 0.0
            bound = replace(
                old,
                plan_id=plan.plan_id,
                snapshot_id=plan.snapshot_id,
                segment_ids=tuple(s.segment_id for s in retained),
                segment_export_wh=tuple(energy),
                elapsed_planned_export_wh=elapsed_export_wh,
                original_plan_id=old.original_plan_id or old.plan_id,
                original_segment_ids=old.original_segment_ids or old.segment_ids,
            )
            self._validate_market_binding(bound, assignments[old.assignment_id], plan)
            payload["market_plan_bindings"][old.assignment_id] = asdict(bound)
            payload.setdefault("execution_plans", {})[plan.plan_id] = (
                _serialize_execution_plan(plan)
            )

    @staticmethod
    def _retains_transition_charge_plan(
        previous: ExecutionPlan, plan: ExecutionPlan, segment_ids: tuple[str, ...],
    ) -> None:
        if (plan.valid_from, plan.valid_until) != (previous.valid_from, previous.valid_until):
            raise ValueError("market transition must retain the complete horizon")
        if len(plan.segments) != len(previous.segments):
            raise ValueError("market transition must preserve segment boundaries")
        for old, new in zip(previous.segments, plan.segments, strict=True):
            if (old.starts_at, old.ends_at) != (new.starts_at, new.ends_at):
                raise ValueError("market transition cannot move an interval")
            release = old.segment_id in segment_ids
            if release:
                if (new.primitive is not ExecutionPrimitive.BALANCE_DISCHARGE_ONLY
                        or new.requested_power_w is not None or new.main_assignment_id is not None
                        or new.purpose != "household-support"):
                    raise ValueError("market transition must remove the exact export instruction")
            elif any(getattr(old, f) != getattr(new, f) for f in (
                "primitive", "requested_power_w", "main_assignment_id", "purpose",
                "charge_source_policy", "energy_profile_id", "soc_constraint", "capability_id",
            )):
                raise ValueError("market transition cannot change charging or other execution")
            expected_origin = old.retained_execution_origin or (
                RetainedExecutionOrigin(previous.plan_id, old.segment_id)
                if old.main_assignment_id else None)
            if new.retained_execution_origin != expected_origin:
                raise ValueError("market transition must retain completion lineage")


    @staticmethod
    def _retains_reserve_instructions(previous: ExecutionPlan, proposed: ExecutionPlan) -> None:
        """A forecast reservation expiring never cancels a committed reserve action."""
        fields = ("primitive", "capability_id", "requested_power_w", "soc_constraint",
                  "charge_source_policy", "energy_profile_id", "main_assignment_id", "purpose",
                  "retained_execution_origin")
        for old in previous.segments:
            if not old.purpose.startswith("reserve:") or old.ends_at <= proposed.created_at:
                continue
            start = max(old.starts_at, proposed.created_at)
            cursor = start
            parts = tuple(p for p in proposed.segments
                          if p.starts_at < old.ends_at and start < p.ends_at)
            for part in parts:
                if (part.starts_at > cursor
                        or any(getattr(part, f) != getattr(old, f) for f in fields)):
                    raise ValueError("committed reserve instructions must remain unchanged")
                cursor = min(old.ends_at, part.ends_at)
            if cursor != old.ends_at:
                raise ValueError(
                    "committed reserve instructions require complete retained coverage"
                )

    @staticmethod
    def _retains_reserve_plan(previous: ExecutionPlan, proposed: ExecutionPlan) -> None:
        """Reserve additions never rewrite daily, export or existing charge ownership."""
        if (previous.execution_scope_id != proposed.execution_scope_id
                or previous.valid_from != proposed.valid_from
                or previous.valid_until != proposed.valid_until):
            raise ValueError("reserve publication must retain the existing horizon")
        fields = ("primitive", "capability_id", "requested_power_w", "soc_constraint",
                  "charge_source_policy", "energy_profile_id", "main_assignment_id", "purpose")
        cursor = proposed.valid_from
        additions = 0
        for part in proposed.segments:
            if part.starts_at != cursor:
                raise ValueError("reserve plan must have continuous coverage")
            cursor = part.ends_at
            old = next((s for s in previous.segments
                        if s.starts_at <= part.starts_at < part.ends_at <= s.ends_at), None)
            if old is None:
                raise ValueError("reserve plan must preserve original segment boundaries")
            unchanged = all(getattr(part, f) == getattr(old, f) for f in fields)
            origin = old.retained_execution_origin or (
                RetainedExecutionOrigin(previous.plan_id, old.segment_id)
                if old.main_assignment_id is not None else None)
            if unchanged:
                if part.retained_execution_origin != origin:
                    raise ValueError("reserve plan must retain completion lineage")
                continue
            if (old.main_assignment_id is not None
                    or old.purpose.startswith(("supplemental:", "reserve:"))
                    or old.primitive not in {
                        ExecutionPrimitive.BALANCE_BIDIRECTIONAL,
                        ExecutionPrimitive.BALANCE_DISCHARGE_ONLY, ExecutionPrimitive.STANDBY,
                    }):
                raise ValueError("reserve plan cannot change protected instructions")
            if (part.starts_at < proposed.created_at
                    or part.primitive not in {
                        ExecutionPrimitive.CHARGE_AT_POWER,
                        ExecutionPrimitive.BALANCE_BIDIRECTIONAL,
                    }
                    or part.primitive is old.primitive
                    or not part.purpose.startswith("reserve:")
                    or not part.purpose.removeprefix("reserve:").strip()
                    or part.main_assignment_id is not None
                    or part.retained_execution_origin is not None
                    or part.capability_id != old.capability_id
                    or part.soc_constraint != old.soc_constraint
                    or part.energy_profile_id != old.energy_profile_id
                    or (part.primitive is ExecutionPrimitive.CHARGE_AT_POWER and (
                        part.charge_source_policy
                        is not ChargeSourcePolicy.PV_PREFERRED_GRID_ALLOWED
                        or part.requested_power_w is None
                        or not isfinite(part.requested_power_w) or part.requested_power_w <= 0))
                    or (part.primitive is ExecutionPrimitive.BALANCE_BIDIRECTIONAL and (
                        part.charge_source_policy is not ChargeSourcePolicy.PV_ONLY
                        or part.requested_power_w is not None))):
                raise ValueError("reserve addition requires a future unowned charging instruction")
            additions += 1
        if cursor != proposed.valid_until or additions == 0:
            raise ValueError("reserve plan must add charging and retain complete coverage")

    def load_completed_route_plan_ids(self) -> tuple[str, ...]:
        return self._validate_completed_routes(self._read_payload())

    @staticmethod
    def _validate_completed_routes(payload: dict[str, Any]) -> tuple[str, ...]:
        try:
            return ActivePlanCommitmentStore._validate_completed_route_records(payload)
        except (KeyError, TypeError, AttributeError, StopIteration) as exc:
            raise ValueError("completed route binding is malformed") from exc

    @staticmethod
    def _validate_completed_route_records(payload: dict[str, Any]) -> tuple[str, ...]:
        records = payload.get("completed_route_bindings", {})
        if not isinstance(records, dict):
            raise ValueError("completed route bindings must be an object")
        for plan_id, record in records.items():
            plan = _registered_execution_plan(payload, plan_id)
            owner = _deserialize_daily(payload["daily_assignments"][record["assignment_id"]])
            if (
                owner.completed_at is None
                or owner.completion_evidence_id != record["completion_evidence_id"]
                or owner.execution_scope_id != plan.execution_scope_id
                or record["evaluation_id"] != plan.evaluation_id
                or record["snapshot_id"] != plan.snapshot_id
                or record["winning_candidate_id"] != plan.winning_candidate_id
                or record["winning_energy_path_id"] != plan.winning_energy_path_id
                or record["created_at"] != plan.created_at.isoformat()
                or not owner.starts_at <= plan.created_at < owner.ends_at
                or plan.valid_from != plan.created_at
            ):
                raise ValueError("completed route ownership or canonical lineage mismatch")
            old = (
                _registered_execution_plan(payload, record["previous_plan_id"])
                if record["previous_plan_id"] is not None
                else None
            )
            reference_id = record.get("reference_plan_id")
            if reference_id is not None:
                if old is not None and (
                    old.plan_id not in records or not is_reset_household_route(old)
                ):
                    raise ValueError(
                        "historical remainder cannot replace an independent active plan")
                reference = _registered_execution_plan(payload, reference_id)
                if reference != _deserialize_execution_plan(
                    payload["daily_execution_plans"][owner.assignment_id]
                ):
                    raise ValueError("historical remainder differs from its original daily plan")
                if not passive_remainder_available(reference, owner, plan.created_at):
                    raise ValueError("historical remainder has no passive completed owner proof")
                if plan.valid_until != min(reference.valid_until, owner.ends_at):
                    raise ValueError("historical remainder must retain its bounded horizon")
                old = reference
            elif old is not None and (
                old.execution_scope_id != plan.execution_scope_id
                or old.valid_until != plan.valid_until
            ):
                raise ValueError("completed route cannot change the remaining horizon")
            if old is None and plan.valid_until != owner.ends_at:
                raise ValueError("completed reset must use the existing delivery day")
            cursor = plan.valid_from
            for part in plan.segments:
                if part.starts_at != cursor:
                    raise ValueError("completed route must have continuous coverage")
                cursor = part.ends_at
                source = (
                    next(
                        (
                            s
                            for s in old.segments
                            if s.starts_at <= part.starts_at < part.ends_at <= s.ends_at
                        ),
                        None,
                    )
                    if old
                    else None
                )
                if old is not None and source is None:
                    raise ValueError("completed route must retain original boundaries")
                released = source is None or source.main_assignment_id == owner.assignment_id
                if released:
                    if source is not None and (
                        part.capability_id != source.capability_id
                        or part.soc_constraint != source.soc_constraint
                    ):
                        raise ValueError("completed route must preserve physical limits")
                    if (
                        part.main_assignment_id is not None
                        or part.requested_power_w is not None
                        or part.retained_execution_origin is not None
                        or part.primitive
                        not in {
                            ExecutionPrimitive.BALANCE_DISCHARGE_ONLY,
                            ExecutionPrimitive.BALANCE_BIDIRECTIONAL,
                        }
                        or part.purpose != "completed-day-household"
                        or part.charge_source_policy
                        != (
                            ChargeSourcePolicy.PV_ONLY
                            if part.primitive is ExecutionPrimitive.BALANCE_BIDIRECTIONAL
                            else None
                        )
                    ):
                        raise ValueError("completed route cannot reopen charging or export")
                elif any(
                    getattr(part, f) != getattr(source, f)
                    for f in (
                        "primitive",
                        "requested_power_w",
                        "capability_id",
                        "purpose",
                        "soc_constraint",
                        "energy_profile_id",
                        "charge_source_policy",
                        "main_assignment_id",
                        "retained_execution_origin",
                    )
                ):
                    raise ValueError("completed route cannot alter independent instructions")
            if cursor != plan.valid_until:
                raise ValueError("completed route has incomplete coverage")
        return tuple(records)

    def bind_completed_route(
        self,
        *,
        plan: ExecutionPlan,
        assignment_id: str,
        previous_plan_id: str | None,
        evaluation_record: EvaluationRecord,
        reference_plan_id: str | None = None,
    ) -> None:
        if (
            (
                evaluation_record.evaluation_id,
                evaluation_record.snapshot_id,
                evaluation_record.winning_candidate_id,
                evaluation_record.created_at,
            )
            != (plan.evaluation_id, plan.snapshot_id, plan.winning_candidate_id, plan.created_at)
            or plan.winning_candidate_id not in evaluation_record.evaluated_candidate_ids
            or any(
                i.candidate_id == plan.winning_candidate_id
                for i in evaluation_record.invalid_candidates
            )
        ):
            raise ValueError("completed route requires canonical selected evidence")
        payload = self._load_payload()
        owner = next(a for a in self.load_daily_assignments() if a.assignment_id == assignment_id)
        record = dict(
            assignment_id=assignment_id,
            previous_plan_id=previous_plan_id,
            completion_evidence_id=owner.completion_evidence_id,
            evaluation_id=plan.evaluation_id,
            snapshot_id=plan.snapshot_id,
            winning_candidate_id=plan.winning_candidate_id,
            winning_energy_path_id=plan.winning_energy_path_id,
            created_at=plan.created_at.isoformat(),
        )
        if reference_plan_id is not None:
            reference = self.load_daily_main_plan(assignment_id)
            if reference is None or reference.plan_id != reference_plan_id:
                raise ValueError("historical remainder requires its validated original daily plan")
            record["reference_plan_id"] = reference_plan_id
        previous = self.load_active_daily_main_plan(plan.execution_scope_id)
        if (
            payload.get("completed_route_bindings", {}).get(plan.plan_id) == record
            and previous == plan
        ):
            self.load_completed_route_plan_ids()
            return
        if (previous.plan_id if previous else None) != previous_plan_id:
            raise ValueError("completed recovery requires unchanged active plan")
        if plan.plan_id in payload.get("execution_plans", {}) and (
            _registered_execution_plan(payload, plan.plan_id) != plan
            or payload.get("completed_route_bindings", {}).get(plan.plan_id) != record
        ):
            raise ValueError("completed recovery requires a new immutable plan")
        if previous is not None:
            self._preserve_market_bindings(payload, plan)
            payload.setdefault("execution_plans", {})[previous.plan_id] = _serialize_execution_plan(
                previous
            )
        for goal in self.load_supplemental_assignments():
            # An elapsed window stays linked to its original plan for historical evidence.
            if (
                goal.execution_scope_id != plan.execution_scope_id
                or goal.completed_at is not None
                or goal.ends_at <= plan.created_at
            ):
                continue
            parts = tuple(s for s in plan.segments if s.purpose == goal.assignment_id)
            if not parts or (parts[0].starts_at, parts[-1].ends_at) != (
                goal.starts_at,
                goal.ends_at,
            ):
                raise ValueError("completed recovery cannot discard supplemental ownership")
            updated = replace(
                goal, plan_id=plan.plan_id, segment_ids=tuple(s.segment_id for s in parts)
            )
            payload.setdefault("supplemental_history", {}).setdefault(
                goal.assignment_id, []
            ).append(self._supplemental_record(goal))
            payload["supplemental_assignments"][goal.assignment_id] = self._supplemental_record(
                updated
            )
        payload.setdefault("execution_plans", {})[plan.plan_id] = _serialize_execution_plan(plan)
        payload.setdefault("completed_route_bindings", {})[plan.plan_id] = record
        payload.setdefault("active_execution_plan_ids", {})[plan.execution_scope_id] = plan.plan_id
        recovery = payload.get("daily_recalculation", {})
        if recovery.get("mode") == "recovery_reset" and recovery.get("status") == "pending":
            recovery.update(
                status="completed",
                pending_assignment_ids=[],
                results={
                    assignment_id: dict(
                        status="replanned",
                        reason="completed_day_execution_recovered",
                        plan_id=plan.plan_id,
                        snapshot_id=plan.snapshot_id,
                    )
                },
            )
        self._validate_completed_routes(payload)
        self._write(payload)

    def load_reserve_plan_ids(self) -> tuple[str, ...]:
        """Validate durable reserve ownership without reopening a completed daily goal."""
        return self._validate_reserve_bindings(self._read_payload())

    @staticmethod
    def _validate_reserve_bindings(payload: dict[str, Any]) -> tuple[str, ...]:
        try:
            records = payload.get("reserve_plan_bindings", {})
            if not isinstance(records, dict):
                raise ValueError("reserve bindings must be an object")
            for plan_id, record in records.items():
                plan = _registered_execution_plan(payload, plan_id)
                previous = _registered_execution_plan(payload, record["previous_plan_id"])
                if (record["plan_id"] != plan_id
                        or record["evaluation_id"] != plan.evaluation_id
                        or record["winning_candidate_id"] != plan.winning_candidate_id
                        or record["snapshot_id"] != plan.snapshot_id
                        or record["created_at"] != plan.created_at.isoformat()
                        or payload.get("shared_plan_origins", {}).get(plan_id) != previous.plan_id):
                    raise ValueError("reserve binding lineage mismatch")
                ActivePlanCommitmentStore._retains_reserve_plan(previous, plan)
                checkpoints = record["checkpoints"]
                if not isinstance(checkpoints, list) or not checkpoints:
                    raise ValueError("reserve binding requires checkpoint evidence")
                seen = set()
                for item in checkpoints:
                    at = datetime.fromisoformat(item["at"])
                    target, projected = item["minimum_energy_wh"], item["projected_energy_wh"]
                    if (item["scope"] != plan.execution_scope_id
                            or at.utcoffset() is None
                            or not plan.created_at < at <= plan.valid_until
                            or at in seen or type(target) not in (float, int)
                            or type(projected) not in (float, int)
                            or not isfinite(target) or target < 0
                            or not isfinite(projected) or projected + 1e-6 < target):
                        raise ValueError("reserve checkpoint evidence is invalid")
                    seen.add(at)
                latest = max(seen)
                if any(s.purpose.startswith("reserve:") and s.ends_at > latest
                       and not any(old.purpose == s.purpose
                                   and old.starts_at <= s.starts_at < s.ends_at <= old.ends_at
                                   for old in previous.segments)
                       for s in plan.segments):
                    raise ValueError("new reserve charging must precede its checkpoint")
            return tuple(records)
        except (KeyError, TypeError, AttributeError) as exc:
            raise ValueError("invalid stored reserve plan binding") from exc

    def bind_reserve_plan(
        self, *, plan: ExecutionPlan, previous_plan_id: str,
        checkpoints: tuple[tuple[str, datetime, float], ...],
        evaluation_record: EvaluationRecord,
        projected_states: tuple[ProjectedEnergyState, ...],
    ) -> None:
        """Atomically publish an evaluated reserve addition; daily identities stay unchanged."""
        if (evaluation_record.winning_candidate_id != plan.winning_candidate_id
                or evaluation_record.evaluation_id != plan.evaluation_id
                or evaluation_record.snapshot_id != plan.snapshot_id
                or evaluation_record.created_at != plan.created_at
                or plan.winning_candidate_id not in evaluation_record.evaluated_candidate_ids
                or any(i.candidate_id == plan.winning_candidate_id
                       for i in evaluation_record.invalid_candidates)):
            raise ValueError("reserve plan requires canonical selected evidence")
        states = {state.at: state for state in projected_states}
        if len(states) != len(projected_states):
            raise ValueError("reserve projection must not duplicate checkpoints")
        evidence = []
        for scope, at, target in checkpoints:
            state = states.get(at)
            if state is None or state.storage_energy_wh is None:
                raise ValueError("reserve checkpoint lacks projected storage evidence")
            evidence.append(dict(scope=scope, at=at.isoformat(), minimum_energy_wh=target,
                                 projected_energy_wh=state.storage_energy_wh))
        record = dict(plan_id=plan.plan_id, previous_plan_id=previous_plan_id,
                      evaluation_id=plan.evaluation_id,
                      winning_candidate_id=plan.winning_candidate_id,
                      snapshot_id=plan.snapshot_id, created_at=plan.created_at.isoformat(),
                      checkpoints=evidence)
        payload = self._load_payload()
        previous = self.load_active_daily_main_plan(plan.execution_scope_id)
        existing = payload.get("reserve_plan_bindings", {}).get(plan.plan_id)
        if existing is not None and existing == record and previous == plan:
            self.load_reserve_plan_ids()
            return
        if previous is None or previous.plan_id != previous_plan_id:
            raise ValueError("reserve publication requires the current active plan")
        if plan.plan_id == previous_plan_id or plan.plan_id in payload.get("execution_plans", {}):
            raise ValueError("reserve publication requires a new immutable plan")
        self._retains_reserve_plan(previous, plan)
        # Build all data in memory. Validation and the final write cannot partially
        # update daily goals, supplemental ownership or the active plan pointer.
        self._preserve_market_bindings(payload, plan)
        for goal in self.load_supplemental_assignments():
            if goal.execution_scope_id != plan.execution_scope_id or goal.completed_at is not None:
                continue
            parts = tuple(s for s in plan.segments if s.purpose == goal.assignment_id)
            if not parts or (parts[0].starts_at, parts[-1].ends_at) != (
                goal.starts_at, goal.ends_at,
            ):
                raise ValueError("reserve plan cannot discard supplemental charge ownership")
            updated = replace(goal, plan_id=plan.plan_id,
                              segment_ids=tuple(s.segment_id for s in parts))
            payload.setdefault("supplemental_history", {}).setdefault(
                goal.assignment_id, []).append(self._supplemental_record(goal))
            payload["supplemental_assignments"][goal.assignment_id] = (
                self._supplemental_record(updated))
        payload.setdefault("execution_plans", {})[previous.plan_id] = (
            _serialize_execution_plan(previous))
        payload["execution_plans"][plan.plan_id] = _serialize_execution_plan(plan)
        payload.setdefault("shared_plan_origins", {})[plan.plan_id] = previous.plan_id
        payload.setdefault("reserve_plan_bindings", {})[plan.plan_id] = record
        payload.setdefault("active_execution_plan_ids", {})[plan.execution_scope_id] = plan.plan_id
        # Use the same validation for prospective publication and restart loading.
        self._validate_reserve_bindings(payload)
        self._write(payload)

    def load_market_transition_plan_ids(self) -> tuple[str, ...]:
        payload = self._read_payload()
        try:
            records = payload.get("market_window_transitions", {})
            result = []
            for assignment_id, record in records.items():
                raw = record["previous_binding"]
                if raw["assignment_id"] != assignment_id:
                    raise ValueError("market transition ownership mismatch")
                plan = _registered_execution_plan(payload, record["plan_id"])
                old = _registered_execution_plan(payload, raw["plan_id"])
                if (plan.evaluation_id != record["evaluation_id"]
                        or plan.snapshot_id != record["snapshot_id"]
                        or plan.created_at.isoformat() != record["created_at"]
                        or not isfinite(record["maximum_export_wh"])
                        or record["maximum_export_wh"] <= 0
                        or abs(record["maximum_export_wh"] - sum(raw["segment_export_wh"])) > 1e-6
                        or payload.get("shared_plan_origins", {}).get(plan.plan_id) != old.plan_id):
                    raise ValueError("market transition lineage or budget mismatch")
                parts = tuple(s for s in old.segments if s.segment_id in raw["segment_ids"])
                if not parts or plan.created_at >= parts[0].starts_at:
                    raise ValueError("market transition cannot erase begun export")
                self._retains_transition_charge_plan(old, plan, tuple(raw["segment_ids"]))
                result.append(plan.plan_id)
            return tuple(result)
        except (KeyError, TypeError, AttributeError) as exc:
            raise ValueError("invalid stored market window transition") from exc

    def pending_market_window_transition(self, at: datetime) -> MarketPlanBinding | None:
        """Identify unstarted pre-main bindings; never select their replacement."""
        payload = self._read_payload()
        transitioned = payload.get("market_window_transitions", {})
        assignments = {a.assignment_id: a for a in self.load_market_daily_assignments()}
        owners = self.load_daily_assignments()
        for binding in self.load_market_plan_bindings():
            assignment = assignments[binding.assignment_id]
            active = self.load_active_daily_main_plan(binding.execution_scope_id)
            if (assignment.status != "pending" or binding.assignment_id in transitioned
                    or active is None or active.plan_id != binding.plan_id):
                continue
            progress = self.load_market_progress(binding.assignment_id)
            if progress is not None and (progress.started_at is not None
                    or progress.stop_requested_at is not None
                    or progress.measured_export_wh not in (None, 0)):
                continue
            parts = tuple(p for p in active.segments if p.segment_id in binding.segment_ids)
            owner = next((a for a in owners if a.delivery_date == assignment.delivery_date
                          and a.execution_scope_id == binding.execution_scope_id), None)
            if (owner is not None and owner.main_segments and at < parts[0].starts_at
                    and binding.elapsed_planned_export_wh == 0
                    and parts[-1].ends_at <= min(s.starts_at for s in owner.main_segments)
                    and owner.completed_at is None):
                return binding
        return None

    def market_transition_export_limit(self, assignment_id: str) -> float | None:
        record = self._read_payload().get("market_window_transitions", {}).get(assignment_id)
        return float(record["maximum_export_wh"]) if record is not None else None

    def bind_market_window_transition(
        self, *, plan: ExecutionPlan, binding: MarketPlanBinding,
        evaluation_record: EvaluationRecord,
    ) -> None:
        """Atomically archive an unstarted binding; keep its same pending day budget."""
        if self.pending_market_window_transition(plan.created_at) != binding:
            raise ValueError("market window transition requires current unstarted ownership")
        previous = self.load_active_daily_main_plan(binding.execution_scope_id)
        assert previous is not None
        if (evaluation_record.winning_candidate_id != plan.winning_candidate_id
                or evaluation_record.evaluation_id != plan.evaluation_id
                or evaluation_record.snapshot_id != plan.snapshot_id
                or evaluation_record.created_at != plan.created_at
                or plan.winning_candidate_id not in evaluation_record.evaluated_candidate_ids
                or any(i.candidate_id == plan.winning_candidate_id
                       for i in evaluation_record.invalid_candidates)):
            raise ValueError("market transition requires canonical selected evidence")
        self._retains_transition_charge_plan(previous, plan, binding.segment_ids)
        payload = self._load_payload()
        if plan.plan_id in payload.get("execution_plans", {}):
            raise ValueError("market transition requires a new immutable plan")
        self._preserve_market_bindings(payload, plan,
                                     revised_ids=frozenset((binding.assignment_id,)))
        payload.setdefault("market_window_transitions", {})[binding.assignment_id] = {
            "previous_binding": asdict(binding), "plan_id": plan.plan_id,
            "evaluation_id": plan.evaluation_id, "snapshot_id": plan.snapshot_id,
            "created_at": plan.created_at.isoformat(),
            "maximum_export_wh": sum(binding.segment_export_wh),
        }
        del payload["market_plan_bindings"][binding.assignment_id]
        for goal in self.load_supplemental_assignments():
            if goal.execution_scope_id != plan.execution_scope_id or goal.completed_at is not None:
                continue
            parts = tuple(s for s in plan.segments if s.purpose == goal.assignment_id)
            if not parts or (parts[0].starts_at, parts[-1].ends_at) != (
                goal.starts_at, goal.ends_at,
            ):
                raise ValueError("shared plan cannot discard supplemental charge ownership")
            updated = replace(goal, plan_id=plan.plan_id,
                              segment_ids=tuple(s.segment_id for s in parts))
            history = payload.setdefault("supplemental_history", {}).setdefault(
                goal.assignment_id, [],
            )
            history.append(self._supplemental_record(goal))
            payload["supplemental_assignments"][goal.assignment_id] = (
                self._supplemental_record(updated)
            )
        payload.setdefault("execution_plans", {})[plan.plan_id] = _serialize_execution_plan(plan)
        payload.setdefault("shared_plan_origins", {})[plan.plan_id] = previous.plan_id
        payload.setdefault("active_execution_plan_ids", {})[plan.execution_scope_id] = plan.plan_id
        self._write(payload)

    def bind_market_plan(
        self, *, plan: ExecutionPlan, previous_plan_id: str,
        binding: MarketPlanBinding, admission: MarketAdmission,
    ) -> MarketPlanBinding:
        """Atomically attach an evaluated trade to the one active execution plan.

        Price/SOC admission is supplied by the canonical candidate chain. This
        transaction checks ownership; it neither ranks candidates nor dispatches.
        """
        assignment = next((a for a in self.load_market_daily_assignments()
                           if a.assignment_id == binding.assignment_id), None)
        if assignment is None or assignment.status != "pending":
            raise ValueError("market binding requires an existing pending daily assignment")
        if (admission.status != "admissible"
                or (admission.assignment_id, admission.snapshot_id, admission.expected_export_wh)
                != (binding.assignment_id, binding.snapshot_id, binding.expected_export_wh)):
            raise ValueError("market plan requires matching successful admission")
        self._validate_market_binding(binding, assignment, plan)
        limit = self.market_transition_export_limit(binding.assignment_id)
        if limit is not None and binding.expected_export_wh > limit + 1e-6:
            raise ValueError("transition cannot replenish released export")
        if any(s.starts_at < plan.created_at for s in plan.segments
               if s.segment_id in binding.segment_ids):
            raise ValueError("new market execution cannot start in the past")
        payload = self._load_payload()
        previous = self.load_active_daily_main_plan(plan.execution_scope_id)
        old = next((b for b in self.load_market_plan_bindings()
                    if b.assignment_id == binding.assignment_id), None)
        if old is not None:
            if old == binding and previous == plan:
                return old
            raise ValueError("existing daily market binding cannot create another action")
        if previous is None or previous.plan_id != previous_plan_id:
            raise ValueError("shared publication requires the current active plan")
        if plan.plan_id == previous.plan_id or plan.plan_id in payload.get("execution_plans", {}):
            raise ValueError("shared publication requires a new immutable plan identity")
        self._retains_shared_charge_plan(previous, plan)
        known_market = {b.assignment_id for b in self.load_market_plan_bindings()}
        if any(s.primitive is ExecutionPrimitive.DISCHARGE_AT_POWER
               and s.purpose not in known_market | {binding.assignment_id} for s in plan.segments):
            raise ValueError("shared plan contains unowned market execution")
        self._preserve_market_bindings(payload, plan)
        for goal in self.load_supplemental_assignments():
            if goal.execution_scope_id != plan.execution_scope_id or goal.completed_at is not None:
                continue
            parts = tuple(s for s in plan.segments if s.purpose == goal.assignment_id)
            if not parts or (parts[0].starts_at, parts[-1].ends_at) != (
                goal.starts_at, goal.ends_at,
            ):
                raise ValueError("shared plan cannot discard supplemental charge ownership")
            updated = replace(goal, plan_id=plan.plan_id,
                              segment_ids=tuple(s.segment_id for s in parts))
            history = payload.setdefault("supplemental_history", {}).setdefault(
                goal.assignment_id, [],
            )
            history.append(self._supplemental_record(goal))
            payload["supplemental_assignments"][goal.assignment_id] = (
                self._supplemental_record(updated)
            )
        payload.setdefault("execution_plans", {})[previous.plan_id] = (
            _serialize_execution_plan(previous)
        )
        payload["execution_plans"][plan.plan_id] = _serialize_execution_plan(plan)
        payload.setdefault("shared_plan_origins", {})[plan.plan_id] = previous.plan_id
        payload.setdefault("market_plan_bindings", {})[binding.assignment_id] = asdict(binding)
        payload.setdefault("active_execution_plan_ids", {})[plan.execution_scope_id] = plan.plan_id
        self._write(payload)
        return binding

    def load_market_daily_assignments(self) -> tuple[MarketDailyAssignment, ...]:
        """Read explicit daily trade identities, never infer them from charge plans."""
        records = self._read_payload().get("market_daily_assignments", {})
        if not isinstance(records, dict):
            raise ValueError("market daily assignments must be an object")
        result = []
        for key, raw in sorted(records.items()):
            try:
                values = dict(raw)
                values["rule"] = MarketUserRule(**values["rule"])
                values["delivery_date"] = date.fromisoformat(values["delivery_date"])
                values["created_at"] = datetime.fromisoformat(values["created_at"])
                if values.get("ended_at") is not None:
                    values["ended_at"] = datetime.fromisoformat(values["ended_at"])
                assignment = MarketDailyAssignment(**values)
                if assignment.assignment_id != key:
                    raise ValueError("market assignment key differs from its identity")
            except (TypeError, ValueError, KeyError, AttributeError) as exc:
                raise ValueError("invalid stored market daily assignment") from exc
            result.append(assignment)
        return tuple(result)

    def ensure_market_daily_assignment(
        self, assignment: MarketDailyAssignment,
    ) -> MarketDailyAssignment:
        """Reserve one day budget atomically; this does not publish an execution plan."""
        existing = next((a for a in self.load_market_daily_assignments()
                         if a.assignment_id == assignment.assignment_id), None)
        if existing is not None:
            if existing.timezone != assignment.timezone:
                raise ValueError("existing market delivery timezone cannot change")
            return existing  # Includes closed, skipped and stopped assignments.
        if assignment.status != "pending":
            raise ValueError("new market day cannot invent a past execution outcome")
        payload = self._load_payload()
        payload.setdefault("market_daily_assignments", {})[assignment.assignment_id] = (
            self._market_assignment_payload(assignment)
        )
        self._write(payload)
        return assignment

    def close_market_daily_assignment(
        self, *, assignment_id: str, status: MarketAssignmentStatus,
        at: datetime, evidence_id: str, measured_export_wh: float | None = None,
    ) -> MarketDailyAssignment:
        """Persist caller-supplied outcome evidence; no dispatch or SOC inference."""
        current = next((a for a in self.load_market_daily_assignments()
                        if a.assignment_id == assignment_id), None)
        if current is None:
            raise ValueError("market outcome requires an existing daily assignment")
        if current.status != "pending":
            if (current.status, current.ended_at, current.outcome_evidence_id,
                current.measured_export_wh) == (status, at, evidence_id, measured_export_wh):
                return current
            raise ValueError("recorded market outcome cannot be overwritten or reopened")
        updated = current.close(status=status, at=at, evidence_id=evidence_id,
                                measured_export_wh=measured_export_wh)
        payload = self._load_payload()
        payload["market_daily_assignments"][assignment_id] = (
            self._market_assignment_payload(updated)
        )
        self._write(payload)
        return updated

    @staticmethod
    def _market_assignment_payload(assignment: MarketDailyAssignment) -> dict[str, Any]:
        result = asdict(assignment)
        result["delivery_date"] = assignment.delivery_date.isoformat()
        result["created_at"] = assignment.created_at.isoformat()
        result["ended_at"] = assignment.ended_at.isoformat() if assignment.ended_at else None
        return result

    def _read_payload(self) -> dict[str, Any]:
        """Shared internal read snapshot; callers must never mutate or expose it."""
        return self._payload(cached=True)

    def _load_payload(self) -> dict[str, Any]:
        """Private mutable payload for a write operation; never shares cached objects."""
        return self._payload(cached=False)

    def _payload(self, *, cached: bool) -> dict[str, Any]:
        if not cached:
            self._read_cache.invalidate()
        if not self._path.exists():
            self._read_cache.invalidate()
            return {"schema_version": 1, "commitments": {}}
        try:
            payload = (self._read_cache.read() if cached
                       else json.loads(self._path.read_text(encoding="utf-8")))
            if not isinstance(payload, dict):
                raise ValueError("commitment state must be an object")
            if payload.get("schema_version") != 1:
                raise ValueError("unsupported commitment schema")
            if not isinstance(payload.get("commitments"), dict):
                raise ValueError("commitments must be an object")
            return cast(dict[str, Any], payload)
        except (json.JSONDecodeError, OSError, TypeError, ValueError) as exc:
            self._read_cache.invalidate()
            self._record_incident("commitment_store_write_refused", exc)
            raise ValueError("commitment state unreadable; refusing destructive reset") from exc

    def _write(self, payload: dict[str, Any]) -> None:
        self._read_cache.invalidate()
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self._path.with_suffix(f"{self._path.suffix}.tmp")
        with temporary.open("w", encoding="utf-8") as handle:
            json.dump(payload, handle, sort_keys=True, separators=(",", ":"))
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, self._path)
        self._read_cache.invalidate()

    def _record_incident(self, code: str, exc: Exception) -> None:
        if self._incident_path is None:
            return
        fingerprint = sha256(
            f"{code}|{type(exc).__name__}|{exc}".encode()
        ).hexdigest()[:16]
        existing = (
            self._incident_path.read_text(encoding="utf-8")
            if self._incident_path.exists()
            else ""
        )
        if f'"fingerprint":"{fingerprint}"' in existing:
            return
        self._incident_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema_version": 1,
            "occurred_at": datetime.now(UTC).isoformat(),
            "code": code,
            "error_type": type(exc).__name__,
            "reason": str(exc),
            "fingerprint": fingerprint,
        }
        with self._incident_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, sort_keys=True, separators=(",", ":")))
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())


def _deserialize(payload: dict[str, Any]) -> ActivePlanCommitment:
    return ActivePlanCommitment(
        execution_scope_id=str(payload["execution_scope_id"]),
        plan_id=str(payload["plan_id"]),
        plan_revision=int(payload["plan_revision"]),
        primitive=str(payload["primitive"]),
        source_policy=str(payload["source_policy"]),
        starts_at=datetime.fromisoformat(payload["starts_at"]),
        ends_at=datetime.fromisoformat(payload["ends_at"]),
        target_energy_wh=float(payload["target_energy_wh"]),
        selection_method_version=str(
            payload.get(
                "selection_method_version",
                LEGACY_COMMITMENT_METHOD_VERSION,
            )
        ),
        planner_id=str(payload.get("planner_id", "canonical")),
        schedule_id=(
            str(payload["schedule_id"])
            if payload.get("schedule_id") is not None
            else None
        ),
        worst_case_financial_result_eur=(
            float(payload["worst_case_financial_result_eur"])
            if payload.get("worst_case_financial_result_eur") is not None
            else None
        ),
        average_charge_window_price_eur_per_kwh=(
            float(payload["average_charge_window_price_eur_per_kwh"])
            if payload.get("average_charge_window_price_eur_per_kwh") is not None
            else None
        ),
        minimum_confidence=(
            float(payload["minimum_confidence"])
            if payload.get("minimum_confidence") is not None
            else None
        ),
        reserve_respected_across_scenarios=(
            bool(payload["reserve_respected_across_scenarios"])
            if payload.get("reserve_respected_across_scenarios") is not None
            else None
        ),
        target_held_across_scenarios=(
            bool(payload["target_held_across_scenarios"])
            if payload.get("target_held_across_scenarios") is not None
            else None
        ),
        minimum_storage_energy_at_horizon_end_wh=(
            float(payload["minimum_storage_energy_at_horizon_end_wh"])
            if payload.get("minimum_storage_energy_at_horizon_end_wh") is not None
            else None
        ),
        segments=tuple(
            CommittedPlanSegment(
                starts_at=datetime.fromisoformat(item["starts_at"]),
                ends_at=datetime.fromisoformat(item["ends_at"]),
                primitive=str(item["primitive"]),
                source_policy=(
                    str(item["source_policy"])
                    if item.get("source_policy") is not None
                    else None
                ),
                storage_export_target_wh=(
                    float(item["storage_export_target_wh"])
                    if item.get("storage_export_target_wh") is not None
                    else None
                ),
            )
            for item in payload.get("segments", ())
        ),
        selection_reason=(
            str(payload["selection_reason"])
            if payload.get("selection_reason") is not None
            else None
        ),
        replaced_plan_id=(
            str(payload["replaced_plan_id"])
            if payload.get("replaced_plan_id") is not None
            else None
        ),
        selected_at=(
            datetime.fromisoformat(payload["selected_at"])
            if payload.get("selected_at") is not None
            else None
        ),
        household_load_intervals=tuple(
            CommittedHouseholdLoadInterval(
                interval_id=str(item["interval_id"]),
                starts_at=datetime.fromisoformat(item["starts_at"]),
                ends_at=datetime.fromisoformat(item["ends_at"]),
                expected_energy_wh=float(item["expected_energy_wh"]),
                battery_excluded_energy_wh=float(item.get("battery_excluded_energy_wh", 0)),
                confidence=float(item["confidence"]),
                source_reference=str(item["source_reference"]),
                method_version=str(item["method_version"]),
            )
            for item in payload.get("household_load_intervals", ())
        ),
        storage_energy_checkpoints=tuple(
            CommittedStorageEnergyCheckpoint(
                at=datetime.fromisoformat(item["at"]),
                lower_energy_wh=float(item["lower_energy_wh"]),
                central_energy_wh=float(item["central_energy_wh"]),
                upper_energy_wh=float(item["upper_energy_wh"]),
            )
            for item in payload.get("storage_energy_checkpoints", ())
        ),
        candidate_family=(
            str(payload["candidate_family"])
            if payload.get("candidate_family") is not None
            else None
        ),
        pv_preservation_dates=tuple(
            date.fromisoformat(str(item))
            for item in payload.get("pv_preservation_dates", ())
        ),
    )


def _registered_execution_plan(payload: dict[str, Any], plan_id: Any) -> ExecutionPlan:
    try:
        if not isinstance(plan_id, str) or not plan_id.strip():
            raise ValueError("execution pointer must be an identity")
        return _deserialize_execution_plan(payload["execution_plans"][plan_id])
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise ValueError("registered execution plan is missing or invalid") from exc


def _serialize_execution_plan(plan: ExecutionPlan) -> dict[str, Any]:
    record = asdict(plan)
    for field in ("created_at", "valid_from", "valid_until"):
        record[field] = getattr(plan, field).isoformat()
    for segment in record["segments"]:
        for field in ("starts_at", "ends_at"):
            segment[field] = segment[field].isoformat()
        segment["evidence_ids"] = list(segment["evidence_ids"])
    # JSON normalization also prevents tuple/list differences from defeating
    # idempotence immediately after an on-disk round trip.
    return cast(dict[str, Any], json.loads(json.dumps(record)))


def _deserialize_execution_plan(record: dict[str, Any]) -> ExecutionPlan:
    data = dict(record)
    for field in ("created_at", "valid_from", "valid_until"):
        data[field] = datetime.fromisoformat(data[field])
    data["lifecycle"] = ExecutionPlanLifecycle(data["lifecycle"])
    segments = []
    for raw in data["segments"]:
        item = dict(raw)
        for field in ("starts_at", "ends_at"):
            item[field] = datetime.fromisoformat(item[field])
        item["primitive"] = ExecutionPrimitive(item["primitive"])
        item["charge_source_policy"] = (
            ChargeSourcePolicy(item["charge_source_policy"])
            if item["charge_source_policy"] is not None else None
        )
        item["soc_constraint"] = (
            SocConstraint(**item["soc_constraint"])
            if item["soc_constraint"] is not None else None
        )
        item["evidence_ids"] = tuple(item["evidence_ids"])
        item["retained_execution_origin"] = (
            RetainedExecutionOrigin(**item["retained_execution_origin"])
            if item.get("retained_execution_origin") is not None else None
        )
        segments.append(ExecutionPlanSegment(**item))
    data["segments"] = tuple(segments)
    return ExecutionPlan(**data)


def _serialize_daily(assignment: DailyChargeAssignment) -> dict[str, Any]:
    record = asdict(assignment)
    for key, value in record.items():
        if isinstance(value, (date, datetime)):
            record[key] = value.isoformat()
    record["main_segments"] = [
        {"segment_id": s.segment_id, "starts_at": s.starts_at.isoformat(),
         "ends_at": s.ends_at.isoformat()} for s in assignment.main_segments
    ]
    if assignment.historical_completion_segment is not None:
        segment = assignment.historical_completion_segment
        record["historical_completion_segment"] = {
            "segment_id": segment.segment_id, "starts_at": segment.starts_at.isoformat(),
            "ends_at": segment.ends_at.isoformat(),
        }
    return record


def _deserialize_daily(item: dict[str, Any]) -> DailyChargeAssignment:
    return DailyChargeAssignment(
        execution_scope_id=item["execution_scope_id"],
        delivery_date=date.fromisoformat(item["delivery_date"]),
        timezone=item["timezone"], created_at=datetime.fromisoformat(item["created_at"]),
        route_plan_id=item.get("route_plan_id"),
        main_segments=tuple(DailyChargeSegment(
            segment_id=s["segment_id"], starts_at=datetime.fromisoformat(s["starts_at"]),
            ends_at=datetime.fromisoformat(s["ends_at"])
        ) for s in item.get("main_segments", ())),
        revision=item.get("revision", 0),
        revised_at=datetime.fromisoformat(item["revised_at"]) if item.get("revised_at") else None,
        revision_reason=(DailyChargeRevisionReason(item["revision_reason"])
                         if item.get("revision_reason") else None),
        revision_evidence_id=item.get("revision_evidence_id"),
        completed_at=datetime.fromisoformat(item["completed_at"])
                     if item.get("completed_at") else None,
        completion_evidence_id=item.get("completion_evidence_id"),
        completion_segment_id=item.get("completion_segment_id"),
        historical_completion_plan_id=item.get("historical_completion_plan_id"),
        historical_completion_segment=DailyChargeSegment(
            segment_id=item["historical_completion_segment"]["segment_id"],
            starts_at=datetime.fromisoformat(item["historical_completion_segment"]["starts_at"]),
            ends_at=datetime.fromisoformat(item["historical_completion_segment"]["ends_at"]),
        ) if item.get("historical_completion_segment") else None,
    )
