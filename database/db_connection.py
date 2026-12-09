"""MySQL database connection and parameterized query helpers."""
from contextlib import contextmanager
import os
import pymysql
from pymysql.cursors import DictCursor
from config import Config


def _get_db_config(config_obj=None, include_database=True):
    """Build PyMySQL connection keyword arguments from Config or environment."""
    cfg = config_obj or Config
    params = {
        "host": os.environ.get("MYSQL_HOST", getattr(cfg, "MYSQL_HOST", "127.0.0.1")),
        "port": int(os.environ.get("MYSQL_PORT", getattr(cfg, "MYSQL_PORT", 3306))),
        "user": os.environ.get("MYSQL_USER", getattr(cfg, "MYSQL_USER", "root")),
        "password": os.environ.get("MYSQL_PASSWORD", getattr(cfg, "MYSQL_PASSWORD", "")),
        "charset": "utf8mb4",
        "cursorclass": DictCursor,
        "autocommit": False,
    }
    if include_database:
        if config_obj is not None and hasattr(config_obj, "MYSQL_DATABASE"):
            params["database"] = getattr(config_obj, "MYSQL_DATABASE")
        else:
            params["database"] = os.environ.get(
                "MYSQL_DATABASE", getattr(cfg, "MYSQL_DATABASE", "ai_resume_screening")
            )
    return params


@contextmanager
def get_db_connection(config_obj=None, include_database=True):
    """Yield a managed PyMySQL connection with automatic commit/rollback."""
    conn = pymysql.connect(**_get_db_config(config_obj, include_database=include_database))
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def fetch_one(query, params=None, config_obj=None):
    """Execute a SELECT query and return one row as a dict, or None."""
    with get_db_connection(config_obj) as conn:
        with conn.cursor() as cursor:
            cursor.execute(query, params or ())
            return cursor.fetchone()


def fetch_all(query, params=None, config_obj=None):
    """Execute a SELECT query and return all rows as a list of dicts."""
    with get_db_connection(config_obj) as conn:
        with conn.cursor() as cursor:
            cursor.execute(query, params or ())
            return cursor.fetchall()


def execute_query(query, params=None, config_obj=None):
    """Execute an INSERT/UPDATE/DELETE query and return lastrowid and rowcount."""
    with get_db_connection(config_obj) as conn:
        with conn.cursor() as cursor:
            rowcount = cursor.execute(query, params or ())
            return {"lastrowid": cursor.lastrowid, "rowcount": rowcount}


def init_database(schema_path=None, config_obj=None):
    """Initialize database and tables from schema.sql."""
    if schema_path is None:
        schema_path = os.path.join(os.path.dirname(__file__), "schema.sql")

    with open(schema_path, "r", encoding="utf-8") as f:
        raw_sql = f.read()

    cfg = config_obj or Config
    if config_obj is not None and hasattr(config_obj, "MYSQL_DATABASE"):
        db_name = getattr(config_obj, "MYSQL_DATABASE")
    else:
        db_name = os.environ.get("MYSQL_DATABASE", getattr(cfg, "MYSQL_DATABASE", "ai_resume_screening"))

    # Create database if missing, then execute statements in that database
    with get_db_connection(config_obj, include_database=False) as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                f"CREATE DATABASE IF NOT EXISTS `{db_name}` "
                "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
            cursor.execute(f"USE `{db_name}`")
            # Strip comments and execute individual SQL statements
            cleaned_lines = [
                line for line in raw_sql.splitlines() if not line.strip().startswith("--")
            ]
            statements = [s.strip() for s in "\n".join(cleaned_lines).split(";") if s.strip()]
            for stmt in statements:
                upper = stmt.upper()
                if upper.startswith("CREATE DATABASE") or upper.startswith("USE "):
                    continue
                cursor.execute(stmt)


def check_db_health(config_obj=None):
    """Verify database connectivity and return True if reachable."""
    try:
        row = fetch_one("SELECT 1 AS ok", config_obj=config_obj)
        return bool(row and row.get("ok") == 1)
    except Exception:
        return False
