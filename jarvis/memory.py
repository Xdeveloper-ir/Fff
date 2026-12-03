"""Local SQLite memory: conversations, facts, learned phrases, macros."""
import json, os, sqlite3, time
from pathlib import Path


def data_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    p = Path(base) / "Jarvis"
    p.mkdir(parents=True, exist_ok=True)
    return p


class Memory:
    def __init__(self, path=None):
        self.path = str(path or data_dir() / "memory.db")
        self.db = sqlite3.connect(self.path, check_same_thread=False)
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS convs(id INTEGER PRIMARY KEY, title TEXT, created REAL, updated REAL);
        CREATE TABLE IF NOT EXISTS msgs(id INTEGER PRIMARY KEY, conv INTEGER, role TEXT, text TEXT, ts REAL);
        CREATE TABLE IF NOT EXISTS facts(key TEXT PRIMARY KEY, value TEXT, ts REAL);
        CREATE TABLE IF NOT EXISTS phrases(id INTEGER PRIMARY KEY, text TEXT, intent TEXT, args TEXT, ts REAL);
        CREATE TABLE IF NOT EXISTS macros(name TEXT PRIMARY KEY, steps TEXT, ts REAL);
        CREATE TABLE IF NOT EXISTS apps(name TEXT PRIMARY KEY, path TEXT, ts REAL);
        """)
        self.db.commit()

    # conversations
    def new_conv(self, title="گفتگوی جدید"):
        t = time.time()
        c = self.db.execute("INSERT INTO convs(title,created,updated) VALUES(?,?,?)", (title, t, t))
        self.db.commit()
        return c.lastrowid

    def convs(self):
        return self.db.execute("SELECT id,title,updated FROM convs ORDER BY updated DESC").fetchall()

    def rename_conv(self, cid, title):
        self.db.execute("UPDATE convs SET title=? WHERE id=?", (title[:40], cid)); self.db.commit()

    def delete_conv(self, cid):
        self.db.execute("DELETE FROM msgs WHERE conv=?", (cid,))
        self.db.execute("DELETE FROM convs WHERE id=?", (cid,)); self.db.commit()

    def add_msg(self, cid, role, text):
        t = time.time()
        self.db.execute("INSERT INTO msgs(conv,role,text,ts) VALUES(?,?,?,?)", (cid, role, text, t))
        self.db.execute("UPDATE convs SET updated=? WHERE id=?", (t, cid)); self.db.commit()

    def msgs(self, cid, limit=200):
        r = self.db.execute("SELECT role,text FROM msgs WHERE conv=? ORDER BY id DESC LIMIT ?", (cid, limit)).fetchall()
        return list(reversed(r))

    # facts (paths, preferences, anything learned)
    def set_fact(self, key, value):
        self.db.execute("INSERT OR REPLACE INTO facts VALUES(?,?,?)", (key, value, time.time())); self.db.commit()

    def get_fact(self, key, default=None):
        r = self.db.execute("SELECT value FROM facts WHERE key=?", (key,)).fetchone()
        return r[0] if r else default

    def facts(self):
        return dict(self.db.execute("SELECT key,value FROM facts").fetchall())

    # learned phrases -> intents
    def add_phrase(self, text, intent, args=None):
        self.db.execute("INSERT INTO phrases(text,intent,args,ts) VALUES(?,?,?,?)",
                        (text, intent, json.dumps(args or {}, ensure_ascii=False), time.time())); self.db.commit()

    def phrases(self):
        return [(t, i, json.loads(a or "{}")) for t, i, a in
                self.db.execute("SELECT text,intent,args FROM phrases").fetchall()]

    # macros (recorded step lists, e.g. a game installer walkthrough)
    def save_macro(self, name, steps):
        self.db.execute("INSERT OR REPLACE INTO macros VALUES(?,?,?)",
                        (name, json.dumps(steps, ensure_ascii=False), time.time())); self.db.commit()

    def get_macro(self, name):
        r = self.db.execute("SELECT steps FROM macros WHERE name=?", (name,)).fetchone()
        return json.loads(r[0]) if r else None

    def macros(self):
        return [r[0] for r in self.db.execute("SELECT name FROM macros").fetchall()]

    # app aliases
    def set_app(self, name, path):
        self.db.execute("INSERT OR REPLACE INTO apps VALUES(?,?,?)", (name.lower(), path, time.time())); self.db.commit()

    def apps(self):
        return dict(self.db.execute("SELECT name,path FROM apps").fetchall())
