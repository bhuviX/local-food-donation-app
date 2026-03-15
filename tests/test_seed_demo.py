import unittest
from datetime import datetime
from unittest.mock import patch

import seed_demo


def compact_sql(query):
    return " ".join(query.split())


class FakeCursor:
    def __init__(self):
        self.executed = []

    def execute(self, query, params=None):
        self.executed.append((compact_sql(query), params))


class SeedDemoTests(unittest.TestCase):
    def test_ensure_demo_schema_adds_meal_and_location_columns(self):
        cursor = FakeCursor()

        seed_demo.ensure_demo_schema(cursor)

        self.assertEqual(
            cursor.executed,
            [
                ("ALTER TABLE donations ADD COLUMN IF NOT EXISTS meal_category VARCHAR(30) NOT NULL DEFAULT 'mixed'", None),
                ("ALTER TABLE donations ADD COLUMN IF NOT EXISTS food_features VARCHAR(255) NULL", None),
                ("ALTER TABLE deliveries ADD COLUMN IF NOT EXISTS live_location VARCHAR(255) NULL", None),
                ("ALTER TABLE deliveries ADD COLUMN IF NOT EXISTS location_updated_at TIMESTAMP NULL", None),
            ],
        )

    def test_reset_database_uses_postgres_truncate(self):
        cursor = FakeCursor()

        with patch.object(seed_demo, "DATABASE_PROVIDER", "postgres"):
            seed_demo.reset_database(cursor)

        self.assertEqual(
            cursor.executed,
            [("TRUNCATE TABLE deliveries, requests, donations, users RESTART IDENTITY CASCADE", None)],
        )

    def test_reset_database_uses_mysql_fk_toggle_and_truncates(self):
        cursor = FakeCursor()

        with patch.object(seed_demo, "DATABASE_PROVIDER", "mysql"):
            seed_demo.reset_database(cursor)

        self.assertEqual(
            cursor.executed,
            [
                ("SET FOREIGN_KEY_CHECKS = 0", None),
                ("TRUNCATE TABLE deliveries", None),
                ("TRUNCATE TABLE requests", None),
                ("TRUNCATE TABLE donations", None),
                ("TRUNCATE TABLE users", None),
                ("SET FOREIGN_KEY_CHECKS = 1", None),
            ],
        )

    def test_seed_demo_state_creates_expected_summary_and_records(self):
        cursor = FakeCursor()
        fixed_now = datetime(2026, 3, 15, 12, 0)

        with patch.object(seed_demo, "generate_password_hash", return_value="hashed-demo"), patch.object(
            seed_demo,
            "insert_with_cursor",
            side_effect=range(1, 16),
        ) as mock_insert:
            summary = seed_demo.seed_demo_state(cursor, now=fixed_now)

        self.assertEqual(
            summary,
            {
                "users": 4,
                "donations": 4,
                "requests": 4,
                "deliveries": 3,
            },
        )
        self.assertEqual(mock_insert.call_count, 15)

        user_params = [
            call.args[2]
            for call in mock_insert.call_args_list
            if "INSERT INTO users" in compact_sql(call.args[1])
        ]
        self.assertEqual(len(user_params), 4)
        self.assertTrue(all(params[3] == "hashed-demo" for params in user_params))

        donation_params = [
            call.args[2]
            for call in mock_insert.call_args_list
            if "INSERT INTO donations" in compact_sql(call.args[1])
        ]
        self.assertEqual(len(donation_params), 4)
        self.assertEqual(donation_params[0][2], "Fresh Fruit Boxes")
        self.assertEqual(donation_params[0][3], "fruits")
        self.assertEqual(donation_params[0][4], "Fruit box, Healthy option, Ready to eat")
        self.assertEqual(donation_params[0][11], "available")
        self.assertEqual(donation_params[1][2], "Packed Dinner Boxes")
        self.assertEqual(donation_params[1][3], "dinner")
        self.assertEqual(donation_params[1][11], "accepted")
        self.assertEqual(donation_params[2][2], "Breakfast Meal Packs")
        self.assertEqual(donation_params[2][3], "breakfast")
        self.assertEqual(donation_params[2][11], "collected")
        self.assertEqual(donation_params[3][2], "Festival Lunch Packets")
        self.assertEqual(donation_params[3][3], "lunch")
        self.assertEqual(donation_params[3][11], "delivered")

        request_params = [
            call.args[2]
            for call in mock_insert.call_args_list
            if "INSERT INTO requests" in compact_sql(call.args[1])
        ]
        self.assertEqual(len(request_params), 4)
        self.assertEqual(request_params[-1][2], "emergency")
        self.assertEqual(request_params[-1][7], "pending")
        self.assertEqual(request_params[-1][8], "urgent")

        delivery_params = [
            call.args[2]
            for call in mock_insert.call_args_list
            if "INSERT INTO deliveries" in compact_sql(call.args[1])
        ]
        self.assertEqual(len(delivery_params), 3)
        self.assertEqual(delivery_params[0][1], None)
        self.assertEqual(delivery_params[0][2], "open")
        self.assertIsNone(delivery_params[0][3])
        self.assertEqual(delivery_params[1][2], "on_the_way")
        self.assertEqual(delivery_params[1][3], "MG Road Signal, 8 minutes away")
        self.assertEqual(delivery_params[2][2], "delivered")
        self.assertEqual(delivery_params[2][3], "Hope Foundation shelter reception")


if __name__ == "__main__":
    unittest.main()
