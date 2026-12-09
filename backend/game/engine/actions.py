from __future__ import annotations

from ..models import Location
from ..services.weather import check_aviation_conditions, check_marine_conditions
from .constants import (
    ACTION_BASE_MESSAGES,
    FLIGHT_COST_THRESHOLD,
    GameAction,
    ResourceName,
    STATIONARY_ACTIONS,
    STATIONARY_ACTION_IMPACTS,
    TRAVEL_ACTIONS,
    TRAVEL_IMPACTS,
    TRAVEL_MESSAGES,
    UI_MESSAGES,
)
from .events import trigger_random_event
from .state import CacheGameState, get_cached_location


def process_turn(game: CacheGameState, raw_action: str) -> tuple[str, str | None]:
    """
    Process a player action, applying weather conditions, destination rewards,
    and random events.

    Returning `(message, error)` keeps expected game-rule rejections predictable
    without using exceptions for control flow.
    """
    turn_message: str = UI_MESSAGES["action_initiated"]
    successful_travel = False
    error: str | None = None
    next_location: Location | None = None

    # API Boundary Validation
    try:
        action = GameAction(raw_action)
    except ValueError:
        valid_actions_str = ", ".join(a.value for a in GameAction)
        error = UI_MESSAGES["invalid_action"].format(
            valid_actions_str=valid_actions_str
        )
        return turn_message, error

    match action:
        # STATIONARY ACTIONS
        case a if a in STATIONARY_ACTIONS:
            if a == GameAction.REST:
                rest_cost = abs(
                    STATIONARY_ACTION_IMPACTS[GameAction.REST].get(ResourceName.CASH, 0)
                )
                if game.cash < rest_cost:
                    return turn_message, UI_MESSAGES["insufficient_funds"].format(
                        action="Rest", cost=rest_cost
                    )

            game.apply_impacts(STATIONARY_ACTION_IMPACTS[a])
            turn_message += ACTION_BASE_MESSAGES.get(a, "")

        # TRAVEL ACTIONS
        case a if a in TRAVEL_ACTIONS:
            next_seq = game.current_location_id + 1
            next_location = get_cached_location(next_seq)

            if not next_location:
                return turn_message, TRAVEL_MESSAGES["error_no_location"]

            if a == GameAction.FERRY:
                ferry_cost = abs(
                    TRAVEL_IMPACTS["ferry_success"].get(ResourceName.CASH, 0)
                )
                if game.cash < ferry_cost:
                    return turn_message, UI_MESSAGES["insufficient_funds"].format(
                        action="Ferry", cost=ferry_cost
                    )

                is_rough_seas, wave_height = check_marine_conditions(
                    next_location.latitude, next_location.longitude
                )
                turn_message += TRAVEL_MESSAGES["ferry_sea_conditions"].format(
                    wave_height=wave_height
                )

                if is_rough_seas:
                    game.apply_impacts(TRAVEL_IMPACTS["ferry_grounded"])
                    turn_message += TRAVEL_MESSAGES["ferry_grounded"]
                else:
                    game.apply_impacts(TRAVEL_IMPACTS["ferry_success"])
                    game.current_location_id = next_location.sequence_in_journey
                    successful_travel = True
                    turn_message += TRAVEL_MESSAGES["ferry_success"].format(
                        location_name=next_location.name
                    )

            elif a == GameAction.FLIGHT:
                if game.award_miles < FLIGHT_COST_THRESHOLD:
                    return turn_message, TRAVEL_MESSAGES["flight_insufficient_miles"]

                is_thunderstorm, is_turbulent = check_aviation_conditions(
                    next_location.latitude, next_location.longitude
                )

                if is_thunderstorm:
                    game.apply_impacts(TRAVEL_IMPACTS["flight_grounded"])
                    turn_message += TRAVEL_MESSAGES["flight_grounded"]
                else:
                    game.apply_impacts(TRAVEL_IMPACTS["flight_cost"])
                    game.current_location_id = next_location.sequence_in_journey
                    successful_travel = True

                    if is_turbulent:
                        game.apply_impacts(TRAVEL_IMPACTS["flight_turbulent"])
                        turn_message += TRAVEL_MESSAGES["flight_turbulent"].format(
                            location_name=next_location.name
                        )
                    else:
                        game.apply_impacts(TRAVEL_IMPACTS["flight_smooth"])
                        turn_message += TRAVEL_MESSAGES["flight_smooth"].format(
                            location_name=next_location.name
                        )

    # Evaluate post-travel destination effects (skipped on final victory stop)
    if (
        successful_travel
        and next_location
        and next_location.sequence_in_journey < game.total_stops
    ):
        if next_location.reward_resource and hasattr(
            game, next_location.reward_resource
        ):
            game.apply_impacts(
                {next_location.reward_resource: next_location.reward_amount}
            )
            if next_location.reward_message:
                turn_message += UI_MESSAGES["destination_arrival"].format(
                    message=next_location.reward_message
                )

        event_message = trigger_random_event(game, next_location.name)
        if event_message:
            turn_message += UI_MESSAGES["random_event"].format(message=event_message)

    return turn_message, error
