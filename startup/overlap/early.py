"""Read the resource tree once, concurrently with a single explicit MO2 shortcut.
Only the inventory is a candidate for reuse. Hash the launcher, executables, profile,
load order, effective mod order, CRDW settings, and selected cache at mapping time.
"""
from pathlib import Path
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
import re
import subprocess
import time


def eligible_shortcut(args, options):
    """Activate only when the command line selects the tested instance and profile."""
    if not isinstance(args, (list,tuple)) or len(args)!=4:
        return False
    app, flag, profile, shortcut=args
    root=Path(options['instance'])
    return (root.is_absolute() and Path(app)==root/'ModOrganizer.exe' and flag=='-p'
            and Path(options['profile']).parent==root/'profiles'
            and Path(options['profile']).name==profile and profile not in ('','.','..')
            and shortcut.startswith('moshortcut://:') and bool(shortcut[len('moshortcut://:'):]))


def roots_for(options, runtime_data=None):
    root=Path(options['instance'])
    data=Path(options['game'])/'Data'
    if runtime_data is not None:
        # Inventory includes absolute path spelling in each root hash. Keep the
        # spelling given by MO2, including case, and verify its actual identity.
        candidate=Path(runtime_data)
        if (candidate!=data or str(runtime_data).strip()!=str(runtime_data)
                or tree_id(candidate)!=tree_id(data)):
            raise ValueError('different game root')
        data=candidate
    return (Path(options['profile'])/'modlist.txt', root/'mods', data, root/'overwrite')


def stable_roots(options, runtime_data=None):
    """Match the configured and live directory by identity, then hash its disk spelling."""
    paths=roots_for(options,runtime_data)
    data=paths[2]
    normal=data.resolve(strict=True)
    if (normal!=data or tree_id(normal)!=tree_id(data)
            or normal.name.lower()!='data' or not normal.name.isascii()):
        raise ValueError('cannot confirm data path')
    return paths[:2]+(normal,paths[3])


def tree_id(path):
    import stat
    st=path.lstat()
    if (not path.is_absolute() or path.resolve(strict=True)!=path or not stat.S_ISDIR(st.st_mode)
            or not st.st_ino or (getattr(st,'st_file_attributes',0)&0x400)):
        raise ValueError('unexpected directory identity')
    return st.st_dev, st.st_ino


class Trees:
    """Keep each notification armed from before the first read to the mapping."""
    def __init__(self, roots):
        self.handles=[]
        self.identities=[]
        self.k=ctypes.WinDLL('kernel32', use_last_error=True)
        h=wintypes.HANDLE
        d=wintypes.DWORD
        w=wintypes.LPCWSTR
        b=wintypes.BOOL
        self.k.FindFirstChangeNotificationW.argtypes=(w,b,d)
        self.k.FindFirstChangeNotificationW.restype=h
        self.k.FindCloseChangeNotification.argtypes=(h,)
        self.k.FindCloseChangeNotification.restype=b
        self.k.WaitForSingleObject.argtypes=(h,d)
        self.k.WaitForSingleObject.restype=d
        self.k.GetDriveTypeW.argtypes=(w,)
        self.k.GetDriveTypeW.restype=wintypes.UINT
        self.k.GetVolumePathNameW.argtypes=(w,wintypes.LPWSTR,d)
        self.k.GetVolumePathNameW.restype=b
        self.k.GetVolumeInformationW.argtypes=(w,wintypes.LPWSTR,d,ctypes.POINTER(d),
                                               ctypes.POINTER(d),ctypes.POINTER(d),wintypes.LPWSTR,d)
        self.k.GetVolumeInformationW.restype=b
        try:
            for root in roots:
                identity=tree_id(root)
                vol=ctypes.create_unicode_buffer(512)
                fs=ctypes.create_unicode_buffer(64)
                if not (re.fullmatch('[a-zA-Z]:',root.drive)
                        and self.k.GetVolumePathNameW(str(root),vol,len(vol))
                        and Path(vol.value)==Path(root.anchor) and self.k.GetDriveTypeW(vol.value)==3
                        and self.k.GetVolumeInformationW(vol.value,None,0,None,None,None,fs,len(fs))
                        and fs.value=='NTFS'):
                    raise ValueError('local NTFS required')
                # File and directory names, attributes, size, last write, creation and ACL.
                obj=self.k.FindFirstChangeNotificationW(str(root),True,0x15f)
                if obj in (None,0,ctypes.c_void_p(-1).value):
                    raise OSError(ctypes.get_last_error(),'directory notification')
                self.handles.append(obj)
                self.identities.append((root,identity))
                if tree_id(root)!=identity:
                    raise ValueError('directory switched')
        except Exception:
            self.close()
            raise

    def changed(self):
        if len(self.handles)!=3 or len(self.identities)!=3:
            raise ValueError('incomplete watch')
        # Treat WAIT_FAILED and all unexpected statuses as changes too.
        return [i for i,(item,h) in enumerate(zip(self.identities,self.handles))
                if tree_id(item[0])!=item[1] or self.k.WaitForSingleObject(h,0)!=0x102]

    def close(self):
        while self.handles:
            self.k.FindCloseChangeNotification(self.handles.pop())

