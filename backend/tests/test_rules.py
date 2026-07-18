import unittest

from app.services.rules import RuleValues, calculate_rise_rate, evaluate


RULES = RuleValues(
    watch_level_mm=40,
    close_level_mm=80,
    reopen_level_mm=20,
    rapid_rise_mm_min=30,
    close_eta_seconds=60,
    sensor_stale_seconds=5,
    video_stale_seconds=4,
)


class RuleEngineTests(unittest.TestCase):
    def test_rate_uses_time_not_sample_count(self):
        rate = calculate_rise_rate([(0, 10), (5, 15), (10, 20)])
        self.assertAlmostEqual(rate, 60.0)

    def test_close_waits_for_vehicle_clearance(self):
        result = evaluate(
            water_level_mm=85,
            history=[(0, 80), (5, 85)],
            sensor_age_seconds=0,
            vehicle_count=2,
            video_age_seconds=0,
            gate_state="OPEN",
            rules=RULES,
        )
        self.assertEqual(result.state, "EVACUATE")
        self.assertEqual(result.action, "CLEAR_VEHICLES")

    def test_tunnel_clear_requests_close(self):
        result = evaluate(
            water_level_mm=85,
            history=[(0, 80), (5, 85)],
            sensor_age_seconds=0,
            vehicle_count=0,
            video_age_seconds=0,
            gate_state="OPEN",
            rules=RULES,
        )
        self.assertEqual(result.state, "CLOSE_RECOMMENDED")

    def test_stale_sensor_disables_decision(self):
        result = evaluate(
            water_level_mm=50,
            history=[(0, 50)],
            sensor_age_seconds=8,
            vehicle_count=0,
            video_age_seconds=0,
            gate_state="OPEN",
            rules=RULES,
        )
        self.assertEqual(result.state, "DATA_ERROR")
        self.assertEqual(result.data_quality, "C")


if __name__ == "__main__":
    unittest.main()
