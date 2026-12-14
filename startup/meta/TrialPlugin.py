"""Temporary MO2 plugin for measuring a single shortcut launch. No game mapping."""
from pathlib import Path
import hashlib
import json
from PyQt6.QtCore import QCoreApplication, qVersion
import mobase

TRIAL = None


def metadata(organizer):
    mods = organizer.modList()
    h = hashlib.sha256()
    count = missing = 0
    for name in mods.allModsByProfilePriority():
        mod = mods.getMod(name)
        if mod is None:
            missing += 1
            continue
        item = (name, mod.nexusId(), mod.version().canonicalString())
        h.update(json.dumps(item, ensure_ascii=True, separators=(',', ':')).encode('ascii'))
        count += 1
    return dict(count=count, missing=missing, digest=h.hexdigest())


def createPlugin():
    class MetadataTrial(mobase.IPlugin):
        def name(self): return 'Startup Metadata Trial'
        def author(self): return 'Skyrim startup experiments'
        def version(self): return mobase.VersionInfo(0, 1, 0)
        def description(self): return 'Read-only, process-local QSettings experiment.'
        def settings(self): return []
        def isActive(self): return True
        def enabledByDefault(self): return True

        def note(self, event, **fields):
            try:
                if self.log.exists() and not ordinary(self.log.stat(follow_symlinks=False), False):
                    return
                with self.log.open('a', encoding='utf-8') as f:
                    row = dict(event=event, pid=os.getpid(), time=round(time.perf_counter()-self.start,6), **fields)
                    f.write(json.dumps(row)+'\n')
            except Exception:
                pass

        def init(self, organizer):
            self.start = time.perf_counter()
            self.organizer = organizer
            self.reader = None
            self.done = False
            if not TRIAL:
                return True
            try:
                state = Path(TRIAL['state'])
                if not ordinary(state.stat(follow_symlinks=False), True):
                    return True
                self.log = state / ('mo-'+str(os.getpid())+'.jsonl')
                if self.log.exists():
                    return True
                root = Path(QCoreApplication.applicationFilePath()).absolute().parent
                if root != Path(TRIAL['instance']) or not (root/'ModOrganizer.ini').is_file():
                    self.note('other')
                    return True
                mods = Path(organizer.modsPath())
                if mods != root / 'mods':
                    self.note('redirected')
                    return True
                organizer.onAboutToRun(lambda app:self.about(app))
                organizer.onFinishedRun(lambda app, code:self.finished(app, code))
                QCoreApplication.instance().aboutToQuit.connect(self.cancel)
                use = not (state/'disabled').exists()
                self.note('init', active=use, qt=qVersion())
                if use:
                    self.reader = ReadAhead(mods, TRIAL['workers']).begin()
            except Exception as e:
                self.note('startup_error', error=type(e).__name__)
                self.cancel()
            return True

        def cancel(self):
            if self.reader is not None:
                r = self.reader
                self.reader = None
                self.note('released', stats=r.finish())

        def about(self, app):
            try:
                if self.done:
                    return True
                self.done = True
                self.note('about', executable=Path(app).name)
                self.cancel()
            except Exception as e:
                self.note('error', error=type(e).__name__)
            return True

        def finished(self, app, code):
            try:
                # Outside the measured interval. The live organizer owns these IDs and version strings.
                self.note('finished', code=code, meta=metadata(self.organizer))
            except Exception as e:
                self.note('metadata_error',error=type(e).__name__)

    return MetadataTrial()
