"""Game Engine Constants & Configuration.

Decouples mathematical impacts, thresholds, cache keys, and narrative strings
from the core engine logic to keep domain rules data-driven and typed.
"""

from enum import StrEnum
from typing import TypedDict

# ============================================================================
# 1. CORE ENGINE MECHANICS, ACTIONS & ECONOMY
# ============================================================================

WARNING_THRESHOLDS: dict[str, int] = {
    "DAYS": 3,
    "CASH": 200,
    "MILES": 1000,
    "MORALE": 30,
    "BUGS_WARNING": 30,
    "BUGS_CRITICAL": 40,
}

CRITICAL_THRESHOLDS: dict[str, int] = {
    "MORALE": 0,
    "BUGS": 50,
    "CASH": 0,
    "AWARD_MILES": 0,
}

BOUNDARY_LIMITS: dict[str, int] = {
    "MORALE_MIN": 0,
    "MORALE_MAX": 100,
    "BUGS_MIN": 0,
    "CASH_MIN": 0,
    "MILES_MIN": 0,
}

STARTING_LOCATION_ID: int = 1
APP_USER_AGENT: str = "SiliconValleyTrail/1.0"

# Cache keys & prefixes
CACHE_KEY_TOTAL_STOPS: str = "svt_total_stops"
CACHE_KEY_CASH_REWARDS: str = "svt_cash_rewards"
CACHE_KEY_LOCATION_PREFIX: str = "svt_location_"
CACHE_KEY_GAME_PREFIX: str = "svt_game_"
CACHE_KEY_REPORT_RATE_PREFIX: str = "svt_report_rate_"
CACHE_KEY_MARINE_PREFIX: str = "svt_marine_raw_"
CACHE_KEY_AVIATION_PREFIX: str = "svt_aviation_raw_"

# Session, Weather, and Rate-Limiting Constants
GAME_SESSION_TTL: int = 86400
WEATHER_CACHE_TTL: int = 600
EXTERNAL_HTTP_TIMEOUT: int = 3

MARINE_ROUGH_WAVE_HEIGHT_M: float = 4.0
MARINE_ROUGH_RANDOM_CHANCE: float = 0.05
AVIATION_THUNDERSTORM_CODE: int = 95
AVIATION_THUNDERSTORM_RANDOM_CHANCE: float = 0.10
AVIATION_TURBULENT_WIND_SPEED: float = 25.0
AVIATION_TURBULENT_RANDOM_CHANCE: float = 0.50

MAX_REPORT_NOTE_LENGTH: int = 1000
REPORT_RATE_LIMIT_MAX: int = 20
REPORT_RATE_LIMIT_WINDOW: int = 3600


class ResourceName(StrEnum):
    """Canonical resource attribute names on CacheGameState."""

    CASH = "cash"
    AWARD_MILES = "award_miles"
    MORALE = "morale"
    BUGS = "bugs"
    DAYS_REMAINING = "days_remaining"


class StatStatus(StrEnum):
    """UI health indicator levels returned for sidebar stat badges."""

    GOOD = "good"
    WARNING = "warning"
    CRITICAL = "critical"
    BLUE = "blue"
    DEFAULT = "default"


class EventType(StrEnum):
    """Polarity categories used for morale-weighted random events."""

    POSITIVE = "positive"
    NEGATIVE = "negative"


class RandomEvent(TypedDict):
    """Schema for a data-driven random encounter."""

    id: int
    type: EventType
    base_weight: int
    text: str
    impacts: dict[str, int]


STARTING_FIXED_STATS: dict[str, int] = {
    ResourceName.MORALE: 100,
    ResourceName.BUGS: 0,
}

# Dynamic Multipliers (Used to calculate resources based on total DB stops)
DYNAMIC_RESOURCE_MULTIPLIERS: dict[str, float] = {
    "cash_per_jump": 100.0,
    "cash_buffer_flat": 500.0,
    "days_per_jump": 1.5,
    "days_buffer_flat": 2.5,
    "jumps_per_flight": 3.0,
    "flight_cost_miles": 1000.0,
}

EVENT_THRESHOLDS: dict[str, int] = {
    "MORALE_LOW": 30,
    "MORALE_HIGH": 80,
}

EVENT_MODIFIERS: dict[str, int] = {
    "LOW_MORALE_PENALTY": 25,
    "HIGH_MORALE_BONUS": 10,
}


class GameAction(StrEnum):
    """Strict enumeration of all valid player actions."""

    # Stationary
    REST = "rest"
    CODE = "code"
    MENTOR = "mentor"

    # Travel
    FERRY = "travel_ferry"
    FLIGHT = "travel_flight"


STATIONARY_ACTIONS: frozenset[GameAction] = frozenset(
    {
        GameAction.REST,
        GameAction.CODE,
        GameAction.MENTOR,
    }
)
TRAVEL_ACTIONS: frozenset[GameAction] = frozenset({GameAction.FERRY, GameAction.FLIGHT})

