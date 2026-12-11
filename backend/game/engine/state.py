from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

from django.core.cache import cache

from ..models import Location
from .constants import (
    BOUNDARY_LIMITS,
    CACHE_KEY_CASH_REWARDS,
    CACHE_KEY_LOCATION_PREFIX,
    CACHE_KEY_TOTAL_STOPS,
    CRITICAL_THRESHOLDS,
    DEFEAT_MESSAGES,
    DYNAMIC_RESOURCE_MULTIPLIERS,
    FLIGHT_COST_THRESHOLD,
    ResourceName,
    STARTING_FIXED_STATS,
    STARTING_LOCATION_ID,
    STATIC_DATA_CACHE_TTL,
    STATUS_ACTIVE,
    STATUS_LOST,
    STATUS_WON,
    StatStatus,
    WARNING_THRESHOLDS,
)

logger = logging.getLogger(__name__)


def get_cached_location(sequence_id: int) -> Location | None:
    """Return the cached Location for a journey stop, querying the DB on cache miss."""

    def fetch_loc() -> Location | None:
        return Location.objects.filter(sequence_in_journey=sequence_id).first()

    cached = cache.get_or_set(
        f"{CACHE_KEY_LOCATION_PREFIX}{sequence_id}",
        fetch_loc,
        timeout=STATIC_DATA_CACHE_TTL,
    )
    return cached if isinstance(cached, Location) else None


