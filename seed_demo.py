from datetime import datetime, timedelta

from werkzeug.security import generate_password_hash

from db import DATABASE_PROVIDER, DatabaseError, get_connection, get_cursor, insert_with_cursor


DEMO_PASSWORD = "demo123"
DEMO_USERS = [
    {
        "label": "Admin",
        "full_name": "Admin User",
        "email": "admin@localfood.app",
        "phone": "9999999991",
        "role": "admin",
        "organization_name": "Local Food Donation App",
        "address": "Project Admin Office",
    },
    {
        "label": "Donor",
        "full_name": "Fresh Feast Restaurant",
        "email": "donor@localfood.app",
        "phone": "9999999992",
        "role": "donor",
        "organization_name": "Fresh Feast Restaurant",
        "address": "City Center",
    },
    {
        "label": "NGO",
        "full_name": "Hope Foundation",
        "email": "ngo@localfood.app",
        "phone": "9999999993",
        "role": "ngo",
        "organization_name": "Hope Foundation",
        "address": "Community Shelter Road",
    },
    {
        "label": "Volunteer",
        "full_name": "Volunteer One",
        "email": "volunteer@localfood.app",
        "phone": "9999999994",
        "role": "volunteer",
        "organization_name": "Community Helpers",
        "address": "Local Area",
    },
]


def ensure_demo_schema(cursor):
    migration_queries = [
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
        cursor.execute(query)


def reset_database(cursor):
    if DATABASE_PROVIDER == "postgres":
        cursor.execute("TRUNCATE TABLE deliveries, requests, donations, users RESTART IDENTITY CASCADE")
        return

    cursor.execute("SET FOREIGN_KEY_CHECKS = 0")
    try:
        for table_name in ("deliveries", "requests", "donations", "users"):
            cursor.execute(f"TRUNCATE TABLE {table_name}")
    finally:
        cursor.execute("SET FOREIGN_KEY_CHECKS = 1")


def create_user(cursor, user, password_hash):
    return insert_with_cursor(
        cursor,
        """
        INSERT INTO users (
            full_name,
            email,
            phone,
            password_hash,
            role,
            organization_name,
            address
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        (
            user["full_name"],
            user["email"],
            user["phone"],
            password_hash,
            user["role"],
            user["organization_name"],
            user["address"],
        ),
    )


def create_donation(
    cursor,
    donor_id,
    accepted_ngo_id,
    food_name,
    meal_category,
    food_features,
    quantity,
    meal_count,
    pickup_time,
    expiry_time,
    location,
    description,
    status,
    requested_at=None,
    collected_at=None,
):
    return insert_with_cursor(
        cursor,
        """
        INSERT INTO donations (
            donor_id,
            accepted_ngo_id,
            food_name,
            meal_category,
            food_features,
            quantity,
            meal_count,
            pickup_time,
            expiry_time,
            location,
            description,
            status,
            requested_at,
            collected_at
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            donor_id,
            accepted_ngo_id,
            food_name,
            meal_category,
            food_features,
            quantity,
            meal_count,
            pickup_time,
            expiry_time,
            location,
            description,
            status,
            requested_at,
            collected_at,
        ),
    )


def create_request(
    cursor,
    donation_id,
    ngo_id,
    request_type,
    title,
    details,
    quantity_needed,
    location,
    status,
    priority,
):
    return insert_with_cursor(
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
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            donation_id,
            ngo_id,
            request_type,
            title,
            details,
            quantity_needed,
            location,
            status,
            priority,
        ),
    )