# --- Action Impacts on Player State ---
STATIONARY_ACTION_IMPACTS: dict[GameAction, dict[str, int]] = {
    GameAction.REST: {
        ResourceName.MORALE: 50,
        ResourceName.CASH: -100,
        ResourceName.DAYS_REMAINING: -1,
    },
    GameAction.CODE: {
        ResourceName.BUGS: -30,
        ResourceName.MORALE: -20,
        ResourceName.DAYS_REMAINING: -1,
    },
    GameAction.MENTOR: {
        ResourceName.BUGS: -10,
        ResourceName.MORALE: 20,
        ResourceName.DAYS_REMAINING: -1,
    },
}

FLIGHT_COST_THRESHOLD: int = 1000

TRAVEL_IMPACTS: dict[str, dict[str, int]] = {
    "ferry_success": {
        ResourceName.CASH: -200,
        ResourceName.MORALE: -20,
        ResourceName.DAYS_REMAINING: -1,
    },
    "ferry_grounded": {
        ResourceName.MORALE: -20,
        ResourceName.DAYS_REMAINING: -1,
    },
    "flight_cost": {
        ResourceName.AWARD_MILES: -1000,
        ResourceName.DAYS_REMAINING: -1,
    },
    "flight_smooth": {ResourceName.MORALE: 10},
    "flight_turbulent": {ResourceName.MORALE: -15},
    "flight_grounded": {
        ResourceName.MORALE: -15,
        ResourceName.DAYS_REMAINING: -1,
    },
}

# --- Data-Driven Random Events ---
RANDOM_EVENTS: list[RandomEvent] = [
    {
        "id": 1,
        "type": EventType.NEGATIVE,
        "base_weight": 25,
        "text": "A silent React dependency update broke your staging environment! (+30 Bugs)",
        "impacts": {ResourceName.BUGS: 30},
    },
    {
        "id": 2,
        "type": EventType.NEGATIVE,
        "base_weight": 10,
        "text": "You left your laptop charger at TSA and had to buy an overpriced replacement. (-$200)",
        "impacts": {ResourceName.CASH: -200},
    },
    {
        "id": 3,
        "type": EventType.NEGATIVE,
        "base_weight": 10,
        "text": "You over-engineered your API architecture. You lost a day rewriting it. (-1 Day, -10 Morale)",
        "impacts": {ResourceName.DAYS_REMAINING: -1, ResourceName.MORALE: -10},
    },
    {
        "id": 4,
        "type": EventType.POSITIVE,
        "base_weight": 10,
        "text": "You found an expat bar showing the Chelsea match. They secured 3 points! (+25 Morale)",
        "impacts": {ResourceName.MORALE: 25},
    },
    {
        "id": 5,
        "type": EventType.POSITIVE,
        "base_weight": 10,
        "text": "A new submarine fiber cable provided single-digit ping. You destroyed your backlog. (-20 Bugs)",
        "impacts": {ResourceName.BUGS: -20},
    },
    {
        "id": 6,
        "type": EventType.POSITIVE,
        "base_weight": 10,
        "text": "A delayed flight finally paid out AAdvantage compensation! (+1000 Miles)",
        "impacts": {ResourceName.AWARD_MILES: 1000},
    },
    {
        "id": 7,
        "type": EventType.NEGATIVE,
        "base_weight": 10,
        "text": "Imposter syndrome hit hard after reviewing a Senior Engineer's portfolio. (-20 Morale)",
        "impacts": {ResourceName.MORALE: -20},
    },
    {
        "id": 8,
        "type": EventType.NEGATIVE,
        "base_weight": 25,
        "text": "You accidentally pushed your .env file to GitHub. You spent a day rotating keys. (-1 Day, +25 Bugs)",
        "impacts": {ResourceName.BUGS: 25, ResourceName.DAYS_REMAINING: -1},
    },
    {
        "id": 9,
        "type": EventType.POSITIVE,
        "base_weight": 10,
        "text": "You helped a local dive shop fix their booking database. They paid you in cash! (+$500)",
        "impacts": {ResourceName.CASH: 500},
    },
    {
        "id": 10,
        "type": EventType.POSITIVE,
        "base_weight": 10,
        "text": "You connected with a REACH Alumni on LinkedIn who reviewed your PRs! (-15 Bugs, +15 Morale)",
        "impacts": {ResourceName.BUGS: -15, ResourceName.MORALE: 15},
    },
    {
        "id": 11,
        "type": EventType.NEGATIVE,
        "base_weight": 10,
        "text": "You stumbled into a Bilt Dining experience. The pescatarian menu was incredible! (-$100, +30 Morale)",
        "impacts": {ResourceName.CASH: -100, ResourceName.MORALE: 30},
    },
    {
        "id": 12,
        "type": EventType.NEGATIVE,
        "base_weight": 10,
        "text": "Carnival season! A DDoS attack of sound and color. You couldn't work at all. (-1 Day)",
        "impacts": {ResourceName.DAYS_REMAINING: -1},
    },
]


# ============================================================================
# 2. NARRATIVE & STORY STRINGS
# ============================================================================

