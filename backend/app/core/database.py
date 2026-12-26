"""Unit of work shared by request handlers and catalog jobs."""

import sqlite3
from contextlib import closing
from functools import lru_cache
from .config import options

IntegrityErrors = (sqlite3.IntegrityError,)
if options.postgres_url:
    from sqlalchemy.exc import IntegrityError

    IntegrityErrors += (IntegrityError,)


@lru_cache
def engine():
    from sqlalchemy import create_engine

    return create_engine(options.postgres_url, pool_pre_ping=True, hide_parameters=True)


class Record(dict):
    def __getitem__(self, k):
        if isinstance(k, int):
            return tuple(self.values())[k]
        return super().__getitem__(k)


class Rows:
    def __init__(self, result):
        self.result = result
        self.rowcount = result.rowcount

    def __iter__(self):
        return (Record(r) for r in self.result.mappings())

    def fetchone(self):
        return next(iter(self), None)

    def fetchall(self):
        return list(self)


class Postgres:
    """Use SQLAlchemy connections with positional driver parameters and mapping results."""

    postgres = True

    def __init__(self):
        self.conn = engine().connect()

    def execute(self, sql, args=()):
        return Rows(self.conn.exec_driver_sql(sql.replace("?", "%s"), tuple(args)))

    def commit(self):
        self.conn.commit()

    def rollback(self):
        self.conn.rollback()

    def close(self):
        self.conn.close()

    def __enter__(self):
        return self

    def __exit__(self, typ, exc, tb):
        if typ is None:
            self.commit()
        else:
            self.rollback()


def connect():
    if options.postgres_url:
        return Postgres()
    c = sqlite3.connect(options.db, check_same_thread=False, timeout=20)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    return c


def database():
    with closing(connect()) as c, c:
        yield c


def lock_install(c, slug):
    if getattr(c, "postgres", False):
        c.execute("SELECT store FROM installs WHERE store=? FOR UPDATE", (slug,))
    else:
        c.execute("BEGIN IMMEDIATE")
