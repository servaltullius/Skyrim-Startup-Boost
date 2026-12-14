"""A bounded first-read experiment, using the same cache storage and write locks."""
from pathlib import Path
import sys,hashlib,argparse
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from startup.formpages import prepare as pages
from startup.formpages.prepare import replace,same,properties

WORK=ROOT/'.local/read116'
OUT=ROOT/'.local/efRead116'
REFERENCE='9576E6C1235AB2E06E599AD0CFD109FDC545E5789DCF4FC560726E403D220EF0'


def index(s):
    s=replace(s,'    std::size_t pages{}, branches{}, allocated{}, cap{};',
              '''    std::size_t pages{}, branches{}, allocated{}, cap{};
    std::uint64_t single{}, singleHits{};''')
    s=replace(s,'        std::size_t pages{}, branches{};',
              '''        std::size_t pages{}, branches{};
        std::uint64_t single{}, singleHits{};''')
    s=replace(s,'    Mode mode_{Mode::reference};','''    std::atomic<bool> firstRead_{false};
    Mode mode_{Mode::reference};''')
    s=replace(s,'''    T* find(Key id) {
        if (mode_ == Mode::reference) return old_.find(id);
        auto& s = stripe(id);
        std::shared_lock guard(s.lock);
        auto pos = locate(id, s, false);
        s.reads.fetch_add(1, relaxed);''','''    void startup(bool value) noexcept { firstRead_.store(value, std::memory_order_release); }
    // The same stripe protects the lookup and the plain counters. Never
    // wait for exclusive ownership on a read. A concurrent reader or
    // writer sends the call through the original shared lock instead.
    T* find(Key id) {
        if (mode_ == Mode::reference) return old_.find(id);
        auto& s = stripe(id);
        if (firstRead_.load(std::memory_order_acquire)) {
            std::unique_lock guard(s.lock, std::try_to_lock);
            if (guard.owns_lock() && firstRead_.load(std::memory_order_acquire))
                return locked<true>(s,id);
        }
        std::shared_lock guard(s.lock);
        return locked<false>(s,id);
    }

private:
    template<bool Single>
    T* locked(Stripe& s, Key id) {
        auto pos = locate(id, s, false);
        if constexpr (Single) ++s.single;
        else s.reads.fetch_add(1, relaxed);''')
    s=replace(s,'''        if (result) s.hits.fetch_add(1, relaxed);
        return result;
    }''','''        if (result) {
            if constexpr (Single) ++s.singleHits;
            else s.hits.fetch_add(1, relaxed);
        }
        return result;
    }
public:''')
    return replace(s,'''            r.reads += s.reads.load(relaxed);
            r.hits += s.hits.load(relaxed);''','''            r.reads += s.reads.load(relaxed)+s.single;
            r.hits += s.hits.load(relaxed)+s.singleHits;
            r.single += s.single;
            r.singleHits += s.singleHits;''')


def plugin(s):
    s=replace(s,'    enabled=true;',r'''    enabled=true;
    DWORD prev=::GetLastError();
    auto flags=::GetFileAttributesW(L"Data\\SKSE\\Plugins\\SkyrimStartupRead.fast");
    ::SetLastError(prev);
    table.startup(flags!=INVALID_FILE_ATTRIBUTES &&
                  !(flags&(FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT)));''')
    s=replace(s,'    auto r=table.snapshot();','''    table.startup(false);
    auto r=table.snapshot();
    logger::info("StartupRead1 {} {} {} {}"sv,stage,::GetCurrentProcessId(),r.single,r.singleHits);''')
    return s


def generated():
    return {k:f((pages.HERE/k).read_text('utf8'))for k,f in
            [('Index.h',index),('Original.h',lambda s:s),('Plugin.h',plugin)]}


def prepare():
    pages.WORK=WORK
    pages.prepare()
    for name,data in generated().items():
        (WORK/'src/formpages'/name).write_text(data,encoding='utf8',newline='\n')


def verify():
    src=ROOT/'.local/efPaged95/EngineFixes.dll'
    result=OUT/'EngineFixes.dll'
    same(hashlib.sha256(src.read_bytes()).hexdigest().upper()==REFERENCE,'wrong source image')
    for k,s in generated().items():
        same((WORK/'src/formpages'/k).read_text('utf8')==s,'header drift')
    for f in ['src/patches/form_caching.h','src/main.cpp']:
        same((WORK/f).read_bytes()==(ROOT/'.local/paged95'/f).read_bytes(),'source drift')
    same(properties(src)==properties(result),'engine module interface changed')
    raw=result.read_bytes()
    same(b'StartupFormPages1' in raw and b'StartupRead1' in raw,'bad build')
    print(hashlib.sha256(raw).hexdigest().upper())


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--verify',action='store_true')
    if parser.parse_args().verify:verify()
    else:prepare()
