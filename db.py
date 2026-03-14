import os
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse


def get_database_provider():
    explicit_provider = os.getenv("DB_PROVIDER", "").strip().lower()
    if explicit_provider in {"postgres", "postgresql"}:
        return "postgres"
    if explicit_provider == "mysql":
        return "mysql"

    postgres_env_vars = (
        "DATABASE_URL",
        "SUPABASE_DB_URL",
        "POSTGRES_HOST",
        "POSTGRES_DATABASE",
    )
    if any(os.getenv(name) for name in postgres_env_vars):
        return "postgres"

    return "mysql"


DATABASE_PROVIDER = get_database_provider()

if DATABASE_PROVIDER == "postgres":
    try:
        import psycopg
        from psycopg.rows import dict_row
    except ModuleNotFoundError as error:
        raise RuntimeError(
            "PostgreSQL support requires 'psycopg[binary]' in requirements.txt."
        ) from error

    DatabaseError = psycopg.Error
else:
    import mysql.connector

    dict_row = None
    DatabaseError = mysql.connector.Error


def get_mysql_config(include_database=True):
    config = {
        "host": os.getenv("MYSQL_HOST", "localhost"),
        "port": int(os.getenv("MYSQL_PORT", "3306")),
        "user": os.getenv("MYSQL_USER", "root"),
        "password": os.getenv("MYSQL_PASSWORD", ""),
    }

    if include_database:
        config["database"] = os.getenv("MYSQL_DATABASE", "local_food_donation_app")

    return config


def _with_query_param(url, key, value):
    parsed = urlparse(url)
    query_params = dict(parse_qsl(parsed.query, keep_blank_values=True))
    if value and key not in query_params:
        query_params[key] = value
    return urlunparse(parsed._replace(query=urlencode(query_params)))


def get_postgres_dsn():
    dsn = (
        os.getenv("DATABASE_URL")
        or os.getenv("SUPABASE_DB_URL")
        or os.getenv("POSTGRES_URL")
        or ""
    ).strip()
    sslmode = os.getenv("POSTGRES_SSLMODE", "").strip()

    if dsn:
        if "supabase" in dsn and "sslmode=" not in dsn:
            dsn = _with_query_param(dsn, "sslmode", sslmode or "require")
        elif sslmode and "sslmode=" not in dsn:
            dsn = _with_query_param(dsn, "sslmode", sslmode)
        return dsn

    config = {
        "host": os.getenv("POSTGRES_HOST", "localhost"),
        "port": int(os.getenv("POSTGRES_PORT", "5432")),
        "user": os.getenv("POSTGRES_USER", "postgres"),
        "password": os.getenv("POSTGRES_PASSWORD", ""),
        "dbname": os.getenv("POSTGRES_DATABASE", "postgres"),
        "sslmode": sslmode or "prefer",
    }
    return " ".join(f"{key}={value}" for key, value in config.items() if value != "")


def get_connection(include_database=True):
    if DATABASE_PROVIDER == "postgres":
        dsn = get_postgres_dsn()
        if not include_database and not (
            os.getenv("DATABASE_URL") or os.getenv("SUPABASE_DB_URL") or os.getenv("POSTGRES_URL")
        ):
            dsn_parts = [part for part in dsn.split() if not part.startswith("dbname=")]
            return psycopg.connect(" ".join(dsn_parts), row_factory=dict_row)
        return psycopg.connect(dsn, row_factory=dict_row)

    return mysql.connector.connect(**get_mysql_config(include_database=include_database))


def get_cursor(connection, dictionary=True):
    if DATABASE_PROVIDER == "postgres":
        return connection.cursor()
    return connection.cursor(dictionary=dictionary)


def fetch_all(query, params=None):
    connection = get_connection()
    cursor = get_cursor(connection)
    cursor.execute(query, params or ())
    rows = cursor.fetchall()
    cursor.close()
    connection.close()
    return rows


def fetch_one(query, params=None):
    connection = get_connection()
    cursor = get_cursor(connection)
    cursor.execute(query, params or ())
    row = cursor.fetchone()
    cursor.close()
    connection.close()
    return row


def execute_query(query, params=None):
    connection = get_connection()
    cursor = get_cursor(connection, dictionary=False)
    cursor.execute(query, params or ())
    connection.commit()
    result = {
        "lastrowid": getattr(cursor, "lastrowid", None),
        "rowcount": cursor.rowcount,
    }
    cursor.close()
    connection.close()
    return result


def _prepare_insert_query(query):
    cleaned_query = query.rstrip().rstrip(";")
    if DATABASE_PROVIDER == "postgres" and "returning" not in cleaned_query.lower():
        return f"{cleaned_query} RETURNING id"
    return cleaned_query


def _extract_inserted_id(row):
    if row is None:
        return None
    if isinstance(row, dict):
        return row.get("id")
    if isinstance(row, (list, tuple)):
        return row[0] if row else None
    return row


def insert_with_cursor(cursor, query, params=None):
    cursor.execute(_prepare_insert_query(query), params or ())
    if DATABASE_PROVIDER == "postgres":
        return _extract_inserted_id(cursor.fetchone())
    return cursor.lastrowid


def insert_record(query, params=None):
    connection = get_connection()
    cursor = get_cursor(connection, dictionary=False)
    inserted_id = insert_with_cursor(cursor, query, params=params)
    connection.commit()
    result = {
        "lastrowid": inserted_id,
        "rowcount": cursor.rowcount,
    }
    cursor.close()
    connection.close()
    return result
