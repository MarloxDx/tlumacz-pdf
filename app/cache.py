"""Pamięć podręczna tłumaczeń (SQLite) – powtarzające się fragmenty
(nagłówki, stopki, wznowienie po przerwaniu) nie są tłumaczone drugi raz."""
import hashlib
import os
import sqlite3
import threading
from pathlib import Path


def _is_locked(err):
    msg = str(err).lower()
    return isinstance(err, sqlite3.OperationalError) and ("locked" in msg or "busy" in msg)


def _is_corrupt(err):
    msg = str(err).lower()
    return not _is_locked(err) and (
        "not a database" in msg or "malformed" in msg or "corrupt" in msg or "disk image" in msg
    )


class TranslationCache:
    def __init__(self, path):
        self.path = Path(path)
        self._lock = threading.Lock()
        self.recovered = False
        self.disabled = False
        self._db = self._open()

    def _connect(self):
        db = sqlite3.connect(str(self.path), timeout=1.5, check_same_thread=False)
        try:
            db.execute("CREATE TABLE IF NOT EXISTS t (k TEXT PRIMARY KEY, v TEXT NOT NULL)")
            db.commit()
        except BaseException:
            try:
                db.close()
            except Exception:
                pass
            raise
        return db

    def _open(self):
        db = None
        try:
            db = self._connect()
            return db
        except sqlite3.DatabaseError as e:
            if db is not None:
                try:
                    db.close()
                except Exception:
                    pass
            if _is_locked(e):
                self.disabled = True
                return None
            if not _is_corrupt(e):
                self.disabled = True
                return None
            if not self._reset_file():
                self.disabled = True
                return None
            try:
                return self._connect()
            except sqlite3.DatabaseError:
                self.disabled = True
                return None

    def _reset_file(self):
        ok = True
        for suffix in ("", "-wal", "-shm", "-journal"):
            p = self.path.with_name(self.path.name + suffix)
            if not p.exists():
                continue
            try:
                if suffix == "":
                    broken = self.path.with_name(self.path.name + ".broken")
                    os.replace(p, broken)
                else:
                    p.unlink()
            except OSError:
                try:
                    p.unlink()
                except OSError:
                    if suffix == "":
                        ok = False
        if ok:
            self.recovered = True
        return ok

    def _reopen(self):
        if self._db is not None:
            try:
                self._db.close()
            except Exception:
                pass
            self._db = None
        if self._reset_file():
            try:
                self._db = self._connect()
                self.disabled = False
                return True
            except sqlite3.DatabaseError:
                pass
        self.disabled = True
        return False

    @staticmethod
    def _key(engine, src, tgt, text):
        h = hashlib.sha256(f"{engine}|{src}|{tgt}|{text}".encode("utf-8"))
        return h.hexdigest()

    def get_many(self, engine, src, tgt, texts):
        out = {}
        with self._lock:
            if self._db is None:
                return out
            try:
                for t in texts:
                    row = self._db.execute(
                        "SELECT v FROM t WHERE k=?", (self._key(engine, src, tgt, t),)).fetchone()
                    if row:
                        out[t] = row[0]
            except sqlite3.DatabaseError as e:
                if _is_corrupt(e):
                    self._reopen()
                return {}
        return out

    def put_many(self, engine, src, tgt, pairs):
        with self._lock:
            if self._db is None or not pairs:
                return
            rows = [(self._key(engine, src, tgt, s), d) for s, d in pairs]
            try:
                self._db.executemany("INSERT OR REPLACE INTO t (k, v) VALUES (?, ?)", rows)
                self._db.commit()
            except sqlite3.DatabaseError as e:
                if _is_corrupt(e) and self._reopen():
                    try:
                        self._db.executemany("INSERT OR REPLACE INTO t (k, v) VALUES (?, ?)", rows)
                        self._db.commit()
                    except sqlite3.DatabaseError:
                        pass

    def clear(self):
        with self._lock:
            if self._db is None:
                self._db = self._open()
                if self._db is None:
                    return
            try:
                self._db.execute("DELETE FROM t")
                self._db.commit()
                self._db.execute("VACUUM")
            except sqlite3.DatabaseError as e:
                if _is_corrupt(e):
                    self._reopen()
                elif _is_locked(e):
                    raise

    def close(self):
        with self._lock:
            if self._db is not None:
                try:
                    self._db.close()
                except Exception:
                    pass
                self._db = None
