from http import HTTPStatus
import json
from unittest.mock import MagicMock, patch
from django.core.management import call_command
from django.test import TestCase, Client, override_settings
from django.urls import reverse
from django.core.cache import cache

from .models import Location, ReportedIssue
from .engine.constants import (
    CACHE_KEY_CASH_REWARDS,
    CACHE_KEY_GAME_PREFIX,
    CACHE_KEY_LOCATION_PREFIX,
    CACHE_KEY_REPORT_RATE_PREFIX,
    CACHE_KEY_TOTAL_STOPS,
    CRITICAL_THRESHOLDS,
    GAME_SESSION_TTL,
    MAX_REPORT_NOTE_LENGTH,
    REPORT_RATE_LIMIT_MAX,
    REPORT_RATE_LIMIT_WINDOW,
    STATIC_DATA_CACHE_TTL,
)
from .engine.state import CacheGameState, get_cached_location
from .services.weather import check_aviation_conditions, check_marine_conditions


class GameMechanicsTests(TestCase):
    def setUp(self) -> None:
        """
        Seed the database with locations and initialize a CacheGameState in the test cache.
        """
        self.client = Client()

        # Initialize session cookie
        session = self.client.session
        session["test_initialized"] = True
        session.save()
        self.cache_key = f"{CACHE_KEY_GAME_PREFIX}{session.session_key}"

        # Clear global cache so dynamic total_stops doesn't persist across runs
        cache.clear()

        # 1. Seed Locations (exactly 10 to support dynamic is_won logic)
        Location.objects.create(
            name="New York City",
            description="The start.",
            sequence_in_journey=1,
            latitude=40.71,
            longitude=-74.00,
        )
        Location.objects.create(
            name="Washington D.C.",
            description="Stop 2.",
            sequence_in_journey=2,
            latitude=38.90,
            longitude=-77.03,
        )
        Location.objects.create(
            name="Dominica",
            description="The finish.",
            sequence_in_journey=10,
            latitude=15.41,
            longitude=-61.37,
        )

        for i in range(3, 10):
            Location.objects.create(
                name=f"Dummy Location {i}",
                description=f"Stop {i}.",
                sequence_in_journey=i,
                latitude=0.0,
                longitude=0.0,
            )

        # 2. Initialize Redis-backed CacheGameState
        self.game = CacheGameState(
            current_location_id=1,
            cash=2500,
            award_miles=8000,
            morale=100,
            bugs=0,
            days_remaining=18,
        )
        cache.set(self.cache_key, self.game, timeout=GAME_SESSION_TTL)

    def test_initial_state_loads(self) -> None:
        response = self.client.get(reverse("get_state"))
        self.assertEqual(response.status_code, HTTPStatus.OK)

        data = json.loads(response.content)
        self.assertEqual(data["cash"], 2500)
        self.assertEqual(data["current_location"], "New York City")
        self.assertEqual(data["max_bugs"], CRITICAL_THRESHOLDS["BUGS"])
        self.assertFalse(data["is_won"])

    def test_stationary_action_rest(self) -> None:
        self.game.morale = 50
        cache.set(self.cache_key, self.game, timeout=GAME_SESSION_TTL)

        response = self.client.post(
            reverse("take_action"),
            data=json.dumps({"action": "rest"}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.OK)

        # Fetch updated state from Cache
        updated_game = cache.get(self.cache_key)

        self.assertEqual(updated_game.morale, 100)
        self.assertEqual(updated_game.cash, 2400)
        self.assertEqual(updated_game.days_remaining, 17)

    @patch("game.engine.actions.check_aviation_conditions")
    @patch("game.engine.events.random.choices")
    def test_successful_flight_with_mocked_api(
        self, mock_choices: MagicMock, mock_weather: MagicMock
    ) -> None:
        # 1. Mock the Weather API
        mock_weather.return_value = (False, False)

        # 2. Mock the RNG event roll (Event #9 adds $500)
        mock_choices.return_value = [{"impacts": {"cash": 500}, "text": "Mocked Event"}]

        response = self.client.post(
            reverse("take_action"),
            data=json.dumps({"action": "travel_flight"}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.OK)
        updated_game = cache.get(self.cache_key)

        self.assertEqual(updated_game.current_location_id, 2)
        self.assertEqual(updated_game.award_miles, 7000)
        self.assertEqual(updated_game.cash, 3000)
        self.assertEqual(updated_game.days_remaining, 17)

    def test_fatal_exception_loss_condition(self) -> None:
        self.game.bugs = 50
        cache.set(self.cache_key, self.game, timeout=GAME_SESSION_TTL)

        self.assertTrue(self.game.is_lost)

        response = self.client.post(
            reverse("take_action"),
            data=json.dumps({"action": "code"}),
            content_type="application/json",
        )

        data = json.loads(response.content)
        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        self.assertIn("The game has ended", data.get("error", ""))

    @patch("game.engine.actions.check_aviation_conditions")
    @patch("game.engine.events.random.choices")
    def test_victory_condition(
        self, mock_choices: MagicMock, mock_weather: MagicMock
    ) -> None:
        mock_weather.return_value = (False, False)
        mock_choices.return_value = [{"impacts": {}, "text": "Mocked Event"}]

        # We are at stop 9 (Dummy Location 9)
        self.game.current_location_id = 9
        cache.set(self.cache_key, self.game, timeout=GAME_SESSION_TTL)

        response = self.client.post(
            reverse("take_action"),
            data=json.dumps({"action": "travel_flight"}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.OK)
        updated_game = cache.get(self.cache_key)

        self.assertTrue(updated_game.is_won)

        data = json.loads(response.content)
        self.assertIn("VICTORY", data.get("message", ""))
        self.assertIn("Dominica", data.get("message", ""))

    def test_submit_report_valid_and_validation(self) -> None:
        # 1. Valid report
        valid_res = self.client.post(
            reverse("submit_report"),
            data=json.dumps({"issue_type": "ui_bug", "user_note": "Button misaligned"}),
            content_type="application/json",
        )
        self.assertEqual(valid_res.status_code, HTTPStatus.OK)
        self.assertEqual(ReportedIssue.objects.count(), 1)

        # 2. Invalid issue_type rejected
        invalid_type_res = self.client.post(
            reverse("submit_report"),
            data=json.dumps({"issue_type": "sql_injection", "user_note": "Test note"}),
            content_type="application/json",
        )
        self.assertEqual(invalid_type_res.status_code, HTTPStatus.BAD_REQUEST)

        # 3. Empty note rejected
        empty_note_res = self.client.post(
            reverse("submit_report"),
            data=json.dumps({"issue_type": "other", "user_note": "   "}),
            content_type="application/json",
        )
        self.assertEqual(empty_note_res.status_code, HTTPStatus.BAD_REQUEST)

        # 4. Over-length note rejected
        long_note_res = self.client.post(
            reverse("submit_report"),
            data=json.dumps(
                {"issue_type": "other", "user_note": "x" * (MAX_REPORT_NOTE_LENGTH + 1)}
            ),
            content_type="application/json",
        )
        self.assertEqual(long_note_res.status_code, HTTPStatus.BAD_REQUEST)

    def test_submit_report_rate_limiting(self) -> None:
        cache.set(
            f"{CACHE_KEY_REPORT_RATE_PREFIX}127.0.0.1",
            REPORT_RATE_LIMIT_MAX,
            timeout=REPORT_RATE_LIMIT_WINDOW,
        )
        # Spoofing X-Forwarded-For must NOT bypass rate limiting
        rate_limited_res = self.client.post(
            reverse("submit_report"),
            data=json.dumps({"issue_type": "typo", "user_note": "Rate limited note"}),
            content_type="application/json",
            HTTP_X_FORWARDED_FOR="203.0.113.99",
        )
        self.assertEqual(rate_limited_res.status_code, HTTPStatus.TOO_MANY_REQUESTS)

    @patch("game.views.process_turn", side_effect=RuntimeError("secret internal trace"))
    def test_take_action_hides_internal_exception_and_rejects_bad_json(
        self, _mock_turn: MagicMock
    ) -> None:
        bad_json = self.client.post(
            reverse("take_action"),
            data="{not-json",
            content_type="application/json",
        )
        self.assertEqual(bad_json.status_code, HTTPStatus.BAD_REQUEST)

        err_res = self.client.post(
            reverse("take_action"),
            data=json.dumps({"action": "rest"}),
            content_type="application/json",
        )
        self.assertEqual(err_res.status_code, HTTPStatus.INTERNAL_SERVER_ERROR)
        self.assertNotIn("secret internal trace", err_res.content.decode())

    @override_settings(DISCORD_WEBHOOK_URL="https://discord.example.com/svt-webhook")
    @patch("game.models.urllib.request.urlopen")
    def test_report_webhook_disables_mentions(self, mock_urlopen: MagicMock) -> None:
        mock_resp = MagicMock()
        mock_resp.__enter__.return_value = mock_resp
        mock_urlopen.return_value = mock_resp

        issue = ReportedIssue.objects.create(
            issue_type="ui_bug", user_note="Ping @everyone test"
        )
        self.assertTrue(issue.send_notifications())
        req = mock_urlopen.call_args.args[0]
        sent = json.loads(req.data.decode("utf-8"))
        self.assertEqual(sent["allowed_mentions"], {"parse": []})

    def test_load_islands_is_idempotent_and_preserves_player_sessions(self) -> None:
        cache.set(CACHE_KEY_TOTAL_STOPS, 999, timeout=REPORT_RATE_LIMIT_WINDOW)
        cache.set(self.cache_key, self.game, timeout=REPORT_RATE_LIMIT_WINDOW)

        call_command("load_islands")
        call_command("load_islands")

        self.assertEqual(Location.objects.count(), 10)
        self.assertIsNone(cache.get(CACHE_KEY_TOTAL_STOPS))
        # Active player session must survive load_islands
        self.assertIsNotNone(cache.get(self.cache_key))

    @patch("game.services.weather.random.random", side_effect=[0.01, 0.99])
    @patch("game.services.weather.urllib.request.urlopen")
    def test_marine_weather_caches_raw_wave_height_not_rng(
        self, mock_urlopen: MagicMock, _mock_random: MagicMock
    ) -> None:
        mock_resp = MagicMock()
        mock_resp.__enter__.return_value = mock_resp
        mock_resp.read.return_value = json.dumps({"current": {"wave_height": 1.2}}).encode()
        mock_urlopen.return_value = mock_resp

        first_rough, first_wave = check_marine_conditions(15.41, -61.37)
        second_rough, second_wave = check_marine_conditions(15.41, -61.37)

        self.assertEqual(mock_urlopen.call_count, 1)
        self.assertEqual(first_wave, 1.2)
        self.assertEqual(second_wave, 1.2)
        self.assertTrue(first_rough)
        self.assertFalse(second_rough)

    @patch("game.services.weather.random.random", side_effect=[0.01, 0.01, 0.99, 0.99])
    @patch("game.services.weather.urllib.request.urlopen")
    def test_aviation_weather_caches_raw_metrics_not_rng(
        self, mock_urlopen: MagicMock, _mock_random: MagicMock
    ) -> None:
        mock_resp = MagicMock()
        mock_resp.__enter__.return_value = mock_resp
        mock_resp.read.return_value = json.dumps(
            {"current_weather": {"weathercode": 1, "windspeed": 5.0}}
        ).encode()
        mock_urlopen.return_value = mock_resp

        first_storm, first_turb = check_aviation_conditions(15.41, -61.37)
        second_storm, second_turb = check_aviation_conditions(15.41, -61.37)

        self.assertEqual(mock_urlopen.call_count, 1)
        self.assertEqual((first_storm, first_turb), (True, True))
        self.assertEqual((second_storm, second_turb), (False, False))

    def test_apply_impacts_warns_on_unknown_attribute(self) -> None:
        with self.assertLogs("game.engine.state", level="WARNING") as captured:
            self.game.apply_impacts({"cash": -50, "nonexistent_stat": 10})

        self.assertEqual(self.game.cash, 2450)
        self.assertTrue(
            any("nonexistent_stat" in msg for msg in captured.output)
        )

    def test_static_metadata_cache_uses_finite_ttl(self) -> None:
        cache.clear()
        with patch.object(
            cache, "get_or_set", wraps=cache.get_or_set
        ) as mock_get_or_set:
            state = CacheGameState(current_location_id=1)
            loc = get_cached_location(1)

        self.assertEqual(state.total_stops, 10)
        self.assertIsNotNone(loc)

        timeouts_by_key = {
            call.args[0]: call.kwargs.get("timeout")
            for call in mock_get_or_set.call_args_list
        }
        self.assertEqual(
            timeouts_by_key[CACHE_KEY_TOTAL_STOPS], STATIC_DATA_CACHE_TTL
        )
        self.assertEqual(
            timeouts_by_key[CACHE_KEY_CASH_REWARDS], STATIC_DATA_CACHE_TTL
        )
        self.assertEqual(
            timeouts_by_key[f"{CACHE_KEY_LOCATION_PREFIX}1"],
            STATIC_DATA_CACHE_TTL,
        )
