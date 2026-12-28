"""Build explicit daily import/export tariffs from canonical price evidence."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime

from picot.domain.daily_reference_tariff import (
    DailyReferenceTariffInterval,
    DailyReferenceTariffSchedule,
)
from picot.domain.solar_export_bonus import EXPORT_ADDITION_EUR_PER_KWH, ZONNEPLAN_BONUS_2027_START
from picot.planner.solar_export_bonus import bonus_boundaries, bonus_rate
from picot.v2.contracts import PlanningInputSnapshot, PriceForecastPoint

METHOD_VERSION = "v2-daily-tariff-policy-nl-2026-quarter-netting:v5"
VAT_FACTOR = 1.21
ENERGY_TAX_EX_VAT_EUR_PER_KWH = 0.09161
ENERGY_TAX_2027_EX_VAT_EUR_PER_KWH = 0.08802
SUPPLIER_ADDITION_EX_VAT_EUR_PER_KWH = 0.01653
EXPORT_TAX_TRANSITION = datetime.fromisoformat("2027-01-01T00:00:00+01:00")


def base_export_eur_per_kwh(import_rate: float, starts_at: datetime) -> float:
    """Derive the contract export rate before saldering and any solar bonus."""
    tax = (
        ENERGY_TAX_2027_EX_VAT_EUR_PER_KWH
        if starts_at >= EXPORT_TAX_TRANSITION
        else ENERGY_TAX_EX_VAT_EUR_PER_KWH
    )
    market_rate = import_rate - (tax + SUPPLIER_ADDITION_EX_VAT_EUR_PER_KWH) * VAT_FACTOR
    if starts_at < ZONNEPLAN_BONUS_2027_START:
        return market_rate + EXPORT_ADDITION_EUR_PER_KWH
    return market_rate


class DailyReferenceTariffInputError(ValueError):
    """Canonical price evidence cannot prove a complete tariff schedule."""


class IndependentDailyTariffAdapter:
    """Apply the explicit Dutch 2026/2027 tariff policy observer-only."""

    def published_horizon_end(
        self,
        snapshot: PlanningInputSnapshot,
        *,
        maximum_horizon_end: datetime,
    ) -> datetime:
        """Return the contiguous published tariff boundary, capped by policy."""
        if not snapshot.price_points:
            raise DailyReferenceTariffInputError("daily_tariff_prices_missing")
        cursor = snapshot.captured_at
        for point in sorted(snapshot.price_points, key=lambda item: item.starts_at):
            if point.ends_at <= cursor:
                continue
            if point.starts_at > cursor:
                break
            cursor = min(max(cursor, point.ends_at), maximum_horizon_end)
            if cursor == maximum_horizon_end:
                return cursor
        if cursor == snapshot.captured_at:
            raise DailyReferenceTariffInputError(
                "daily_tariff_price_coverage_incomplete"
            )
        return cursor

    def build(
        self,
        snapshot: PlanningInputSnapshot,
        *,
        horizon_end: datetime | None = None,
        horizon_start: datetime | None = None,
        saldering_energy_tax_credit_enabled: bool = True,
    ) -> DailyReferenceTariffSchedule:
        selected_horizon_end = horizon_end or snapshot.horizon_end
        selected_horizon_start = horizon_start or snapshot.captured_at
        if (
            selected_horizon_end is None
            or selected_horizon_end <= selected_horizon_start
            or (snapshot.horizon_end is not None and selected_horizon_end > snapshot.horizon_end)
        ):
            raise DailyReferenceTariffInputError("daily_tariff_horizon_missing")
        # An explicit delivery window may start before this observation. Its
        # reference prices must retain published elapsed quarters as evidence.
        source_points = (
            snapshot.published_price_points
            if horizon_start is not None and snapshot.published_price_points
            else snapshot.price_points
        )
        if not source_points:
            raise DailyReferenceTariffInputError("daily_tariff_prices_missing")
        points = tuple(sorted(source_points, key=lambda item: item.starts_at))
        self._validate_coverage(
            points,
            starts_at=selected_horizon_start,
            ends_at=selected_horizon_end,
        )
        boundaries = {selected_horizon_start, selected_horizon_end}
        boundaries.update(
            point.starts_at
            for point in points
            if selected_horizon_start < point.starts_at < selected_horizon_end
        )
        boundaries.update(
            point.ends_at
            for point in points
            if selected_horizon_start < point.ends_at < selected_horizon_end
        )
        if snapshot.household_load_forecast is not None:
            boundaries.update(
                interval.starts_at
                for interval in snapshot.household_load_forecast.intervals
                if selected_horizon_start < interval.starts_at < selected_horizon_end
            )
            boundaries.update(
                interval.ends_at
                for interval in snapshot.household_load_forecast.intervals
                if selected_horizon_start < interval.ends_at < selected_horizon_end
            )
        if selected_horizon_start < EXPORT_TAX_TRANSITION < selected_horizon_end:
            boundaries.add(EXPORT_TAX_TRANSITION)
        boundaries.update(bonus_boundaries(snapshot.solar_export_bonus,
                                          selected_horizon_start, selected_horizon_end))
        ordered = tuple(sorted(boundaries))
        intervals = tuple(
            self._interval(
                points,
                starts_at=left,
                ends_at=right,
                saldering_energy_tax_credit_enabled=saldering_energy_tax_credit_enabled,
            )
            for left, right in zip(ordered, ordered[1:], strict=False)
        )
        if snapshot.solar_export_bonus is not None:
            valued = []
            for interval in intervals:
                base = interval.cross_interval_export_eur_per_kwh
                assert base is not None
                extra = bonus_rate(snapshot.solar_export_bonus, interval.starts_at,
                                   interval.ends_at, base)
                valued.append(replace(
                    interval, export_eur_per_kwh=interval.export_eur_per_kwh + extra,
                    cross_interval_export_eur_per_kwh=base + extra,
                    solar_bonus_eur_per_kwh=extra,
                    evidence_ids=tuple(dict.fromkeys((*interval.evidence_ids,
                        *snapshot.solar_export_bonus.evidence_ids,
                        "solar-bonus:" + snapshot.solar_export_bonus.status))),
                ))
            intervals = tuple(valued)
        return DailyReferenceTariffSchedule(
            schedule_id=f"daily-tariffs:{snapshot.snapshot_id}"
            + (
                f":delivery:{selected_horizon_start.isoformat()}:{selected_horizon_end.isoformat()}"
                if horizon_start is not None
                else ""
            ),
            snapshot_id=snapshot.snapshot_id,
            horizon_start=selected_horizon_start,
            horizon_end=selected_horizon_end,
            intervals=intervals,
            method_version=METHOD_VERSION,
            solar_export_bonus=snapshot.solar_export_bonus,
        )

    @staticmethod
    def _validate_coverage(
        points: tuple[PriceForecastPoint, ...],
        *,
        starts_at: datetime,
        ends_at: datetime,
    ) -> None:
        cursor = starts_at
        for point in points:
            if point.ends_at <= starts_at or point.starts_at >= ends_at:
                continue
            segment_start = max(point.starts_at, starts_at)
            segment_end = min(point.ends_at, ends_at)
            if segment_start != cursor or segment_end <= segment_start:
                raise DailyReferenceTariffInputError(
                    "daily_tariff_price_coverage_incomplete"
                )
            cursor = segment_end
        if cursor != ends_at:
            raise DailyReferenceTariffInputError(
                "daily_tariff_price_coverage_incomplete"
            )

    @staticmethod
    def _interval(
        points: tuple[PriceForecastPoint, ...],
        *,
        starts_at: datetime,
        ends_at: datetime,
        saldering_energy_tax_credit_enabled: bool = True,
    ) -> DailyReferenceTariffInterval:
        point = next(
            item
            for item in points
            if item.starts_at <= starts_at and item.ends_at >= ends_at
        )
        import_rate = point.value_eur_per_kwh
        cross_interval_export_rate = base_export_eur_per_kwh(import_rate, starts_at)
        same_interval_offset_rate: float | None = import_rate
        saldering_tax_rate = ENERGY_TAX_EX_VAT_EUR_PER_KWH * VAT_FACTOR
        export_rate = cross_interval_export_rate + saldering_tax_rate
        policy_evidence = "nl-quarter-netting-and-energy-tax-saldering-through-2026"
        if starts_at >= EXPORT_TAX_TRANSITION:
            same_interval_offset_rate = None
            saldering_tax_rate = 0.0
            export_rate = cross_interval_export_rate
            policy_evidence = "nl-export-bare-market-2027"
        elif not saldering_energy_tax_credit_enabled:
            saldering_tax_rate = 0.0
            export_rate = cross_interval_export_rate
            policy_evidence = "user-rule-energy-tax-saldering-disabled"
        return DailyReferenceTariffInterval(
            starts_at=starts_at,
            ends_at=ends_at,
            import_eur_per_kwh=import_rate,
            export_eur_per_kwh=export_rate,
            confidence=point.confidence,
            evidence_ids=(point.point_id, point.evidence_id, policy_evidence),
            same_interval_offset_eur_per_kwh=same_interval_offset_rate,
            cross_interval_export_eur_per_kwh=cross_interval_export_rate,
            saldering_tax_eur_per_kwh=saldering_tax_rate,
        )
