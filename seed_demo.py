from werkzeug.security import generate_password_hash

from db import execute_query, fetch_one


DEMO_USERS = [
    {
        "full_name": "Admin User",
        "email": "admin@localfood.app",
        "phone": "9999999991",
        "role": "admin",
        "organization_name": "Local Food Donation App",
        "address": "Project Admin Office",
    },
    {
        "full_name": "Fresh Feast Restaurant",
        "email": "donor@localfood.app",
        "phone": "9999999992",
        "role": "donor",
        "organization_name": "Fresh Feast Restaurant",
        "address": "City Center",
    },
    {
        "full_name": "Hope Foundation",
        "email": "ngo@localfood.app",
        "phone": "9999999993",
        "role": "ngo",
        "organization_name": "Hope Foundation",
        "address": "Community Shelter Road",
    },
    {
        "full_name": "Volunteer One",
        "email": "volunteer@localfood.app",
        "phone": "9999999994",
        "role": "volunteer",
        "organization_name": "Community Helpers",
        "address": "Local Area",
    },
]

DEMO_PASSWORD = "demo123"


def create_user(user):
    existing_user = fetch_one("SELECT id FROM users WHERE email = %s", (user["email"],))
    if existing_user:
        return False

    execute_query(
        """
        INSERT INTO users (full_name, email, phone, password_hash, role, organization_name, address)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        (
            user["full_name"],
            user["email"],
            user["phone"],
            generate_password_hash(DEMO_PASSWORD),
            user["role"],
            user["organization_name"],
            user["address"],
        ),
    )
    return True


def main():
    created = 0
    for user in DEMO_USERS:
        if create_user(user):
            created += 1

    print(f"Demo password for all seeded accounts: {DEMO_PASSWORD}")
    print(f"Users created in this run: {created}")


if __name__ == "__main__":
    main()