def create_delivery(
    cursor,
    request_id,
    volunteer_id,
    pickup_status,
    live_location,
    delivery_notes,
    location_updated_at=None,
    accepted_at=None,
    delivered_at=None,
):
    return insert_with_cursor(
        cursor,
        """
        INSERT INTO deliveries (
            request_id,
            volunteer_id,
            pickup_status,
            live_location,
            delivery_notes,
            location_updated_at,
            accepted_at,
            delivered_at
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            request_id,
            volunteer_id,
            pickup_status,
            live_location,
            delivery_notes,
            location_updated_at,
            accepted_at,
            delivered_at,
        ),
    )


def seed_demo_state(cursor, now=None):
    timeline = (now or datetime.now()).replace(second=0, microsecond=0)
    password_hash = generate_password_hash(DEMO_PASSWORD)
    user_ids = {}

    for user in DEMO_USERS:
        user_ids[user["role"]] = create_user(cursor, user, password_hash)

    donor_id = user_ids["donor"]
    ngo_id = user_ids["ngo"]
    volunteer_id = user_ids["volunteer"]

    available_pickup = timeline + timedelta(hours=2)
    available_expiry = available_pickup + timedelta(hours=4)
    create_donation(
        cursor,
        donor_id=donor_id,
        accepted_ngo_id=None,
        food_name="Fresh Fruit Boxes",
        meal_category="fruits",
        food_features="Fruit box, Healthy option, Ready to eat",
        quantity="20 fruit boxes",
        meal_count=20,
        pickup_time=available_pickup,
        expiry_time=available_expiry,
        location="Fresh Feast Restaurant, City Center",
        description="Mixed banana, apple, and orange fruit boxes packed for same-day pickup.",
        status="available",
    )

    accepted_pickup = timeline + timedelta(hours=1)
    accepted_expiry = accepted_pickup + timedelta(hours=3)
    accepted_requested_at = timeline - timedelta(minutes=20)
    accepted_donation_id = create_donation(
        cursor,
        donor_id=donor_id,
        accepted_ngo_id=ngo_id,
        food_name="Packed Dinner Boxes",
        meal_category="dinner",
        food_features="Freshly cooked, High protein, Ready to eat",
        quantity="25 boxes",
        meal_count=25,
        pickup_time=accepted_pickup,
        expiry_time=accepted_expiry,
        location="Fresh Feast Restaurant Back Gate",
        description="Ready for volunteer pickup after NGO approval.",
        status="accepted",
        requested_at=accepted_requested_at,
    )
    accepted_request_id = create_request(
        cursor,
        donation_id=accepted_donation_id,
        ngo_id=ngo_id,
        request_type="collection",
        title="Collection for Packed Dinner Boxes",
        details="Pickup accepted by NGO and waiting for volunteer assignment.",
        quantity_needed="25 boxes",
        location="Fresh Feast Restaurant Back Gate",
        status="accepted",
        priority="high",
    )
    create_delivery(
        cursor,
        request_id=accepted_request_id,
        volunteer_id=None,
        pickup_status="open",
        live_location=None,
        delivery_notes=None,
    )

    active_pickup = timeline - timedelta(hours=1)
    active_expiry = timeline + timedelta(hours=2)
    active_requested_at = timeline - timedelta(hours=2)
    active_collected_at = timeline - timedelta(minutes=40)
    active_donation_id = create_donation(
        cursor,
        donor_id=donor_id,
        accepted_ngo_id=ngo_id,
        food_name="Breakfast Meal Packs",
        meal_category="breakfast",
        food_features="Freshly cooked, Kid friendly, Low spice",
        quantity="18 packs",
        meal_count=18,
        pickup_time=active_pickup,
        expiry_time=active_expiry,
        location="Community Hall Pickup Point",
        description="Collected and currently on the way to the NGO center.",
        status="collected",
        requested_at=active_requested_at,
        collected_at=active_collected_at,
    )
    active_request_id = create_request(
        cursor,
        donation_id=active_donation_id,
        ngo_id=ngo_id,
        request_type="collection",
        title="Collection for Breakfast Meal Packs",
        details="Volunteer already picked up the meal packs.",
        quantity_needed="18 packs",
        location="Community Hall Pickup Point",
        status="collected",
        priority="normal",
    )
    create_delivery(
        cursor,
        request_id=active_request_id,
        volunteer_id=volunteer_id,
        pickup_status="on_the_way",
        live_location="MG Road Signal, 8 minutes away",
        delivery_notes="Picked up from donor and heading to the NGO kitchen.",
        location_updated_at=timeline - timedelta(minutes=10),
        accepted_at=timeline - timedelta(hours=1),
    )

    delivered_pickup = timeline - timedelta(hours=5)
    delivered_expiry = timeline - timedelta(hours=2)
    delivered_requested_at = timeline - timedelta(hours=6)
    delivered_collected_at = timeline - timedelta(hours=4)
    delivered_donation_id = create_donation(
        cursor,
        donor_id=donor_id,
        accepted_ngo_id=ngo_id,
        food_name="Festival Lunch Packets",
        meal_category="lunch",
        food_features="Festive special, Freshly cooked, Ready to eat",
        quantity="40 packets",
        meal_count=40,
        pickup_time=delivered_pickup,
        expiry_time=delivered_expiry,
        location="Town Hall Event Exit",
        description="Successfully delivered to the shelter earlier today.",
        status="delivered",
        requested_at=delivered_requested_at,
        collected_at=delivered_collected_at,
    )
    delivered_request_id = create_request(
        cursor,
        donation_id=delivered_donation_id,
        ngo_id=ngo_id,
        request_type="collection",
        title="Collection for Festival Lunch Packets",
        details="Request completed and closed after delivery.",
        quantity_needed="40 packets",
        location="Town Hall Event Exit",
        status="closed",
        priority="high",
    )
    create_delivery(
        cursor,
        request_id=delivered_request_id,
        volunteer_id=volunteer_id,
        pickup_status="delivered",
        live_location="Hope Foundation shelter reception",
        delivery_notes="Delivered to Hope Foundation shelter reception.",
        location_updated_at=timeline - timedelta(hours=3, minutes=30),
        accepted_at=timeline - timedelta(hours=5, minutes=30),
        delivered_at=timeline - timedelta(hours=3, minutes=30),
    )

    create_request(
        cursor,
        donation_id=None,
        ngo_id=ngo_id,
        request_type="emergency",
        title="Need 30 extra dinner meals tonight",
        details="Shelter intake increased unexpectedly and extra meals are needed by 8 PM.",
        quantity_needed="30 meals",
        location="Hope Foundation Main Shelter",
        status="pending",
        priority="urgent",
    )

    return {
        "users": len(DEMO_USERS),
        "donations": 4,
        "requests": 4,
        "deliveries": 3,
    }


def print_summary(summary):
    print("Demo data reset complete.")
    print(f"Database provider: {DATABASE_PROVIDER}")
    print(
        "Seeded "
        f"{summary['users']} users, "
        f"{summary['donations']} donations, "
        f"{summary['requests']} requests, and "
        f"{summary['deliveries']} deliveries."
    )
    print("")
    print("Login credentials:")
    for user in DEMO_USERS:
        print(f"- {user['label']}: {user['email']} / {DEMO_PASSWORD}")
    print("")
    print("Demo-ready data includes:")
    print("- 1 fruits donation available for NGO acceptance")
    print("- 1 dinner donation waiting for volunteer pickup")
    print("- 1 breakfast delivery already on the way with live location")
    print("- 1 completed lunch delivery for leaderboard and impact stats")
    print("- 1 urgent emergency NGO request")


def main():
    print("Resetting project data and seeding demo records...")
    connection = get_connection()
    cursor = get_cursor(connection, dictionary=False)

    try:
        ensure_demo_schema(cursor)
        reset_database(cursor)
        summary = seed_demo_state(cursor)
        connection.commit()
    except DatabaseError as error:
        connection.rollback()
        print(f"Could not reset demo data: {error}")
        raise SystemExit(1)
    finally:
        cursor.close()
        connection.close()

    print_summary(summary)


if __name__ == "__main__":
    main()
