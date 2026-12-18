"""Transactional document storage and evidence blobs, SQLite / PostgreSQL."""
import os, json, sqlite3
from pathlib import Path
from contextvars import ContextVar

DATA_DIR=Path(__file__).resolve().parent.parent / 'data'
SCHOLARSHIPS_FILE=DATA_DIR/'scholarships.json'
APPLICATIONS_FILE=DATA_DIR/'applications.json'
BASE=Path(__file__).resolve().parent
connection=ContextVar('connection',default=None)
def open_db():
    url=os.getenv('DATABASE_URL')
    if url:
        import psycopg
        c=psycopg.connect(url)
        c.execute("SELECT pg_advisory_xact_lock(31983821)")
        binary='BYTEA'
    else:
        DATA_DIR.mkdir(exist_ok=True)
        c=sqlite3.connect(os.getenv('SQLITE_PATH',str(DATA_DIR/'scholarships.sqlite3')),timeout=30)
        c.execute('BEGIN IMMEDIATE')
        binary='BLOB'
    c.execute('CREATE TABLE IF NOT EXISTS documents (name TEXT PRIMARY KEY, body TEXT NOT NULL)')
    c.execute(f'CREATE TABLE IF NOT EXISTS evidence (name TEXT PRIMARY KEY, body {binary} NOT NULL)')
    token=connection.set(c)
    return c,token
def finish(handle,commit):
    c,t=handle
    try:
        c.commit() if commit else c.rollback()
    finally:
        c.close()
        connection.reset(t)
def execute(sql, args=()):
    c=connection.get()
    if c is None: raise RuntimeError('No database transaction')
    return c.execute(sql.replace('?', '%s') if os.getenv('DATABASE_URL') else sql,args)
def _read(path):
    name=Path(path).name
    row=execute('SELECT body FROM documents WHERE name=?',(name,)).fetchone()
    if row: return json.loads(row[0])
    data=json.loads((BASE/'seed.json').read_text(encoding='utf-8')) if name=='scholarships.json' else []
    _write(path,data)
    return data
def _write(path,data):
    execute('INSERT INTO documents (name,body) VALUES (?,?) ON CONFLICT (name) DO UPDATE SET body=excluded.body',(Path(path).name,json.dumps(data,ensure_ascii=False,allow_nan=False)))
def load_scholarships(): return _read(SCHOLARSHIPS_FILE)
def save_scholarships(data): _write(SCHOLARSHIPS_FILE,data)
def load_applications(): return _read(APPLICATIONS_FILE)
def save_applications(data): _write(APPLICATIONS_FILE,data)
def save_evidence(name,data): execute('INSERT INTO evidence (name,body) VALUES (?,?)',(name,data))
def read_evidence(name):
    row=execute('SELECT body FROM evidence WHERE name=?',(name,)).fetchone()
    return bytes(row[0]) if row else None
def delete_evidence(name): execute('DELETE FROM evidence WHERE name=?',(name,))
