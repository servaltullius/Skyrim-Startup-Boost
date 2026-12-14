"""Reuse only answers issued by the current live profile during this launch."""

def live_states(mods,names,active):
    return [(name,bool(mods.state(name)&active))for name in names]


def order_digest(names):
    return hashlib.sha256(json.dumps(list(names),ensure_ascii=True).encode('ascii')).hexdigest()


class LiveOrder:
    wire='SkyrimCatalogCurrentProfile1'

    def __init__(self):
        self.app=None
        self.current=None
        self.seq=0
        self.ended=False
        self.result=None
        self.expected=None
        self.stats={}

    def begin(self,org,options,mode,app):
        self.org=org
        self.base=Path(options['storage'])
        self.profile=Path(options['profile'])
        self.mods=Path(options['instance'])/'mods'
        self.mode=mode
        self.stats=dict(mode=mode,reuse=False,compared=0,checks=0)
        if app is None or self.mode not in ('check','try'):return
        if app.property(self.wire) or app.property(self.wire+'Result'):return
        runtime=org.modList()
        changes=[(runtime.onModStateChanged,lambda rows:self.reset()),
                 (runtime.onModInstalled,lambda name:self.reset()),
                 (runtime.onModRemoved,lambda name:self.reset()),
                 (runtime.onModMoved,lambda name,a,b:self.reset())]
        # Independent of game state and process-local. No mod or profile is written.
        self.callbacks=changes
        for signal,fn in changes:
            if not signal(fn):return
        self.app=app
        self.reset()

    def reset(self):
        self.seq+=1
        self.result=None
        if not self.app or self.ended:return
        try:
            self.app.setProperty(self.wire+'Result','')
            self.current=json.dumps(dict(seq=self.seq,pid=os.getpid(),profile=str(self.profile),
                        mods=str(self.mods),mode=self.mode),sort_keys=True)
            self.app.setProperty(self.wire,self.current)
        except Exception:
            self.current=None

    def stop(self):
        self.ended=True
        if self.app:
            try:
                self.app.setProperty(self.wire+'Result','')
                self.app.setProperty(self.wire,'')
            except Exception:pass
        self.current=None
        self.app=None

    def claim(self,org,names):
        if not self.app or not self.current or self.ended or org is not self.org:return None
        marker=self.current
        reply=self.app.property(self.wire+'Result')
        self.app.setProperty(self.wire+'Result','')
        if not reply or not isinstance(reply,str) or len(reply)>512*1024:return None
        data=json.loads(reply)
        need(self.current==marker and self.app.property(self.wire)==data['context']==marker)
        need(self.profile==Path(org.profilePath()) and self.mods==Path(org.modsPath()))
        delay=time.perf_counter()-data['at']
        need(0<=delay<=3 and data['names']==order_digest(names))
        flags=data['bits']
        need(len(flags)==len(names)>0 and set(flags)<={'0','1'})
        need(hashlib.sha256((marker+flags).encode('ascii')).hexdigest()==data['mask'])
        rows=[(name,bit=='1')for name,bit in zip(names,flags)]
        self.stats.update(delay=delay,source=data['seconds'],count=data['count'],roots=data['roots'],
                          names=data['names'],n=len(rows),enabled=flags.count('1'),profile=order_digest(rows))
        return rows

    def read(self,org,runtime,names,active):
        if self.ended:return live_states(runtime,names,active)
        start=time.perf_counter()
        received=None
        before=self.seq
        try:
            received=self.claim(org,names)
            if received is not None:
                if self.mode=='check':
                    direct=live_states(runtime,names,active)
                    self.stats.update(compared=len(direct),match=received==direct)
                    if received!=direct:return direct
                else:
                    # Always ask the live interface for a rotating subset and both ends.
                    sample=set(range(os.getpid()%64,len(received),64))|{0,len(received)-1}
                    for idx in sorted(sample):
                        name,enabled=received[idx]
                        need(enabled==bool(runtime.state(name)&active))
                    self.stats['checks']=len(sample)
                need(before==self.seq and self.current and self.app.property(self.wire)==self.current)
                self.expected=received
                self.stats['reuse']=self.mode=='try'
                return received
        except Exception as error:
            self.stats['fallback']=type(error).__name__
        finally:
            self.stats['elapsed']=time.perf_counter()-start
            self.stop()
        return live_states(runtime,names,active)

    def check_after(self,org):
        # Diagnostic only. A shipping plugin never moves a full check to exit.
        if self.expected:
            import mobase
            mods=org.modList()
            current=live_states(mods,mods.allModsByProfilePriority(),mobase.ModState.ACTIVE)
            self.stats['exit_match']=current==self.expected
        self.expected=None


ACTIVITY=LiveOrder()
