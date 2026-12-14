def startup_root_trial(owner,original,base,profile):
    import os,json,hashlib,time
    try:
        base=startup_observation_dir(base)
        mode=(base/'activation').read_text('ascii') if Path(owner._organiser.profilePath())==profile else None
    except Exception:
        mode=None
    if mode not in ('check','try','direct'):return original()
    stats=dict(mode=mode,pid=os.getpid())
    candidate=None
    if mode!='direct':
        start=time.perf_counter()
        try:
            candidate=startup_root_dirs(owner,mobase.ModState.ACTIVE,stats)
        except Exception as error:
            stats['error']=type(error).__name__
        stats['fast_s']=time.perf_counter()-start
        stats['fallback']=candidate is None
    if candidate is None or mode=='check':
        start=time.perf_counter()
        result=original()
        stats['original_s']=time.perf_counter()-start
        if mode=='check':stats['match']=result==candidate
    else:
        result=candidate
    try:
        stats['roots']=len(result)
        stats['order']=hashlib.sha256(json.dumps(result,ensure_ascii=True).encode('ascii')).hexdigest()
        # A run may ask more than once. Do not replace other observations.
        with (base/('roots-'+str(os.getpid())+'.jsonl')).open('a',encoding='ascii') as fp:
            fp.write(json.dumps(stats)+'\n')
    except Exception:
        pass
    return result