class CacheGameState:
    def __init__(
        self,
        current_location_id: int,
        cash: int | None = None,
        award_miles: int | None = None,
        morale: int | None = None,
        bugs: int | None = None,
        days_remaining: int | None = None,
    ) -> None:
        self.current_location_id = current_location_id

        # Calculate journey length dynamically to scale difficulty
        jumps = self.total_stops - STARTING_LOCATION_ID

        # Dynamically scan the database for intrinsic cash rewards earned before the final stop
        # and deduct them from starting cash so the economy squeeze stays balanced.
        def fetch_cash_rewards() -> int:
            return sum(
                loc.reward_amount
                for loc in Location.objects.filter(
                    reward_resource=ResourceName.CASH,
                    sequence_in_journey__lt=self.total_stops,
                )
            )

        cached_cash_rewards = cache.get_or_set(
            CACHE_KEY_CASH_REWARDS, fetch_cash_rewards, timeout=STATIC_DATA_CACHE_TTL
        )
        total_cash_rewards = (
            int(cached_cash_rewards) if isinstance(cached_cash_rewards, int) else 0
        )

        # Dynamic Resource Assignment
        base_cash = int(
            (jumps * DYNAMIC_RESOURCE_MULTIPLIERS["cash_per_jump"])
            + DYNAMIC_RESOURCE_MULTIPLIERS["cash_buffer_flat"]
        )
        self.cash = (
            cash if cash is not None else max(0, base_cash - total_cash_rewards)
        )

        self.days_remaining = (
            days_remaining
            if days_remaining is not None
            else int(
                (jumps * DYNAMIC_RESOURCE_MULTIPLIERS["days_per_jump"])
                + DYNAMIC_RESOURCE_MULTIPLIERS["days_buffer_flat"]
            )
        )

        num_flights = int(jumps / DYNAMIC_RESOURCE_MULTIPLIERS["jumps_per_flight"])
        self.award_miles = (
            award_miles
            if award_miles is not None
            else int(num_flights * DYNAMIC_RESOURCE_MULTIPLIERS["flight_cost_miles"])
        )

        # Fixed Resource Assignment
        self.morale = (
            morale if morale is not None else STARTING_FIXED_STATS[ResourceName.MORALE]
        )
        self.bugs = bugs if bugs is not None else STARTING_FIXED_STATS[ResourceName.BUGS]

    @property
    def total_stops(self) -> int:
        """
        Dynamically fetches the total number of map locations from the database.

        Cached in Redis with a 24-hour TTL (and actively invalidated by `load_islands`)
        so turn processing avoids executing `SELECT COUNT(*)` on every player action.
        """
        cached_stops = cache.get_or_set(
            CACHE_KEY_TOTAL_STOPS, Location.objects.count, timeout=STATIC_DATA_CACHE_TTL
        )
        return int(cached_stops) if isinstance(cached_stops, int) else 0

    @property
    def is_lost(self) -> bool:
        # Reaching the final destination trumps all loss conditions.
        if self.current_location_id == self.total_stops:
            return False

        stops_remaining = self.total_stops - self.current_location_id
        if self.days_remaining < stops_remaining:
            return True
        if self.morale <= CRITICAL_THRESHOLDS["MORALE"]:
            return True
        if self.bugs >= CRITICAL_THRESHOLDS["BUGS"]:
            return True
        if (
            self.cash <= CRITICAL_THRESHOLDS["CASH"]
            and self.award_miles < FLIGHT_COST_THRESHOLD
        ):
            return True
        return False

    @property
    def is_won(self) -> bool:
        return self.current_location_id == self.total_stops

    def apply_impacts(self, impacts: Mapping[str, int]) -> None:
        """Apply a mapping of resource deltas to this game state."""
        for stat, change_value in impacts.items():
            if hasattr(self, stat):
                current_value = getattr(self, stat)
                setattr(self, stat, current_value + change_value)
            else:
                logger.warning("Game state has no attribute '%s'", stat)

    def apply_boundaries(self) -> None:
        """
        Clamp stats within valid game bounds before persisting state back to cache.
        """
        self.morale = max(
            BOUNDARY_LIMITS["MORALE_MIN"],
            min(BOUNDARY_LIMITS["MORALE_MAX"], self.morale),
        )
        self.bugs = max(BOUNDARY_LIMITS["BUGS_MIN"], self.bugs)
        self.cash = max(BOUNDARY_LIMITS["CASH_MIN"], self.cash)
        self.award_miles = max(BOUNDARY_LIMITS["MILES_MIN"], self.award_miles)

    def get_loss_reason(self) -> str:
        """Map the exact loss condition to its narrative message."""
        stops_remaining = self.total_stops - self.current_location_id
        if self.days_remaining < stops_remaining:
            return DEFEAT_MESSAGES["time"]
        if (
            self.cash <= CRITICAL_THRESHOLDS["CASH"]
            and self.award_miles < FLIGHT_COST_THRESHOLD
        ):
            return DEFEAT_MESSAGES["bankrupt"]
        if self.bugs >= CRITICAL_THRESHOLDS["BUGS"]:
            return DEFEAT_MESSAGES["bugs"]
        if self.morale <= CRITICAL_THRESHOLDS["MORALE"]:
            return DEFEAT_MESSAGES["morale"]
        return "SYSTEM FAILURE."

    def serialize_for_api(self) -> dict[str, Any]:
        """Serialize the current game state and cached Location metadata for the SPA."""
        location = get_cached_location(self.current_location_id)

        format_kwargs = {
            "location_name": location.name if location else "Unknown",
            "cash": self.cash,
            "award_miles": self.award_miles,
            "morale": self.morale,
            "bugs": self.bugs,
            "max_bugs": CRITICAL_THRESHOLDS["BUGS"],
            "days_remaining": self.days_remaining,
        }

        if self.is_won:
            status_text = STATUS_WON.format(**format_kwargs)
        elif self.is_lost:
            status_text = STATUS_LOST.format(**format_kwargs)
        else:
            status_text = STATUS_ACTIVE.format(**format_kwargs)

        stat_statuses = {
            "days": (
                StatStatus.CRITICAL.value
                if self.days_remaining <= WARNING_THRESHOLDS["DAYS"]
                else StatStatus.GOOD.value
            ),
            "cash": (
                StatStatus.CRITICAL.value
                if self.cash <= WARNING_THRESHOLDS["CASH"]
                else StatStatus.GOOD.value
            ),
            "miles": (
                StatStatus.DEFAULT.value
                if self.award_miles < WARNING_THRESHOLDS["MILES"]
                else StatStatus.BLUE.value
            ),
            "morale": (
                StatStatus.CRITICAL.value
                if self.morale <= WARNING_THRESHOLDS["MORALE"]
                else StatStatus.GOOD.value
            ),
            "bugs": (
                StatStatus.CRITICAL.value
                if self.bugs >= WARNING_THRESHOLDS["BUGS_CRITICAL"]
                else StatStatus.WARNING.value
                if self.bugs >= WARNING_THRESHOLDS["BUGS_WARNING"]
                else StatStatus.GOOD.value
            ),
        }

        return {
            "current_location": location.name if location else "Unknown",
            "description": location.description if location else "",
            "sequence_in_journey": (
                location.sequence_in_journey if location else STARTING_LOCATION_ID
            ),
            "total_stops": self.total_stops,
            "cash": self.cash,
            "award_miles": self.award_miles,
            "morale": self.morale,
            "bugs": self.bugs,
            "max_bugs": CRITICAL_THRESHOLDS["BUGS"],
            "days_remaining": self.days_remaining,
            "is_lost": self.is_lost,
            "is_won": self.is_won,
            "status_summary": status_text,
            "stat_statuses": stat_statuses,
        }
