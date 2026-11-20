# ---------------------------------------------------------------
# db.py — Database connection pool
# Uses mysql-connector-python with plain SQL (no ORM).
# Students can see every query — good for viva explanations.
# ---------------------------------------------------------------
import mysql.connector
from mysql.connector import pooling
from dotenv import load_dotenv
import os

load_dotenv()

# Create a connection pool (max 5 connections reused across requests)
_pool = pooling.MySQLConnectionPool(
    pool_name="mess_pool",
    pool_size=5,
    host=os.getenv("DB_HOST", "localhost"),
    port=int(os.getenv("DB_PORT", 3306)),
    user=os.getenv("DB_USER", "root"),
    password=os.getenv("DB_PASSWORD", ""),
    database=os.getenv("DB_NAME", "mess_tracker"),
    autocommit=False
)


def get_conn():
    """Get a connection from the pool."""
    return _pool.get_connection()


def query(sql, params=None, fetch="all"):
    """
    Run a SELECT query and return results as a list of dicts.
    fetch='one' returns a single dict or None.
    """
    conn = get_conn()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(sql, params or ())
        if fetch == "one":
            return cur.fetchone()
        return cur.fetchall()
    finally:
        cur.close()
        conn.close()


def execute(sql, params=None):
    """
    Run an INSERT / UPDATE / DELETE.
    Returns the last inserted row id (useful for INSERT).
    """
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(sql, params or ())
        conn.commit()
        return cur.lastrowid
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def execute_many(sql, params_list):
    """Run the same SQL for a list of parameter tuples (bulk insert)."""
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.executemany(sql, params_list)
        conn.commit()
        return cur.rowcount
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def execute_transaction(statements):
    """
    Run multiple (sql, params) pairs in a single transaction.
    statements = [(sql1, params1), (sql2, params2), ...]
    """
    conn = get_conn()
    try:
        cur = conn.cursor()
        for sql, params in statements:
            cur.execute(sql, params or ())
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
