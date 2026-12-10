import sqlite3

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool, ConnectionPool


def is_postgres(location):
    return location.startswith(("postgresql://", "postgres://"))


def open_sqlite(location):
    connection = sqlite3.connect(location, timeout=10)
    connection.row_factory = sqlite3.Row
    return connection


def open_store_pool(location, pool_size):
    return ConnectionPool(location, min_size=1, max_size=pool_size,
                          kwargs={"row_factory": dict_row}, open=True)


def checkpoint_pool(database):
    return AsyncConnectionPool(database, max_size=10, open=False,
                               kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row})
