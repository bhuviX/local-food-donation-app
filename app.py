import os
import secrets
from datetime import datetime
from functools import wraps

from flask import Flask, flash, g, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from db import (
    DatabaseError,
    execute_query,
    fetch_all,
    fetch_one,
    get_connection,
    get_cursor,
    insert_record,
    insert_with_cursor,
)
from firebase_auth_utils import (
    get_firebase_web_config,
    is_firebase_admin_configured,
    is_firebase_web_configured,
    verify_firebase_token,
)

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "local-food-donation-secret-key")
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = os.getenv("VERCEL") == "1" or os.getenv("FLASK_ENV") == "production"

MEAL_CATEGORY_OPTIONS = [
    ("breakfast", "Breakfast"),
    ("lunch", "Lunch"),
    ("dinner", "Dinner"),
    ("fruits", "Fruits"),
    ("snacks", "Snacks"),
    ("beverages", "Beverages"),
    ("mixed", "Mixed Meals"),
]
MEAL_CATEGORY_LABELS = dict(MEAL_CATEGORY_OPTIONS)
MEAL_FEATURE_OPTIONS = [
    ("freshly_cooked", "Freshly cooked"),
    ("ready_to_eat", "Ready to eat"),
    ("fruit_box", "Fruit box"),
    ("healthy_option", "Healthy option"),
    ("kid_friendly", "Kid friendly"),
    ("high_protein", "High protein"),
    ("low_spice", "Low spice"),
    ("festive_special", "Festive special"),
]
MEAL_FEATURE_LABELS = dict(MEAL_FEATURE_OPTIONS)


def login_required(view_function):
    @wraps(view_function)
    def wrapped_view(*args, **kwargs):
        if not session.get("user_id") or not g.user:
            session.clear()
            flash("Please login first.", "warning")
            return redirect(url_for("login"))
        return view_function(*args, **kwargs)

    return wrapped_view


def role_required(*allowed_roles):
    def decorator(view_function):
        @wraps(view_function)
        @login_required
        def wrapped_view(*args, **kwargs):
            if g.user["role"] not in allowed_roles:
                flash("You are not allowed to access that page.", "danger")
                return redirect(url_for("dashboard"))
            return view_function(*args, **kwargs)

        return wrapped_view

    return decorator


def parse_datetime(value):
    return datetime.strptime(value, "%Y-%m-%dT%H:%M")


def normalize_meal_category(value):
    normalized_value = (value or "").strip().lower()
    if normalized_value in MEAL_CATEGORY_LABELS:
        return normalized_value
    return "mixed"


def normalize_food_features(values):
    selected_values = {value.strip() for value in (values or []) if value.strip()}
    selected_labels = [
        label for key, label in MEAL_FEATURE_OPTIONS if key in selected_values
    ]
    return ", ".join(selected_labels)


def safe_run_startup_migrations():
    migration_queries = [
        """
        ALTER TABLE users
        ADD COLUMN IF NOT EXISTS auth_provider VARCHAR(20) NOT NULL DEFAULT 'local'
        """,
        """
        ALTER TABLE users
        ADD COLUMN IF NOT EXISTS google_uid VARCHAR(255) NULL
        """,
        """
        ALTER TABLE donations
        ADD COLUMN IF NOT EXISTS meal_category VARCHAR(30) NOT NULL DEFAULT 'mixed'
        """,
        """
        ALTER TABLE donations
        ADD COLUMN IF NOT EXISTS food_features VARCHAR(255) NULL
        """,
        """
        ALTER TABLE deliveries
        ADD COLUMN IF NOT EXISTS live_location VARCHAR(255) NULL
        """,
        """
        ALTER TABLE deliveries
        ADD COLUMN IF NOT EXISTS location_updated_at TIMESTAMP NULL
        """,
    ]

    for query in migration_queries:
        try:
            execute_query(query)
        except DatabaseError:
            pass


safe_run_startup_migrations()


def safe_mark_expired_donations():
    try:
        execute_query(
            """
            UPDATE donations
            SET status = 'expired'
            WHERE status IN ('available', 'accepted')
              AND expiry_time < NOW()
            """
        )
    except DatabaseError:
        pass


