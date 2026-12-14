// Loaded inside the MO2 adapter, after the original globals and helper functions.
::startup::dirs::Watch directoryWatch;
bool snapshotAvailable() noexcept {
    return g_mo2PreScanReady.load(std::memory_order_acquire) &&
        !g_mo2PreScanConsumed.load(std::memory_order_acquire) &&
        !g_mo2PreScanInvalidated.load(std::memory_order_acquire) &&
        !g_processDetaching.load(std::memory_order_acquire);
}

DWORD snapshotInventory(DWORD argc,LPCWSTR const* argv,DWORD bytes,void* result) noexcept {
    using ::startup::inventory::Result;
    if(!argv || !result || argc<6 || argc>64 || bytes!=sizeof(Result))return 1;
    if(!snapshotAvailable())return 2;
    if(!::TryAcquireSRWLockShared(&g_preScanSrwLock))return 3;
    struct Release {
        ~Release(){::ReleaseSRWLockShared(&g_preScanSrwLock);}
    } guard;
    try {
        for(DWORD i=1;i<argc;++i)if(!argv[i]||!*argv[i])return 1;
        const std::wstring mods=argv[2];
        const auto current=[&](){
            const auto now=::GetTickCount64();
            const auto then=g_mo2PreScanCompletedAtMs;
            return snapshotAvailable() && then && now>=then && now-then<=15000;
        };
        if(!current())return 4;
        if(const auto reason=directoryWatch.status(mods))return reason;
        const auto& entries=std::as_const(g_mo2PreScannedMods);
        const auto getDir=[&](const std::wstring& base)->const ScannedDir* {
            const std::wstring plain=base.substr(4);
            const auto it=entries.find(normalizeLowerPathW(plain));
            if(it==entries.end())return nullptr;
            const auto& entry=it->second;
            if(!entry.scanned.valid || !entry.scanned.fromPreScan || plain!=entry.origPathW ||
               entry.rootLastWriteTime==0)return nullptr;
            ::startup::inventory::require(entry.rootLastWriteTime==queryDirLastWriteTime(plain));
            return &entry.scanned.root;
        };
        const auto record=::startup::inventory::build(static_cast<int>(argc),argv,getDir);
        if(!record.reused)return 6;
        if(!current() || !directoryWatch.clean(mods))return 7;
        std::memcpy(result,&record,sizeof(record));
        return 0;
    }catch(...){return 8;}
}