INTRO_MESSAGE: str = (
    "Traditional application portals are a black hole. As a self-taught developer from New York, you need a different strategy to land your dream Backend Apprenticeship.\n\n"
    "Word on the wire is that the REACH Program Director is taking a rare, unplugged vacation to attend the Nature Island Hiking Festival in Dominica 🇩🇲.\n\n"
    "You have {days_remaining} Days, your laptop, a little bit of cash, and a stash of airline award miles.\n\n"
    "YOUR MISSION: Island-hop your way from NYC down the Caribbean chain to Dominica.\n\n"
    "Manage your resources, navigate real-time tropical weather, keep your morale high, and ensure your code is bug-free so you can deliver a flawless pitch!\n\n"
    "// THE JOURNEY BEGINS IN NEW YORK CITY 🇺🇸. TO GET STARTED, CHOOSE AN ACTION BELOW ..."
)

REBOOT_MESSAGE: str = (
    "// GAME RESTART SEQUENCE INITIATED...\n"
    "// MEMORY CLEARED. SECURE BACKEND API CONNECTION RE-ESTABLISHED.\n\n"
    "> REACH PROGRAM DIRECTOR: Rough run, but failure is just data. Let's try this again.\n\n"
    + INTRO_MESSAGE
)

SESSION_RESTORED_MESSAGE: str = (
    "// SECURE SESSION RESTORED...\n"
    "// RESUMING AT STOP {stop_number}: {location_name}\n\n"
    "// Awaiting your next command..."
)

VICTORY_MESSAGE: str = (
    "🏆 VICTORY: YOU SURVIVED THE TRAIL!\n"
    "You reached {location_name} and delivered a flawless pitch! Your apprenticeship awaits.\n\n"
    "> [ FINAL STATS ]\n"
    "  - Days to Spare: {days_remaining}\n"
    "  - Remaining Cash: ${cash}\n"
    "  - Remaining Miles: {miles}\n"
    "  - Morale: {morale}%\n"
    "  - Bugs: {bugs}"
)

# --- Turn-by-Turn Narrative Logs ---
ACTION_BASE_MESSAGES: dict[GameAction, str] = {
    GameAction.REST: "> You took a day off to hit the beach and recharge.\n\n> Result:\n  - Wallet depleted (-$100)\n  - Time elapsed (-1 Day)",
    GameAction.CODE: "> You locked yourself in the hotel room and crushed some technical debt. (-1 Day)",
    GameAction.MENTOR: "> You hosted a meetup for local devs. Teaching others helped you spot errors in your own code! (-1 Day)",
}

TRAVEL_MESSAGES: dict[str, str] = {
    "ferry_sea_conditions": "> Sea Conditions: {wave_height}m waves.\n\n",
    "ferry_grounded": "> Result: SMALL CRAFT ADVISORY! Ferries grounded. (-1 Day)",
    "ferry_success": "> Safely made it to {location_name}. (-$200, -1 Day)",
    "flight_insufficient_miles": "Insufficient Award Miles.",
    "flight_grounded": "> Result: ATC GROUND STOP! Flights canceled. (-1 Day)",
    "flight_turbulent": "> Result: Landed in {location_name}, awful flight. (-1000 Miles, -1 Day)",
    "flight_smooth": "> Result: Smooth flight to {location_name}. (-1000 Miles, -1 Day)",
    "error_no_location": "No next location found.",
    "error_invalid_action": "Invalid action sequence requested.",
}

UI_MESSAGES: dict[str, str] = {
    "action_initiated": "> Action initiated...\n\n",
    "invalid_action": "Invalid/unknown action. Please select from: {valid_actions_str}.",
    "insufficient_funds": "Insufficient funds. {action} costs ${cost}.",
    "destination_arrival": "\n\n> Destination Arrival: {message}",
    "random_event": "\n\n> {message}",
}

# ============================================================================
# 3. UI & STATUS MESSAGES
# ============================================================================

STATUS_WON: str = "MISSION ACCOMPLISHED. Secure connection closed."
STATUS_LOST: str = "SYSTEM FAILURE. Secure connection closed."
STATUS_ACTIVE: str = "Currently in {location_name} with ${cash} cash, {award_miles} miles, {morale}% morale, {bugs} bugs, and {days_remaining} days remaining."

DEFEAT_MESSAGES: dict[str, str] = {
    "time": "💀 DEADLINE MISSED: The hiking festival ended before you arrived. The Program Director is already flying back to Silicon Valley. Your pitch will have to wait until next year.",
    "bankrupt": "💀 INSUFFICIENT FUNDS: Your credit card was declined. You are officially stranded in the Caribbean.",
    "bugs": "💀 CRITICAL FAILURE: 50+ unresolved bugs. The technical debt crashed your MVP during the demo. The Program Director gave you some great architectural feedback to work on for the next cycle.",
    "morale": "💀 SYSTEM OVERLOAD: Morale hit 0%. Knowing when to step away is a core engineering skill. You closed your laptop to prioritize your well-being and come back stronger tomorrow.",
}