def get_dashboard_route(role):
    routes = {
        "donor": "donor_dashboard",
        "ngo": "ngo_dashboard",
        "volunteer": "volunteer_dashboard",
        "admin": "admin_dashboard",
    }
    return routes.get(role, "index")


@app.template_filter("format_datetime")
def format_datetime(value):
    if not value:
        return "-"
    if isinstance(value, str):
        return value
    return value.strftime("%d %b %Y, %I:%M %p")


@app.template_filter("meal_category_label")
def meal_category_label(value):
    return MEAL_CATEGORY_LABELS.get((value or "").strip().lower(), "Mixed Meals")


@app.template_filter("feature_list")
def feature_list(value):
    if not value:
        return []
    return [item.strip() for item in str(value).split(",") if item.strip()]


@app.before_request
def load_logged_in_user():
    g.user = None
    safe_mark_expired_donations()

    if session.get("user_id"):
        try:
            g.user = fetch_one(
                """
                SELECT id, full_name, email, phone, role, organization_name, address, created_at
                FROM users
                WHERE id = %s
                """,
                (session["user_id"],),
            )
        except DatabaseError:
            g.user = None


@app.route("/")
def index():
    stats = {
        "total_donations": 0,
        "total_meals": 0,
        "delivered_meals": 0,
        "volunteers": 0,
    }

    try:
        stats_row = fetch_one(
            """
            SELECT
                COUNT(*) AS total_donations,
                COALESCE(SUM(meal_count), 0) AS total_meals,
                COALESCE(SUM(CASE WHEN status = 'delivered' THEN meal_count ELSE 0 END), 0) AS delivered_meals
            FROM donations
            WHERE status <> 'removed'
            """
        )
        volunteer_row = fetch_one(
            "SELECT COUNT(*) AS total FROM users WHERE role = 'volunteer'"
        )
        stats.update(stats_row or {})
        stats["volunteers"] = volunteer_row["total"] if volunteer_row else 0
    except DatabaseError:
        pass

    return render_template("index.html", stats=stats)


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        organization_name = request.form.get("organization_name", "").strip()
        address = request.form.get("address", "").strip()
        role = request.form.get("role", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        normalized_password = password.strip()
        normalized_confirm_password = confirm_password.strip()

        if not all([full_name, email, phone, role, normalized_password, normalized_confirm_password]):
            flash("Please fill in all required fields.", "danger")
            return redirect(url_for("register"))

        if role not in ["donor", "ngo", "volunteer"]:
            flash("Please choose a valid role.", "danger")
            return redirect(url_for("register"))

        if normalized_password != normalized_confirm_password:
            flash("Passwords do not match. Re-enter both fields and avoid extra spaces or browser autofill.", "danger")
            return redirect(url_for("register"))

        try:
            existing_user = fetch_one("SELECT id FROM users WHERE email = %s", (email,))
            if existing_user:
                flash("This email is already registered.", "warning")
                return redirect(url_for("register"))

            execute_query(
                """
                INSERT INTO users (full_name, email, phone, password_hash, role, organization_name, address)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    full_name,
                    email,
                    phone,
                    generate_password_hash(normalized_password),
                    role,
                    organization_name or None,
                    address or None,
                ),
            )
            flash("Registration successful. Please login.", "success")
            return redirect(url_for("login"))
        except DatabaseError as error:
            flash(f"Registration failed: {error}", "danger")

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        try:
            user = fetch_one("SELECT * FROM users WHERE email = %s", (email,))
            if not user or not check_password_hash(user["password_hash"], password):
                flash("Invalid email or password.", "danger")
                return redirect(url_for("login"))

            session["user_id"] = user["id"]
            flash("Welcome back!", "success")
            return redirect(url_for(get_dashboard_route(user["role"])))
        except DatabaseError as error:
            flash(f"Login failed: {error}", "danger")

    return render_template(
        "login.html",
        firebase_config=get_firebase_web_config(),
        firebase_enabled=is_firebase_web_configured(),
    )


@app.route("/auth/firebase-login", methods=["POST"])
def firebase_login():
    if not is_firebase_admin_configured():
        return jsonify({"error": "Firebase Admin is not configured on the server."}), 503

    data = request.get_json(silent=True) or {}
    id_token = data.get("idToken", "")
    selected_role = data.get("role", "").strip().lower()

    if not id_token:
        return jsonify({"error": "Missing Firebase ID token."}), 400

    try:
        decoded_token = verify_firebase_token(id_token)
        email = (decoded_token.get("email") or "").strip().lower()
        full_name = (decoded_token.get("name") or email.split("@")[0]).strip()
        google_uid = decoded_token.get("uid")

        if not email or not google_uid:
            return jsonify({"error": "Google account data is incomplete."}), 400

        user = fetch_one(
            """
            SELECT *
            FROM users
            WHERE email = %s OR google_uid = %s
            LIMIT 1
            """,
            (email, google_uid),
        )

        if user:
            execute_query(
                """
                UPDATE users
                SET full_name = %s,
                    auth_provider = 'google',
                    google_uid = %s
                WHERE id = %s
                """,
                (full_name or user["full_name"], google_uid, user["id"]),
            )
            user_id = user["id"]
            role = user["role"]
        else:
            if selected_role not in ["donor", "ngo", "volunteer"]:
                return jsonify({"error": "Please choose a role for your first Google sign-in."}), 400

            created_user = insert_record(
                """
                INSERT INTO users (
                    full_name,
                    email,
                    phone,
                    password_hash,
                    role,
                    organization_name,
                    address,
                    auth_provider,
                    google_uid
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, 'google', %s)
                """,
                (
                    full_name,
                    email,
                    "",
                    generate_password_hash(f"google-{google_uid}-{secrets.token_urlsafe(16)}"),
                    selected_role,
                    None,
                    None,
                    google_uid,
                ),
            )
            user_id = created_user["lastrowid"]
            role = selected_role

        session["user_id"] = user_id
        return jsonify({"next": url_for(get_dashboard_route(role))})
    except Exception as error:
        return jsonify({"error": f"Google login failed: {error}"}), 400


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("index"))


@app.route("/dashboard")
@login_required
def dashboard():
    return redirect(url_for(get_dashboard_route(g.user["role"])))


@app.route("/donor/dashboard")
@role_required("donor")
def donor_dashboard():
    donations = fetch_all(
        """
        SELECT
            d.*,
            COALESCE(ngo.organization_name, ngo.full_name) AS ngo_name,
            vol.full_name AS volunteer_name,
            vol.phone AS volunteer_phone,
            del.pickup_status AS delivery_status,
            del.live_location AS volunteer_live_location,
            del.location_updated_at AS volunteer_location_updated_at
        FROM donations d
        LEFT JOIN users ngo ON d.accepted_ngo_id = ngo.id
        LEFT JOIN requests req
            ON req.donation_id = d.id
           AND req.request_type = 'collection'
        LEFT JOIN deliveries del ON del.request_id = req.id
        LEFT JOIN users vol ON del.volunteer_id = vol.id
        WHERE d.donor_id = %s
        ORDER BY d.created_at DESC
        """,
        (g.user["id"],),
    )

    stats = fetch_one(
        """
        SELECT
            COUNT(*) AS total_donations,
            COALESCE(SUM(CASE WHEN status IN ('available', 'accepted', 'collected') THEN 1 ELSE 0 END), 0) AS active_donations,
            COALESCE(SUM(CASE WHEN status = 'delivered' THEN meal_count ELSE 0 END), 0) AS delivered_meals
        FROM donations
        WHERE donor_id = %s
        """,
        (g.user["id"],),
    )

    emergency_requests = fetch_all(
        """
        SELECT
            r.*,
            COALESCE(u.organization_name, u.full_name) AS ngo_name
        FROM requests r
        JOIN users u ON r.ngo_id = u.id
        WHERE r.request_type = 'emergency'
          AND r.status = 'pending'
        ORDER BY
            CASE r.priority
                WHEN 'urgent' THEN 1
                WHEN 'high' THEN 2
                ELSE 3
            END,
            r.created_at DESC
        LIMIT 5
        """
    )

    return render_template(
        "donor_dashboard.html",
        donations=donations,
        stats=stats,
        emergency_requests=emergency_requests,
    )


@app.route("/donor/donation/new", methods=["GET", "POST"])
@role_required("donor")
def post_donation():
    if request.method == "POST":
        food_name = request.form.get("food_name", "").strip()
        meal_category = normalize_meal_category(request.form.get("meal_category", "mixed"))
        food_features = normalize_food_features(request.form.getlist("food_features"))
        quantity = request.form.get("quantity", "").strip()
        meal_count = request.form.get("meal_count", "").strip()
        pickup_time = request.form.get("pickup_time", "").strip()
        expiry_time = request.form.get("expiry_time", "").strip()
        location = request.form.get("location", "").strip()
        description = request.form.get("description", "").strip()

        if not all([food_name, quantity, meal_count, pickup_time, expiry_time, location]):
            flash("Please fill in all donation details.", "danger")
            return redirect(url_for("post_donation"))

        try:
            pickup_datetime = parse_datetime(pickup_time)
            expiry_datetime = parse_datetime(expiry_time)
            meal_count_value = int(meal_count)

            if meal_count_value < 1:
                flash("Meal count must be at least 1.", "danger")
                return redirect(url_for("post_donation"))

            if expiry_datetime <= pickup_datetime:
                flash("Expiry time should be after pickup time.", "danger")
                return redirect(url_for("post_donation"))

            execute_query(
                """
                INSERT INTO donations (
                    donor_id,
                    food_name,
                    meal_category,
                    food_features,
                    quantity,
                    meal_count,
                    pickup_time,
                    expiry_time,
                    location,
                    description
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    g.user["id"],
                    food_name,
                    meal_category,
                    food_features or None,
                    quantity,
                    meal_count_value,
                    pickup_datetime,
                    expiry_datetime,
                    location,
                    description or None,
                ),
            )
            flash("Donation posted successfully.", "success")
            return redirect(url_for("donor_dashboard"))
        except ValueError:
            flash("Please enter valid date, time, and meal count values.", "danger")
        except DatabaseError as error:
            flash(f"Could not save donation: {error}", "danger")

    return render_template(
        "post_donation.html",
        meal_category_options=MEAL_CATEGORY_OPTIONS,
        meal_feature_options=MEAL_FEATURE_OPTIONS,
    )


@app.route("/ngo/dashboard")
@role_required("ngo")
def ngo_dashboard():
    available_donations = fetch_all(
        """
        SELECT
            d.*,
            donor.full_name AS donor_name,
            donor.phone AS donor_phone,
            donor.organization_name AS donor_org
        FROM donations d
        JOIN users donor ON d.donor_id = donor.id
        WHERE d.status = 'available'
        ORDER BY d.created_at DESC
        """
    )

    accepted_requests = fetch_all(
        """
        SELECT
            r.id AS request_id,
            r.status AS request_status,
            r.priority,
            d.id AS donation_id,
            d.food_name,
            d.meal_category,
            d.food_features,
            d.quantity,
            d.meal_count,
            d.location,
            d.pickup_time,
            d.expiry_time,
            d.status AS donation_status,
            donor.full_name AS donor_name,
            donor.phone AS donor_phone,
            del.id AS delivery_id,
            del.pickup_status,
            del.live_location,
            del.location_updated_at,
            COALESCE(vol.full_name, 'Not assigned yet') AS volunteer_name,
            vol.phone AS volunteer_phone
        FROM requests r
        LEFT JOIN donations d ON r.donation_id = d.id
        LEFT JOIN users donor ON d.donor_id = donor.id
        LEFT JOIN deliveries del ON del.request_id = r.id
        LEFT JOIN users vol ON del.volunteer_id = vol.id
        WHERE r.ngo_id = %s
          AND r.request_type = 'collection'
        ORDER BY r.created_at DESC
        """,
        (g.user["id"],),
    )

    emergency_requests = fetch_all(
        """
        SELECT *
        FROM requests
        WHERE ngo_id = %s
          AND request_type = 'emergency'
        ORDER BY created_at DESC
        """,
        (g.user["id"],),
    )

    return render_template(
        "ngo_dashboard.html",
        available_donations=available_donations,
        accepted_requests=accepted_requests,
        emergency_requests=emergency_requests,
    )


@app.route("/ngo/donations/<int:donation_id>/accept", methods=["POST"])
@role_required("ngo")
def accept_donation(donation_id):
    connection = get_connection()
    cursor = get_cursor(connection)

    try:
        cursor.execute("SELECT * FROM donations WHERE id = %s FOR UPDATE", (donation_id,))
        donation = cursor.fetchone()

        if not donation:
            flash("Donation not found.", "danger")
            return redirect(url_for("ngo_dashboard"))

        if donation["expiry_time"] < datetime.now():
            cursor.execute(
                "UPDATE donations SET status = 'expired' WHERE id = %s",
                (donation_id,),
            )
            connection.commit()
            flash("That donation has already expired.", "warning")
            return redirect(url_for("ngo_dashboard"))

        if donation["status"] != "available":
            flash("This donation is no longer available.", "warning")
            return redirect(url_for("ngo_dashboard"))

        request_id = insert_with_cursor(
            cursor,
            """
            INSERT INTO requests (
                donation_id,
                ngo_id,
                request_type,
                title,
                details,
                quantity_needed,
                location,
                status,
                priority
            )
            VALUES (%s, %s, 'collection', %s, %s, %s, %s, 'accepted', %s)
            """,
            (
                donation_id,
                g.user["id"],
                f"Collection for {donation['food_name']}",
                donation["description"] or "Food collection accepted by NGO.",
                donation["quantity"],
                donation["location"],
                "high" if donation["meal_count"] >= 100 else "normal",
            ),
        )

        cursor.execute(
            "INSERT INTO deliveries (request_id, pickup_status) VALUES (%s, 'open')",
            (request_id,),
        )

        cursor.execute(
            """
            UPDATE donations
            SET status = 'accepted',
                accepted_ngo_id = %s,
                requested_at = NOW()
            WHERE id = %s
            """,
            (g.user["id"], donation_id),
        )

        connection.commit()
        flash("Donation accepted successfully. Volunteers can now see the delivery request.", "success")
    except DatabaseError as error:
        connection.rollback()
        flash(f"Could not accept donation: {error}", "danger")
    finally:
        cursor.close()
        connection.close()

    return redirect(url_for("ngo_dashboard"))


@app.route("/ngo/requests/<int:request_id>/collect", methods=["POST"])
@role_required("ngo")
def mark_collected(request_id):
    connection = get_connection()
    cursor = get_cursor(connection)

    try:
        cursor.execute(
            """
            SELECT r.id, r.donation_id
            FROM requests r
            WHERE r.id = %s
              AND r.ngo_id = %s
              AND r.request_type = 'collection'
            """,
            (request_id, g.user["id"]),
        )
        record = cursor.fetchone()

        if not record:
            flash("Request not found.", "danger")
            return redirect(url_for("ngo_dashboard"))

        cursor.execute(
            "UPDATE requests SET status = 'collected' WHERE id = %s",
            (request_id,),
        )
        cursor.execute(
            "UPDATE donations SET status = 'collected', collected_at = NOW() WHERE id = %s",
            (record["donation_id"],),
        )
        connection.commit()
        flash("Food marked as collected.", "success")
    except DatabaseError as error:
        connection.rollback()
        flash(f"Could not update request: {error}", "danger")
    finally:
        cursor.close()
        connection.close()

    return redirect(url_for("ngo_dashboard"))


@app.route("/ngo/emergency-request", methods=["POST"])
@role_required("ngo")
def create_emergency_request():
    title = request.form.get("title", "").strip()
    quantity_needed = request.form.get("quantity_needed", "").strip()
    location = request.form.get("location", "").strip()
    priority = request.form.get("priority", "normal").strip().lower()
    details = request.form.get("details", "").strip()

    if not all([title, quantity_needed, location]):
        flash("Please fill in the emergency request form completely.", "danger")
        return redirect(url_for("ngo_dashboard"))

    if priority not in ["normal", "high", "urgent"]:
        priority = "normal"

    try:
        execute_query(
            """
            INSERT INTO requests (
                donation_id,
                ngo_id,
                request_type,
                title,
                details,
                quantity_needed,
                location,
                status,
                priority
            )
            VALUES (NULL, %s, 'emergency', %s, %s, %s, %s, 'pending', %s)
            """,
            (
                g.user["id"],
                title,
                details or "Emergency food assistance request.",
                quantity_needed,
                location,
                priority,
            ),
        )
        flash("Emergency request created successfully.", "success")
    except DatabaseError as error:
        flash(f"Could not create emergency request: {error}", "danger")

    return redirect(url_for("ngo_dashboard"))


@app.route("/volunteer/dashboard")
@role_required("volunteer")
def volunteer_dashboard():
    deliveries = fetch_all(
        """
        SELECT
            del.*,
            r.title,
            r.details,
            r.location AS request_location,
            r.status AS request_status,
            d.food_name,
            d.meal_category,
            d.food_features,
            d.quantity,
            d.meal_count,
            d.location AS donation_location,
            d.status AS donation_status,
            donor.full_name AS donor_name,
            donor.phone AS donor_phone,
            COALESCE(ngo.organization_name, ngo.full_name) AS ngo_name
        FROM deliveries del
        JOIN requests r ON del.request_id = r.id
        LEFT JOIN donations d ON r.donation_id = d.id
        LEFT JOIN users donor ON d.donor_id = donor.id
        JOIN users ngo ON r.ngo_id = ngo.id
        WHERE del.volunteer_id IS NULL
           OR del.volunteer_id = %s
        ORDER BY
            CASE del.pickup_status
                WHEN 'open' THEN 1
                WHEN 'assigned' THEN 2
                WHEN 'picked_up' THEN 3
                WHEN 'on_the_way' THEN 4
                ELSE 5
            END,
            del.created_at DESC
        """,
        (g.user["id"],),
    )

    stats = fetch_one(
        """
        SELECT
            COALESCE(SUM(CASE WHEN pickup_status = 'delivered' THEN 1 ELSE 0 END), 0) AS completed_deliveries,
            COALESCE(SUM(CASE WHEN pickup_status IN ('assigned', 'picked_up', 'on_the_way') THEN 1 ELSE 0 END), 0) AS active_deliveries
        FROM deliveries
        WHERE volunteer_id = %s
        """,
        (g.user["id"],),
    )

    top_volunteers = fetch_all(
        """
        SELECT
            u.full_name,
            COALESCE(u.organization_name, '-') AS organization_name,
            COUNT(del.id) AS completed_deliveries
        FROM users u
        LEFT JOIN deliveries del
            ON del.volunteer_id = u.id
           AND del.pickup_status = 'delivered'
        WHERE u.role = 'volunteer'
        GROUP BY u.id, u.full_name, u.organization_name
        ORDER BY completed_deliveries DESC, u.full_name ASC
        LIMIT 5
        """
    )

    return render_template(
        "volunteer_dashboard.html",
        deliveries=deliveries,
        stats=stats,
        top_volunteers=top_volunteers,
    )


@app.route("/volunteer/deliveries/<int:delivery_id>/accept", methods=["POST"])
@role_required("volunteer")
def accept_delivery(delivery_id):
    connection = get_connection()
    cursor = get_cursor(connection)

    try:
        cursor.execute("SELECT * FROM deliveries WHERE id = %s FOR UPDATE", (delivery_id,))
        delivery = cursor.fetchone()

        if not delivery:
            flash("Delivery request not found.", "danger")
            return redirect(url_for("volunteer_dashboard"))

        if delivery["volunteer_id"] and delivery["volunteer_id"] != g.user["id"]:
            flash("This delivery has already been assigned to another volunteer.", "warning")
            return redirect(url_for("volunteer_dashboard"))

        if delivery["pickup_status"] == "delivered":
            flash("This delivery is already completed.", "warning")
            return redirect(url_for("volunteer_dashboard"))

        cursor.execute(
            """
            UPDATE deliveries
            SET volunteer_id = %s,
                pickup_status = 'assigned',
                accepted_at = NOW()
            WHERE id = %s
            """,
            (g.user["id"], delivery_id),
        )
        connection.commit()
        flash("Delivery accepted. Please keep the status updated.", "success")
    except DatabaseError as error:
        connection.rollback()
        flash(f"Could not accept delivery: {error}", "danger")
    finally:
        cursor.close()
        connection.close()

    return redirect(url_for("volunteer_dashboard"))


@app.route("/volunteer/deliveries/<int:delivery_id>/update", methods=["POST"])
@role_required("volunteer")
def update_delivery_status(delivery_id):
    pickup_status = request.form.get("pickup_status", "").strip()
    delivery_notes = request.form.get("delivery_notes", "").strip()
    live_location = request.form.get("live_location", "").strip()

    if pickup_status not in ["picked_up", "on_the_way", "delivered"]:
        flash("Please choose a valid delivery status.", "danger")
        return redirect(url_for("volunteer_dashboard"))

    if not live_location:
        flash("Please share the delivery partner's current location.", "danger")
        return redirect(url_for("volunteer_dashboard"))

    connection = get_connection()
    cursor = get_cursor(connection)

    try:
        cursor.execute(
            """
            SELECT del.id, del.request_id, r.donation_id
            FROM deliveries del
            JOIN requests r ON del.request_id = r.id
            WHERE del.id = %s
              AND del.volunteer_id = %s
            """,
            (delivery_id, g.user["id"]),
        )
        record = cursor.fetchone()

        if not record:
            flash("You can only update your own deliveries.", "danger")
            return redirect(url_for("volunteer_dashboard"))

        if pickup_status == "delivered":
            cursor.execute(
                """
                UPDATE deliveries
                SET pickup_status = %s,
                    delivery_notes = %s,
                    live_location = %s,
                    location_updated_at = NOW(),
                    delivered_at = NOW()
                WHERE id = %s
                """,
                (pickup_status, delivery_notes or None, live_location, delivery_id),
            )
            cursor.execute(
                "UPDATE requests SET status = 'closed' WHERE id = %s",
                (record["request_id"],),
            )
            if record["donation_id"]:
                cursor.execute(
                    "UPDATE donations SET status = 'delivered' WHERE id = %s",
                    (record["donation_id"],),
                )
        else:
            cursor.execute(
                """
                UPDATE deliveries
                SET pickup_status = %s,
                    delivery_notes = %s,
                    live_location = %s,
                    location_updated_at = NOW()
                WHERE id = %s
                """,
                (pickup_status, delivery_notes or None, live_location, delivery_id),
            )
            if pickup_status == "picked_up":
                cursor.execute(
                    "UPDATE requests SET status = 'collected' WHERE id = %s",
                    (record["request_id"],),
                )
                if record["donation_id"]:
                    cursor.execute(
                        "UPDATE donations SET status = 'collected' WHERE id = %s",
                        (record["donation_id"],),
                    )

        connection.commit()
        flash("Delivery status updated successfully.", "success")
    except DatabaseError as error:
        connection.rollback()
        flash(f"Could not update delivery status: {error}", "danger")
    finally:
        cursor.close()
        connection.close()

    return redirect(url_for("volunteer_dashboard"))


@app.route("/leaderboard")
@login_required
def leaderboard():
    leaderboard_rows = fetch_all(
        """
        SELECT
            u.full_name,
            COALESCE(u.organization_name, '-') AS organization_name,
            COUNT(CASE WHEN del.pickup_status = 'delivered' THEN 1 END) AS completed_deliveries,
            COUNT(CASE WHEN del.pickup_status IN ('assigned', 'picked_up', 'on_the_way') THEN 1 END) AS active_deliveries
        FROM users u
        LEFT JOIN deliveries del ON del.volunteer_id = u.id
        WHERE u.role = 'volunteer'
        GROUP BY u.id, u.full_name, u.organization_name
        ORDER BY completed_deliveries DESC, active_deliveries DESC, u.full_name ASC
        """
    )
    return render_template("leaderboard.html", leaderboard_rows=leaderboard_rows)


@app.route("/impact-dashboard")
@login_required
def impact_dashboard():
    totals = fetch_one(
        """
        SELECT
            COUNT(*) AS total_donations,
            COALESCE(SUM(meal_count), 0) AS total_meals,
            COALESCE(SUM(CASE WHEN status = 'available' THEN 1 ELSE 0 END), 0) AS available_donations,
            COALESCE(SUM(CASE WHEN status = 'accepted' THEN 1 ELSE 0 END), 0) AS accepted_donations,
            COALESCE(SUM(CASE WHEN status = 'collected' THEN 1 ELSE 0 END), 0) AS collected_donations,
            COALESCE(SUM(CASE WHEN status = 'delivered' THEN 1 ELSE 0 END), 0) AS delivered_donations
        FROM donations
        WHERE status <> 'removed'
        """
    )

    role_counts = fetch_all(
        """
        SELECT role, COUNT(*) AS total
        FROM users
        GROUP BY role
        ORDER BY role ASC
        """
    )

    recent_donations = fetch_all(
        """
        SELECT
            d.food_name,
            d.meal_count,
            d.status,
            d.created_at,
            COALESCE(u.organization_name, u.full_name) AS donor_name
        FROM donations d
        JOIN users u ON d.donor_id = u.id
        WHERE d.status <> 'removed'
        ORDER BY d.created_at DESC
        LIMIT 6
        """
    )

    top_volunteer = fetch_one(
        """
        SELECT
            u.full_name,
            COUNT(del.id) AS deliveries_completed
        FROM users u
        LEFT JOIN deliveries del
            ON del.volunteer_id = u.id
           AND del.pickup_status = 'delivered'
        WHERE u.role = 'volunteer'
        GROUP BY u.id, u.full_name
        ORDER BY deliveries_completed DESC, u.full_name ASC
        LIMIT 1
        """
    )

    return render_template(
        "impact_dashboard.html",
        totals=totals,
        role_counts=role_counts,
        recent_donations=recent_donations,
        top_volunteer=top_volunteer,
    )


@app.route("/admin/dashboard")
@role_required("admin")
def admin_dashboard():
    stats = fetch_one(
        """
        SELECT
            COUNT(*) AS total_users,
            COALESCE(SUM(CASE WHEN role = 'donor' THEN 1 ELSE 0 END), 0) AS total_donors,
            COALESCE(SUM(CASE WHEN role = 'ngo' THEN 1 ELSE 0 END), 0) AS total_ngos,
            COALESCE(SUM(CASE WHEN role = 'volunteer' THEN 1 ELSE 0 END), 0) AS total_volunteers
        FROM users
        """
    )

    donation_stats = fetch_one(
        """
        SELECT
            COUNT(*) AS total_donations,
            COALESCE(SUM(meal_count), 0) AS total_meals,
            COALESCE(SUM(CASE WHEN status = 'delivered' THEN 1 ELSE 0 END), 0) AS delivered_donations
        FROM donations
        WHERE status <> 'removed'
        """
    )

    users = fetch_all(
        """
        SELECT id, full_name, email, phone, role, organization_name, created_at
        FROM users
        ORDER BY created_at DESC
        """
    )

    donations = fetch_all(
        """
        SELECT
            d.*,
            COALESCE(u.organization_name, u.full_name) AS donor_name
        FROM donations d
        JOIN users u ON d.donor_id = u.id
        ORDER BY d.created_at DESC
        """
    )

    return render_template(
        "admin_dashboard.html",
        stats=stats,
        donation_stats=donation_stats,
        users=users,
        donations=donations,
    )


@app.route("/admin/donations/<int:donation_id>/remove", methods=["POST"])
@role_required("admin")
def remove_donation(donation_id):
    try:
        execute_query(
            "UPDATE donations SET status = 'removed' WHERE id = %s",
            (donation_id,),
        )
        flash("Donation marked as removed.", "success")
    except DatabaseError as error:
        flash(f"Could not remove donation: {error}", "danger")

    return redirect(url_for("admin_dashboard"))


if __name__ == "__main__":
    app.run(
        host=os.getenv("FLASK_RUN_HOST", "127.0.0.1"),
        port=int(os.getenv("FLASK_RUN_PORT", "5000")),
        debug=os.getenv("FLASK_DEBUG", "0") == "1",
    )
