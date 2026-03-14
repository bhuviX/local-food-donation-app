from getpass import getpass

from werkzeug.security import generate_password_hash

from db import DatabaseError, get_connection, get_cursor


def main():
    print("Create Admin Account")
    print("-" * 24)

    full_name = input("Full name: ").strip()
    email = input("Email: ").strip().lower()
    phone = input("Phone: ").strip()
    organization_name = input("Organization name (optional): ").strip()
    address = input("Address (optional): ").strip()
    password = getpass("Password: ")
    confirm_password = getpass("Confirm password: ")

    if not all([full_name, email, phone, password, confirm_password]):
        print("All fields except organization name and address are required.")
        return

    if password != confirm_password:
        print("Passwords do not match.")
        return

    connection = get_connection()
    cursor = get_cursor(connection)

    try:
        cursor.execute("SELECT id FROM users WHERE email = %s", (email,))
        if cursor.fetchone():
            print("A user with this email already exists.")
            return

        cursor.execute(
            """
            INSERT INTO users (full_name, email, phone, password_hash, role, organization_name, address)
            VALUES (%s, %s, %s, %s, 'admin', %s, %s)
            """,
            (
                full_name,
                email,
                phone,
                generate_password_hash(password),
                organization_name or None,
                address or None,
            ),
        )
        connection.commit()
        print("Admin account created successfully.")
    except DatabaseError as error:
        connection.rollback()
        print(f"Could not create admin account: {error}")
    finally:
        cursor.close()
        connection.close()


if __name__ == "__main__":
    main()
