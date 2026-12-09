from __future__ import annotations

import json
import logging
import random
import urllib.error
import urllib.request

from django.core.cache import cache

from ..engine.constants import (
    APP_USER_AGENT,
    AVIATION_THUNDERSTORM_CODE,
    AVIATION_THUNDERSTORM_RANDOM_CHANCE,
    AVIATION_TURBULENT_RANDOM_CHANCE,
    AVIATION_TURBULENT_WIND_SPEED,
    CACHE_KEY_AVIATION_PREFIX,
    CACHE_KEY_MARINE_PREFIX,
    EXTERNAL_HTTP_TIMEOUT,
    MARINE_ROUGH_RANDOM_CHANCE,
    MARINE_ROUGH_WAVE_HEIGHT_M,
    WEATHER_CACHE_TTL,
)

logger = logging.getLogger(__name__)


def check_marine_conditions(latitude: float, longitude: float) -> tuple[bool, float]:
    """Return `(is_rough_seas, wave_height)` using cached Open-Meteo wave metrics.

    Only the raw `wave_height` observation is cached so per-turn probabilistic
    weather rolls stay independent across players and turns.
    """
    cache_key = f"{CACHE_KEY_MARINE_PREFIX}{latitude}_{longitude}"
    cached = cache.get(cache_key)
    if isinstance(cached, (int, float)) and not isinstance(cached, bool):
        wave_height = float(cached)
    else:
        url = (
            "https://marine-api.open-meteo.com/v1/marine"
            f"?latitude={latitude}&longitude={longitude}&current=wave_height"
        )
        try:
            req = urllib.request.Request(url, headers={"User-Agent": APP_USER_AGENT})
            with urllib.request.urlopen(req, timeout=EXTERNAL_HTTP_TIMEOUT) as response:
                data = json.loads(response.read().decode())
                current = data.get("current") if isinstance(data, dict) else None
                raw_wave = current.get("wave_height") if isinstance(current, dict) else 0.0
                wave_height = float(raw_wave or 0.0)
                cache.set(cache_key, wave_height, timeout=WEATHER_CACHE_TTL)
        except (urllib.error.URLError, OSError, ValueError, TypeError) as exc:
            logger.warning(
                "Marine API error for (%s, %s): %s", latitude, longitude, exc
            )
            return False, 0.0

    is_rough_seas = (
        wave_height >= MARINE_ROUGH_WAVE_HEIGHT_M
        or random.random() < MARINE_ROUGH_RANDOM_CHANCE
    )
    return is_rough_seas, wave_height


def check_aviation_conditions(latitude: float, longitude: float) -> tuple[bool, bool]:
    """Return `(is_thunderstorm, is_turbulent)` using cached Open-Meteo metrics.

    Only raw `(weather_code, wind_speed)` observations are cached so per-turn
    random weather rolls are never frozen in Redis.
    """
    cache_key = f"{CACHE_KEY_AVIATION_PREFIX}{latitude}_{longitude}"
    cached = cache.get(cache_key)
    if (
        isinstance(cached, tuple)
        and len(cached) == 2
        and isinstance(cached[0], int)
        and not isinstance(cached[0], bool)
        and isinstance(cached[1], (int, float))
        and not isinstance(cached[1], bool)
    ):
        weather_code = int(cached[0])
        wind_speed = float(cached[1])
    else:
        url = (
            "https://api.open-meteo.com/v1/forecast"
            f"?latitude={latitude}&longitude={longitude}&current_weather=true"
        )
        try:
            req = urllib.request.Request(url, headers={"User-Agent": APP_USER_AGENT})
            with urllib.request.urlopen(req, timeout=EXTERNAL_HTTP_TIMEOUT) as response:
                data = json.loads(response.read().decode())
                current_weather = (
                    data.get("current_weather") if isinstance(data, dict) else None
                )
                raw_code = (
                    current_weather.get("weathercode")
                    if isinstance(current_weather, dict)
                    else 0
                )
                raw_wind = (
                    current_weather.get("windspeed")
                    if isinstance(current_weather, dict)
                    else 0.0
                )
                weather_code = int(raw_code or 0)
                wind_speed = float(raw_wind or 0.0)
                cache.set(
                    cache_key,
                    (weather_code, wind_speed),
                    timeout=WEATHER_CACHE_TTL,
                )
        except (urllib.error.URLError, OSError, ValueError, TypeError) as exc:
            logger.warning(
                "Aviation API error for (%s, %s): %s", latitude, longitude, exc
            )
            return False, False

    is_thunderstorm = (
        weather_code >= AVIATION_THUNDERSTORM_CODE
        or random.random() < AVIATION_THUNDERSTORM_RANDOM_CHANCE
    )
    is_turbulent = (
        wind_speed >= AVIATION_TURBULENT_WIND_SPEED
        or random.random() < AVIATION_TURBULENT_RANDOM_CHANCE
    )
    return is_thunderstorm, is_turbulent
