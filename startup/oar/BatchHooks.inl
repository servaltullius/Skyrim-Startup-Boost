// Included inside SuiteOar's private namespace. The original project callback
// runs within SubMod's project read lock after its animation and parent work.
// Only the fixed-point part of this callback is redundant.
struct Batches {
    std::unordered_map<void*,ProjectBatch> projects;
    bool updating{};
    std::size_t submods{}, visits{}, skipped{}, bypassed{}, proven{}, different{};
};
std::array<void*,5> batchTargets{};
bool batching{}, batchAudit{};
using Visit=void(*)(void*,void**);
Visit visit{};
void* (*getValue)(void*,bool){};
void (*registerMod)(void*,void*){};
std::atomic_uint64_t gets{}, adds{}, waits{}, getNs{}, addNs{}, waitNs{};
int (*waitTask)(void*){};
void (*updateSubmod)(void*){};

void submod(void* self) {
    auto* s=current;
    if (!s || !s->batches) return updateSubmod(self);
    auto& stats=*s->batches;
    if (stats.updating || reinterpret_cast<Address>(_ReturnAddress())-image!=0x18e214) {
        s->failed=true;
        return updateSubmod(self);
    }
    ++stats.submods;
    stats.updating=true;
    struct Reset { bool& flag; ~Reset() { flag=false; } } reset{stats.updating};
    updateSubmod(self);
}

void project(void* fn,void** arg) {
    auto* s=current;
    if (!s || !s->batches || !s->batches->updating || s->failed || !arg || !*arg ||
        reinterpret_cast<Address>(_ReturnAddress())-image!=0x1dc823)
        return visit(fn,arg);
    auto& stats=*s->batches;
    auto* key=*arg;
    ProjectBatch* state{};
    try { state=&stats.projects[key]; }
    catch (const std::bad_alloc&) { s->failed=true; return visit(fn,arg); }
    ++stats.visits;
    const auto count=field<std::size_t>(key,0x10);
    if (state->enter(field<void*>(key,8),count,batchAudit)) {
        ++stats.skipped;
        stats.bypassed+=count;
        return;
    }
    const auto before=s->updates, repeated=s->repeated;
    visit(fn,arg);
    state->observe(s->updates-before,s->repeated-repeated,s->failed);
    if (state->failed) {
        ++stats.different;
        s->failed=true;  // all subsequent calls go directly to native refresh
        enabled=false;
    } else if (state->ready) stats.proven+=count;
}

using Clock=std::chrono::steady_clock;
std::uint64_t elapsed(Clock::time_point begin) {
    return std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-begin).count();
}
void* timedGet(void* state,bool once) {
    if (!initial || reinterpret_cast<Address>(_ReturnAddress())-image!=0x18eea6)
        return getValue(state,once);
    const auto start=Clock::now();
    auto* value=getValue(state,once);
    getNs+=elapsed(start);
    ++gets;
    return value;
}
int timedWait(void* task) {
    if (!initial || reinterpret_cast<Address>(_ReturnAddress())-image!=0x1c72e9)
        return waitTask(task);
    const auto start=Clock::now();
    auto status=waitTask(task);
    waitNs+=elapsed(start);
    ++waits;
    return status;
}
void timedRegister(void* self,void* result) {
    if (!initial || reinterpret_cast<Address>(_ReturnAddress())-image!=0x18f060)
        return registerMod(self,result);
    const auto start=Clock::now();
    registerMod(self,result);
    addNs+=elapsed(start);
    ++adds;
}
template<class Verify>
void startBatch(Verify same) {
    batchAudit=settings().audit(Module::OarBatch) || audit;
    auto matches=[](Address slot,Address fn){return *reinterpret_cast<Address*>(image+slot)==image+fn;};
    auto hook=[](unsigned i,Address offset,auto callback,auto& orig){
        batchTargets[i]=reinterpret_cast<void*>(image+offset);
        return MH_CreateHook(batchTargets[i],reinterpret_cast<void*>(callback),
            reinterpret_cast<void**>(&orig))==MH_OK;
    };
    batching=matches(0x2e0270,0x1dd130) && matches(0x2e0238,0x1dcf30) && matches(0x2df828,0x1c72b0) &&
        same(0x1d4c00,0x1d4c66,"83010730D094207A1C6F673B091D41C4C1FCF61D34FE1AAC685315B4F70347E5") &&
        same(0x1cbf80,0x1cbf8e,"DCDAC704CF62ADA0AF2064CD6CBDA4B6A8DBA2FDD2BBF29847088C2D2063806F") &&
        same(0x1f6800,0x1f6aa9,"3325AC0C7F19B863738D01D90B0CDE6B1D5F8DAA3AC3DA458D44879F8425A13F") &&
        same(0x1d03d0,0x1d0763,"4CD1380B12C03DE88F9AE7616C5A2E6D1CE5EA0262BFAD70703D3E4BC9BC6775") &&
        same(0x18ea40,0x18fe1d,"2551E04328BC1DD4365527D65178292D5AAD31F7C7CD4B9287B64EB0B6F189B1") &&
        same(0x1c72b0,0x1c743d,"F476944581B7D3605ED9CDE0A3984A2547A7074778D51065395BB6AC5250B0DA") &&
        same(0x1c8e20,0x1c8f7a,"19CCEB4D188C8804B6568DC62AA65AD90145048B776DA78081D6A278DAABC875") &&
        same(0x18bd50,0x18c09a,"13AA0BFB2333A27D0955495125772384C8D1836E0C7750CDCB3C0D02A4EEC07A") &&
        hook(0,0x1dd130,project,visit) && hook(1,0x1c72b0,timedGet,getValue) &&
        hook(2,0x18bd50,timedRegister,registerMod) && hook(3,0x1c8e20,timedWait,waitTask) &&
        hook(4,0x1dc710,submod,updateSubmod) && SuiteMinHook::enableTargets(batchTargets)==MH_OK;
    if (batching && batchAudit) audit=true;
    SKSE::log::info("OAR_BATCH_START installed={} audit={}",int(batching),int(batchAudit));
}
void finishBatch() {
    const auto status=SuiteMinHook::disableTargets(batchTargets);
    SKSE::log::info("OAR_ADD gets={} get_ns={} adds={} add_ns={} waits={} wait_ns={} disable={}",
        gets.load(),getNs.load(),adds.load(),addNs.load(),waits.load(),waitNs.load(),int(status));
}
