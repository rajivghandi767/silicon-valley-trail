from __future__ import annotations

import random
from typing import TYPE_CHECKING

from .constants import EVENT_MODIFIERS, EVENT_THRESHOLDS, EventType, RANDOM_EVENTS

if TYPE_CHECKING:
    from .state import CacheGameState


def trigger_random_event(game: CacheGameState, location_name: str) -> str:
    """Select a morale-weighted random event and apply its impacts to the game state."""
    del location_name
    calculated_weights: list[int] = []

    for event in RANDOM_EVENTS:
        weight = event["base_weight"]
        if (
            game.morale < EVENT_THRESHOLDS["MORALE_LOW"]
            and event["type"] == EventType.NEGATIVE
        ):
            weight += EVENT_MODIFIERS["LOW_MORALE_PENALTY"]
        elif (
            game.morale >= EVENT_THRESHOLDS["MORALE_HIGH"]
            and event["type"] == EventType.POSITIVE
        ):
            weight += EVENT_MODIFIERS["HIGH_MORALE_BONUS"]
        calculated_weights.append(weight)

    selected_event = random.choices(RANDOM_EVENTS, weights=calculated_weights, k=1)[0]
    game.apply_impacts(selected_event.get("impacts", {}))

    return f"Random Event: {selected_event['text']}"
