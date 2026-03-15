import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

from werkzeug.security import check_password_hash, generate_password_hash

import app as app_module


def compact_sql(query):
    return " ".join(query.split())


class FakeCursor:
    def __init__(self, fetchone_results=None):
        self.fetchone_results = list(fetchone_results or [])
        self.executed = []
        self.closed = False

    def execute(self, query, params=None):
        self.executed.append((compact_sql(query), params))

    def fetchone(self):
        if self.fetchone_results:
            return self.fetchone_results.pop(0)
        return None

    def close(self):
        self.closed = True


class FakeConnection:
    def __init__(self, cursor):
        self.cursor = cursor
        self.commit_count = 0
        self.rollback_count = 0
        self.closed = False

    def commit(self):
        self.commit_count += 1

    def rollback(self):
        self.rollback_count += 1

    def close(self):
        self.closed = True


class AppSmokeTests(unittest.TestCase):
    def setUp(self):
        app_module.app.config.update(TESTING=True, SECRET_KEY="test-secret")
        self.client = app_module.app.test_client()
        self.expiry_patcher = patch.object(
            app_module,
            "safe_mark_expired_donations",
            return_value=None,
        )
        self.expiry_patcher.start()
        self.addCleanup(self.expiry_patcher.stop)

    def login_as(self, user_id):
        with self.client.session_transaction() as session_state:
            session_state["user_id"] = user_id

    def assert_redirect_to(self, response, path):
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.headers["Location"].endswith(path))

    @staticmethod
    def build_user(user_id, role, full_name):
        return {
            "id": user_id,
            "full_name": full_name,
            "email": f"{role}{user_id}@example.com",
            "phone": "1234567890",
            "role": role,
            "organization_name": None,
            "address": "Main Street",
            "created_at": None,
        }

    def test_index_renders_with_stats(self):
        with patch.object(app_module, "fetch_one") as mock_fetch_one:
            mock_fetch_one.side_effect = [
                {
                    "total_donations": 12,
                    "total_meals": 180,
                    "delivered_meals": 150,
                },
                {"total": 7},
            ]

            response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        page = response.get_data(as_text=True)
        self.assertIn("Local Food Donation App", page)
        self.assertIn("180", page)
        self.assertIn("150", page)

    def test_register_success_normalizes_inputs(self):
        with patch.object(app_module, "fetch_one", return_value=None), patch.object(
            app_module,
            "execute_query",
        ) as mock_execute_query:
            response = self.client.post(
                "/register",
                data={
                    "full_name": "  Alice Donor  ",
                    "email": "  DONOR@EXAMPLE.COM ",
                    "phone": "1234567890",
                    "organization_name": "",
                    "address": "  Main Street  ",
                    "role": "donor",
                    "password": " secret123 ",
                    "confirm_password": "secret123",
                },
                follow_redirects=True,
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn("Registration successful", response.get_data(as_text=True))

        _, params = mock_execute_query.call_args.args
        self.assertEqual(params[0], "Alice Donor")
        self.assertEqual(params[1], "donor@example.com")
        self.assertEqual(params[2], "1234567890")
        self.assertTrue(check_password_hash(params[3], "secret123"))
        self.assertEqual(params[4], "donor")
        self.assertIsNone(params[5])
        self.assertEqual(params[6], "Main Street")

    def test_login_redirects_to_role_dashboard(self):
        with patch.object(app_module, "fetch_one") as mock_fetch_one:
            mock_fetch_one.return_value = {
                "id": 21,
                "role": "donor",
                "password_hash": generate_password_hash("demo123"),
            }

            response = self.client.post(
                "/login",
                data={"email": "DONOR@example.com", "password": "demo123"},
            )

        self.assert_redirect_to(response, "/donor/dashboard")
        with self.client.session_transaction() as session_state:
            self.assertEqual(session_state["user_id"], 21)

    def test_dashboard_redirects_to_login_when_logged_out(self):
        response = self.client.get("/dashboard")

        self.assert_redirect_to(response, "/login")

    def test_donor_dashboard_renders_for_logged_in_donor(self):
        def fake_fetch_one(query, params=None):
            if "FROM users" in query:
                return {
                    "id": 9,
                    "full_name": "Alice Donor",
                    "email": "donor@example.com",
                    "phone": "1234567890",
                    "role": "donor",
                    "organization_name": None,
                    "address": "Main Street",
                    "created_at": None,
                }
            if "FROM donations" in query and "WHERE donor_id = %s" in query:
                return {
                    "total_donations": 1,
                    "active_donations": 1,
                    "delivered_meals": 0,
                }
            raise AssertionError(f"Unexpected fetch_one query: {query}")

        def fake_fetch_all(query, params=None):
            if "FROM donations d" in query:
                return []
            if "FROM requests r" in query:
                return []
            raise AssertionError(f"Unexpected fetch_all query: {query}")

        with patch.object(app_module, "fetch_one", side_effect=fake_fetch_one), patch.object(
            app_module,
            "fetch_all",
            side_effect=fake_fetch_all,
        ):
            with self.client.session_transaction() as session_state:
                session_state["user_id"] = 9

            response = self.client.get("/donor/dashboard")

        self.assertEqual(response.status_code, 200)
        page = response.get_data(as_text=True)
        self.assertIn("Donor Dashboard", page)
        self.assertIn("Alice Donor", page)
        self.assertIn("No donations posted yet", page)

    def test_post_donation_saves_clean_values_for_logged_in_donor(self):
        donor = self.build_user(9, "donor", "Alice Donor")
        self.login_as(donor["id"])

        with patch.object(app_module, "fetch_one", return_value=donor), patch.object(
            app_module,
            "execute_query",
        ) as mock_execute_query:
            response = self.client.post(
                "/donor/donation/new",
                data={
                    "food_name": "  Rice Boxes  ",
                    "meal_category": "breakfast",
                    "food_features": ["freshly_cooked", "high_protein"],
                    "quantity": " 10 trays ",
                    "meal_count": "25",
                    "pickup_time": "2026-03-16T10:00",
                    "expiry_time": "2026-03-16T13:30",
                    "location": "  Community Hall  ",
                    "description": "  Freshly packed lunch  ",
                },
            )

        self.assert_redirect_to(response, "/donor/dashboard")
        query, params = mock_execute_query.call_args.args
        self.assertIn("INSERT INTO donations", compact_sql(query))
        self.assertEqual(params[0], donor["id"])
        self.assertEqual(params[1], "Rice Boxes")
        self.assertEqual(params[2], "breakfast")
        self.assertEqual(params[3], "Freshly cooked, High protein")
        self.assertEqual(params[4], "10 trays")
        self.assertEqual(params[5], 25)
        self.assertEqual(params[6], datetime(2026, 3, 16, 10, 0))
        self.assertEqual(params[7], datetime(2026, 3, 16, 13, 30))
        self.assertEqual(params[8], "Community Hall")
        self.assertEqual(params[9], "Freshly packed lunch")

    def test_accept_donation_creates_request_and_delivery_for_ngo(self):
        ngo = self.build_user(14, "ngo", "Helping Hands")
        donation = {
            "id": 7,
            "food_name": "Rice Boxes",
            "description": "Fresh meals from donor",
            "quantity": "15 trays",
            "location": "Central Kitchen",
            "meal_count": 120,
            "expiry_time": datetime.now() + timedelta(hours=4),
            "status": "available",
        }
        cursor = FakeCursor(fetchone_results=[donation])
        connection = FakeConnection(cursor)
        self.login_as(ngo["id"])

        with patch.object(app_module, "fetch_one", return_value=ngo), patch.object(
            app_module,
            "get_connection",
            return_value=connection,
        ), patch.object(app_module, "get_cursor", return_value=cursor), patch.object(
            app_module,
            "insert_with_cursor",
            return_value=55,
        ) as mock_insert:
            response = self.client.post("/ngo/donations/7/accept")

        self.assert_redirect_to(response, "/ngo/dashboard")
        self.assertEqual(connection.commit_count, 1)
        self.assertEqual(connection.rollback_count, 0)
        self.assertTrue(cursor.closed)
        self.assertTrue(connection.closed)
        self.assertEqual(
            cursor.executed[0],
            ("SELECT * FROM donations WHERE id = %s FOR UPDATE", (7,)),
        )
        insert_args = mock_insert.call_args.args
        self.assertIs(insert_args[0], cursor)
        self.assertIn("INSERT INTO requests", compact_sql(insert_args[1]))
        self.assertEqual(
            insert_args[2],
            (
                7,
                ngo["id"],
                "Collection for Rice Boxes",
                "Fresh meals from donor",
                "15 trays",
                "Central Kitchen",
                "high",
            ),
        )
        self.assertEqual(
            cursor.executed[1],
            ("INSERT INTO deliveries (request_id, pickup_status) VALUES (%s, 'open')", (55,)),
        )
        self.assertEqual(
            cursor.executed[2],
            (
                "UPDATE donations SET status = 'accepted', accepted_ngo_id = %s, requested_at = NOW() WHERE id = %s",
                (ngo["id"], 7),
            ),
        )

    def test_mark_collected_updates_request_and_donation_for_ngo(self):
        ngo = self.build_user(14, "ngo", "Helping Hands")
        cursor = FakeCursor(fetchone_results=[{"id": 88, "donation_id": 7}])
        connection = FakeConnection(cursor)
        self.login_as(ngo["id"])

        with patch.object(app_module, "fetch_one", return_value=ngo), patch.object(
            app_module,
            "get_connection",
            return_value=connection,
        ), patch.object(app_module, "get_cursor", return_value=cursor):
            response = self.client.post("/ngo/requests/88/collect")

        self.assert_redirect_to(response, "/ngo/dashboard")
        self.assertEqual(connection.commit_count, 1)
        self.assertEqual(connection.rollback_count, 0)
        self.assertEqual(
            cursor.executed[0],
            (
                "SELECT r.id, r.donation_id FROM requests r WHERE r.id = %s AND r.ngo_id = %s AND r.request_type = 'collection'",
                (88, ngo["id"]),
            ),
        )
        self.assertEqual(
            cursor.executed[1],
            ("UPDATE requests SET status = 'collected' WHERE id = %s", (88,)),
        )
        self.assertEqual(
            cursor.executed[2],
            ("UPDATE donations SET status = 'collected', collected_at = NOW() WHERE id = %s", (7,)),
        )

    def test_accept_delivery_assigns_current_volunteer(self):
        volunteer = self.build_user(31, "volunteer", "Riya Volunteer")
        cursor = FakeCursor(fetchone_results=[{"id": 12, "volunteer_id": None, "pickup_status": "open"}])
        connection = FakeConnection(cursor)
        self.login_as(volunteer["id"])

        with patch.object(app_module, "fetch_one", return_value=volunteer), patch.object(
            app_module,
            "get_connection",
            return_value=connection,
        ), patch.object(app_module, "get_cursor", return_value=cursor):
            response = self.client.post("/volunteer/deliveries/12/accept")

        self.assert_redirect_to(response, "/volunteer/dashboard")
        self.assertEqual(connection.commit_count, 1)
        self.assertEqual(connection.rollback_count, 0)
        self.assertEqual(
            cursor.executed[0],
            ("SELECT * FROM deliveries WHERE id = %s FOR UPDATE", (12,)),
        )
        self.assertEqual(
            cursor.executed[1],
            (
                "UPDATE deliveries SET volunteer_id = %s, pickup_status = 'assigned', accepted_at = NOW() WHERE id = %s",
                (volunteer["id"], 12),
            ),
        )

    def test_update_delivery_status_to_picked_up_updates_related_records(self):
        volunteer = self.build_user(31, "volunteer", "Riya Volunteer")
        cursor = FakeCursor(fetchone_results=[{"id": 12, "request_id": 55, "donation_id": 7}])
        connection = FakeConnection(cursor)
        self.login_as(volunteer["id"])

        with patch.object(app_module, "fetch_one", return_value=volunteer), patch.object(
            app_module,
            "get_connection",
            return_value=connection,
        ), patch.object(app_module, "get_cursor", return_value=cursor):
            response = self.client.post(
                "/volunteer/deliveries/12/update",
                data={
                    "pickup_status": "picked_up",
                    "delivery_notes": "  Reached donor  ",
                    "live_location": "  Community Hall Gate  ",
                },
            )

        self.assert_redirect_to(response, "/volunteer/dashboard")
        self.assertEqual(connection.commit_count, 1)
        self.assertEqual(connection.rollback_count, 0)
        self.assertEqual(
            cursor.executed[0],
            (
                "SELECT del.id, del.request_id, r.donation_id FROM deliveries del JOIN requests r ON del.request_id = r.id WHERE del.id = %s AND del.volunteer_id = %s",
                (12, volunteer["id"]),
            ),
        )
        self.assertEqual(
            cursor.executed[1],
            (
                "UPDATE deliveries SET pickup_status = %s, delivery_notes = %s, live_location = %s, location_updated_at = NOW() WHERE id = %s",
                ("picked_up", "Reached donor", "Community Hall Gate", 12),
            ),
        )
        self.assertEqual(
            cursor.executed[2],
            ("UPDATE requests SET status = 'collected' WHERE id = %s", (55,)),
        )
        self.assertEqual(
            cursor.executed[3],
            ("UPDATE donations SET status = 'collected' WHERE id = %s", (7,)),
        )

    def test_update_delivery_status_to_delivered_closes_request_and_donation(self):
        volunteer = self.build_user(31, "volunteer", "Riya Volunteer")
        cursor = FakeCursor(fetchone_results=[{"id": 12, "request_id": 55, "donation_id": 7}])
        connection = FakeConnection(cursor)
        self.login_as(volunteer["id"])

        with patch.object(app_module, "fetch_one", return_value=volunteer), patch.object(
            app_module,
            "get_connection",
            return_value=connection,
        ), patch.object(app_module, "get_cursor", return_value=cursor):
            response = self.client.post(
                "/volunteer/deliveries/12/update",
                data={
                    "pickup_status": "delivered",
                    "delivery_notes": "  Delivered to shelter  ",
                    "live_location": "  Shelter Entrance  ",
                },
            )

        self.assert_redirect_to(response, "/volunteer/dashboard")
        self.assertEqual(connection.commit_count, 1)
        self.assertEqual(connection.rollback_count, 0)
        self.assertEqual(
            cursor.executed[1],
            (
                "UPDATE deliveries SET pickup_status = %s, delivery_notes = %s, live_location = %s, location_updated_at = NOW(), delivered_at = NOW() WHERE id = %s",
                ("delivered", "Delivered to shelter", "Shelter Entrance", 12),
            ),
        )
        self.assertEqual(
            cursor.executed[2],
            ("UPDATE requests SET status = 'closed' WHERE id = %s", (55,)),
        )
        self.assertEqual(
            cursor.executed[3],
            ("UPDATE donations SET status = 'delivered' WHERE id = %s", (7,)),
        )

    def test_admin_dashboard_renders_summary_for_logged_in_admin(self):
        admin = self.build_user(1, "admin", "Admin User")

        def fake_fetch_one(query, params=None):
            normalized_query = compact_sql(query)
            if "FROM users WHERE id = %s" in normalized_query:
                return admin
            if "AS total_users" in normalized_query:
                return {
                    "total_users": 4,
                    "total_donors": 1,
                    "total_ngos": 1,
                    "total_volunteers": 1,
                }
            if "AS total_donations" in normalized_query and "WHERE status <> 'removed'" in normalized_query:
                return {
                    "total_donations": 2,
                    "total_meals": 140,
                    "delivered_donations": 1,
                }
            raise AssertionError(f"Unexpected fetch_one query: {query}")

        def fake_fetch_all(query, params=None):
            normalized_query = compact_sql(query)
            if "SELECT id, full_name, email, phone, role, organization_name, created_at FROM users" in normalized_query:
                return [
                    {
                        "id": 9,
                        "full_name": "Alice Donor",
                        "email": "donor@example.com",
                        "phone": "1234567890",
                        "role": "donor",
                        "organization_name": None,
                        "created_at": None,
                    }
                ]
            if "FROM donations d JOIN users u ON d.donor_id = u.id" in normalized_query:
                return [
                    {
                        "id": 7,
                        "food_name": "Rice Boxes",
                        "location": "Community Hall",
                        "donor_name": "Alice Donor",
                        "status": "available",
                        "meal_count": 25,
                    }
                ]
            raise AssertionError(f"Unexpected fetch_all query: {query}")

        self.login_as(admin["id"])

        with patch.object(app_module, "fetch_one", side_effect=fake_fetch_one), patch.object(
            app_module,
            "fetch_all",
            side_effect=fake_fetch_all,
        ):
            response = self.client.get("/admin/dashboard")

        self.assertEqual(response.status_code, 200)
        page = response.get_data(as_text=True)
        self.assertIn("Admin Panel", page)
        self.assertIn("System Overview", page)
        self.assertIn("Registered Donors", page)
        self.assertIn("Rice Boxes", page)

    def test_remove_donation_marks_record_removed_for_admin(self):
        admin = self.build_user(1, "admin", "Admin User")
        self.login_as(admin["id"])

        with patch.object(app_module, "fetch_one", return_value=admin), patch.object(
            app_module,
            "execute_query",
        ) as mock_execute_query:
            response = self.client.post("/admin/donations/7/remove")

        self.assert_redirect_to(response, "/admin/dashboard")
        self.assertEqual(
            mock_execute_query.call_args.args,
            ("UPDATE donations SET status = 'removed' WHERE id = %s", (7,)),
        )

    def test_firebase_login_returns_503_when_server_side_config_is_missing(self):
        with patch.object(app_module, "is_firebase_admin_configured", return_value=False):
            response = self.client.post("/auth/firebase-login", json={"idToken": "demo-token"})

        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.get_json(),
            {"error": "Firebase Admin is not configured on the server."},
        )


if __name__ == "__main__":
    unittest.main()
