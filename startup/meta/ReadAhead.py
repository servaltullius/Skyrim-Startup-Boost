"""Use Qt's own in-process read cache for MO2 metadata during startup only."""
import os
import stat
import threading
import time

from PyQt6.QtCore import QSettings

FORMAT = QSettings.Format.IniFormat


def ordinary(st, directory):
    attrs = getattr(st, "st_file_attributes", 0)
    if attrs & (stat.FILE_ATTRIBUTE_REPARSE_POINT | stat.FILE_ATTRIBUTE_OFFLINE):
        return False
    return stat.S_ISDIR(st.st_mode) if directory else (
        stat.S_ISREG(st.st_mode) and 0 < st.st_size <= 1024 * 1024)


def folders(root):
    if not ordinary(os.stat(root, follow_symlinks=False), True):
        raise ValueError("mod directory")
    with os.scandir(root) as entries:
        for entry in entries:
            try:
                if ordinary(entry.stat(follow_symlinks=False), True):
                    yield entry.path + os.sep + 'meta.ini'
            except OSError:
                continue


def candidate(path):
    try:
        return ordinary(os.stat(path, follow_symlinks=False), False)
    except OSError:
        return False


class ReadAhead:
    """Each settings object stays on its creating thread from start to destruction.

    QSettings always does its own sync when MO2 opens a file. No QSettings
    object is passed to MO2. No writes, overrides or persistent cache.
    """
    def __init__(self, root, count=1, limit=12):
        if type(count) is not int or not 1 <= count <= 4 or not 0 < limit <= 30:
            raise ValueError("bounds")
        self.root = os.path.abspath(root)
        self.count = count
        self.limit = limit
        self.workers = []
        self.release = threading.Event()
        self.full = [threading.Event() for _ in range(count)]
        self.counters = [None] * count
        self.guard = threading.Lock()
        self.paths = None
        self.started = None

    def begin(self):
        if self.started is not None or self.release.is_set():
            raise RuntimeError("once per process")
        self.started = time.perf_counter()
        for i in range(self.count):
            w = threading.Thread(name="MetadataRead" + str(i), target=self.worker, args=(i,))
            try:
                w.start()
            except BaseException:
                self.release.set()
                raise
            self.workers.append(w)
        return self

    def worker(self, index):
        lookups = errors = skipped = seen = 0
        retained = []
        deadline = self.started + self.limit
        complete = expired = False
        ready = self.started
        settings = None
        try:
            with self.guard:
                if self.paths is None:
                    self.paths = list(folders(self.root))
            for pos in range(index, len(self.paths), self.count):
                if self.release.is_set() or time.perf_counter() >= deadline:
                    break
                path = self.paths[pos]
                seen += 1
                if not candidate(path):
                    skipped += 1
                    continue
                settings = QSettings(path, FORMAT)
                # Parse only the group that MO2 reads for every regular mod.
                settings.contains("version")
                if settings.status() != QSettings.Status.NoError:
                    errors += 1
                    continue
                lookups += 1
                retained.append(settings)
            else:
                complete = True
            self.full[index].set()
            ready = time.perf_counter()
            expired = not self.release.wait(max(0.0, deadline - ready))
        except Exception:
            errors += 1
            ready = time.perf_counter()
            expired = False
        finally:
            self.full[index].set()
            settings = None
            retained.clear()
            self.counters[index] = dict(seen=seen, lookups=lookups, skipped=skipped,
                errors=errors, complete=complete, ready=round(ready-self.started,6),
                expired=expired, end=round(time.perf_counter()-self.started,6))

    def finish(self):
        self.release.set()
        for w in self.workers:
            w.join()
        return self.counters
