"""Standalone mapper section. A snapshot can only replace the independent scan
if both completed cache generations verified the same snapshot and profile key.
"""
SNAPSHOT_VERSION=1


def snapshot_record(key,view):
    return dict(version=SNAPSHOT_VERSION,dll=SNAPSHOT_DLL,helper=SNAPSHOT_EXE,key=key,
                files=view['files'],subfolders=view['subfolders'],enabled=view['enabled'],
                stamp=view['stamp'])


def snapshot_ready(base,key,expected):
    try:
        need(re.fullmatch(r'[a-f0-9]{64}',key),'bad key')
        folder=regular(regular(regular(base,True)/'trees',True)/key,True)
        for name in ('one','two'):
            proof=json_file(regular(folder/name,True)/'proof.json')
            need(proof['key']==key and proof.get('snapshot')==expected,'unconfirmed snapshot')
    except Exception:
        return False
    return True


def fingerprint(org,options,runner=None):
    if runner is not None:
        return disk_key(org,options,runner)
    start=time.perf_counter()
    base=regular(Path(options['storage']),True)
    details=dict(mode='reference',used=False,match=None,code=None)
    used=None
    def once(settings,paths):
        nonlocal used
        try:
            need(used is None and settings['sha256']==SNAPSHOT_EXE,'scanner')
            code,candidate=present_inventory(dict(settings,snapshot_dll=SNAPSHOT_DLL),paths)
            details.update(code=code,attempt=time.perf_counter()-start)
            if code==0 and candidate is not None:
                used=candidate
                return candidate
        except Exception as exc:
            details['error']=type(exc).__name__
        return inventory(settings,paths)
    answer=disk_key(org,options,once)
    key,result=answer[:2]
    if used is not None:
        details.update(reused=used['reused'],enabled=used['enabled'])
        expected=snapshot_record(key,used)
        if snapshot_ready(base,key,expected):
            # The normal generation(), equivalent() and file digest checks in
            # Catalog.choose still run before any LOAD mapping can be returned.
            details.update(mode='use',used=True)
        else:
            # Regenerate the entire key independently. A stale candidate may select
            # the wrong generation, even if the list lengths happen to agree.
            answer=disk_key(org,options,inventory)
            actual,checked=answer[:2]
            match=(snapshot_record(actual,checked)==expected)
            details.update(mode='check',match=match)
            if match:checked['_snapshot']=expected
            result=checked
    details.update(stamp=result['stamp'],files=result['files'],subfolders=result['subfolders'],
                   seconds=time.perf_counter()-start)
    if options['audit']:
        try:
            exclusive(base/('reuse-'+str(os.getpid())+'.json'),json.dumps(details).encode('ascii'))
        except Exception:
            if details['used']:return disk_key(org,options,inventory)
    return answer
