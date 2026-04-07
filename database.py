import sqlite3
import os
from flask import g
import sys

if getattr(sys, 'frozen', False):
    basedir = os.path.dirname(sys.executable)
else:
    basedir = os.path.abspath(os.path.dirname(__file__))

DB_NAME = os.path.join(basedir, "patrimonio_ti.db")

def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(DB_NAME, timeout=15.0)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA journal_mode=WAL;")
    return g.db

def close_db(e=None):
    db = g.pop('db', None)
    if db is not None:
        db.close()