def file_proof(path):
    st=path.lstat()
    if (not path.is_file() or path.resolve(strict=True)!=path or
            (getattr(st,'st_file_attributes',0)&0x400) or not 0<st.st_size<16*1024*1024):
        raise ValueError('unexpected mod list')
    return hashlib.sha256(path.read_bytes()).digest()


def verified_output(raw):
    data=json.loads(raw)
    if (not re.fullmatch('[a-f0-9]{64}',data['stamp'])
            or not all(type(data[k]) is int and data[k]>0 for k in ('enabled','workers','files'))
            or type(data['subfolders']) is not int or data['subfolders']<0 or not 0<=data['elapsed']<8):
        raise ValueError('invalid inventory')
    return data


def same_result(first,fresh):
    return all(first[k]==fresh[k] for k in ('stamp','files','subfolders','enabled'))


class EarlyInventory:
    """The subprocess has no MO2 API references and only reads local file metadata."""
    def __init__(self):
        self.child=None
        self.guard=None
        self.audit=False
        self.evidence=dict(state='off')

    def close(self):
        child,self.child=self.child,None
        guard,self.guard=self.guard,None
        try:
            if guard is not None:
                guard.close()
        finally:
            if child is not None:
                try:
                    child.communicate(timeout=0.05)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.communicate()

    def start(self, args, options, groups, *, audit=False, runtime_data=None):
        if not eligible_shortcut(args,options) or self.child or self.guard:
            return
        self.evidence={'state':'start'}
        self.audit=audit
        try:
            base=Path(options['storage'])
            if (base/'disabled').exists() or (base/'serial').exists():
                self.evidence={'state':'serial'}
                return
            self.started=time.monotonic()
            self.paths=stable_roots(options,runtime_data)
            self.groups=tuple(groups)
            self.program=Path(options['binary'])
            self.binary_hash=options['sha256']
            if self.program.resolve(strict=True)!=self.program or file_proof(self.program).hex()!=self.binary_hash:
                raise ValueError('unexpected helper')
            self.guard=Trees(self.paths[1:])
            self.original=file_proof(self.paths[0])
            self.child=subprocess.Popen([str(self.program),*map(str,self.paths),*self.groups],
                stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,stdin=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW)
            self.evidence={'state':'running','start_seconds':time.monotonic()-self.started}
        except Exception as ex:
            self.evidence.update(state='start-error',error=type(ex).__name__)
            self.close()

    def collect(self,options,paths,groups):
        try:
            if tuple(map(str,self.paths))!=tuple(map(str,paths)) or tuple(groups)!=self.groups:
                self.evidence.update(state='paths',roots=[i for i,(a,b) in enumerate(zip(self.paths,paths))
                                                          if str(a)!=str(b)])
                return None
            if self.program!=Path(options['binary']) or self.binary_hash!=options['sha256']:
                self.evidence.update(state='program')
                return None
            elapsed=time.monotonic()-self.started
            self.evidence['age_seconds']=elapsed
            if not 0<=elapsed<8:
                self.evidence.update(state='expired')
                return None
            raw,_=self.child.communicate(timeout=max(0.01,min(0.4,8-elapsed)))
            if self.child.returncode or not 0<len(raw)<2048:
                self.evidence.update(state='process')
                return None
            result=verified_output(raw)
            self.evidence.update(read_seconds=result['elapsed'],wait_seconds=time.monotonic()-self.started-elapsed)
            if file_proof(paths[0])!=self.original:
                self.evidence.update(state='profile')
                return None
            if file_proof(self.program).hex()!=self.binary_hash:
                self.evidence.update(state='helper')
                return None
            changes=self.guard.changed()
            if changes:
                self.evidence.update(state='changed',roots=changes)
                return None
            if time.monotonic()-self.started>=8:
                self.evidence.update(state='expired')
                return None
            self.evidence.update(state='ready')
            return result
        except Exception as ex:
            self.evidence.update(state='error',error=type(ex).__name__)
            return None
        finally:
            self.close()

    def run(self,options,paths,groups,serial):
        candidate=self.collect(options,paths,groups) if self.child is not None else None
        if candidate is not None and not self.audit:
            self.evidence.update(state='used')
            return candidate
        fresh=serial(options,paths)
        self.evidence.update(serial_seconds=fresh['elapsed'])
        if candidate is not None:
            matched=same_result(candidate,fresh)
            self.evidence.update(state='compared',matched=matched)
        return fresh
