#include "../startup/walkcache/LiveSite.h"
#include "../startup/walkcache/LiveDirectories.h"
#include <cstdio>
#include <filesystem>
#include <fstream>
using namespace startup::suite;
using namespace startup::suite::LiveWalk;
namespace fs=std::filesystem;

bool hintLimits(const std::string& query) {
    const auto drained=[](const auto& task) {
        for (int i=0;i<500 && task->stats().pending;++i) Sleep(10);
        return !task->stats().pending;
    };
    // Use missing files to exercise enqueue limits without reading gigabytes.
    Row row{};
    strcpy_s(row.value.cFileName,"absent.hkx");
    row.value.nFileSizeLow=8u<<20;
    auto budget=AnimationRead::launch();
    if (!budget) return false;
    for (int i=0;i<257;++i) budget->submit(query,std::array{row});
    budget->cancel();
    if (!drained(budget)) return false;
    const auto count=budget->stats().queued;
    if (count<128 || count>256 || budget->stats().done) return false;
    row.value.nFileSizeLow=1;
    budget->submit(query,std::array{row});
    if (budget->stats().queued!=count) return false;
    auto limit=AnimationRead::launch();
    if (!limit) return false;
    const std::vector<Row> block(1024,row);
    for (int i=0;i<49;++i) limit->submit(query,block);
    limit->cancel();
    return drained(limit) && limit->stats().queued==49152 && !limit->stats().done;
}

bool hintTest() {
    const auto base=fs::temp_directory_path()/("Hkx-test-"+std::to_string(GetCurrentProcessId()));
    if (!fs::create_directory(base)) return false;
    const auto root=base/"OpenAnimationReplacer",group=root/"test",dir=group/"test";
    fs::create_directories(dir);
    std::ofstream(dir/"test.HKX",std::ios::binary)<<std::string(67000,'a');
    std::ofstream(dir/"empty.hkx");
    std::ofstream(dir/"test.hkx.bak")<<"abc";
    Job job(dir.string()+"\\\\*");
    job.scan();
    auto task=AnimationRead::launch();
    if (!task) return false;
    for (auto& row:job.rows) {
        if (std::strcmp(row.value.cFileName,"test.HKX")) continue;
        for (auto flag:{FILE_ATTRIBUTE_OFFLINE,FILE_ATTRIBUTE_DIRECTORY,FILE_ATTRIBUTE_REPARSE_POINT}) {
            auto bad=row;
            bad.value.dwFileAttributes|=flag;
            task->submit(job.path,std::array{bad});
        }
        auto large=row;
        large.value.nFileSizeLow=8388609;
        task->submit(job.path,std::array{large});
    }
    task->submit(job.path,job.rows);
    task->seal();
    task->submit(job.path,job.rows);
    for (int i=0;i<500 && task->stats().pending;++i) Sleep(10);
    const auto stats=task->stats();
    const bool limits=hintLimits(job.path);
    job.close();
    fs::remove(dir/"test.HKX");
    fs::remove(dir/"empty.hkx");
    fs::remove(dir/"test.hkx.bak");
    for (auto& p:{dir,group,root,base}) fs::remove(p);
    return limits && job.valid && stats.queued==1 && stats.done==1 && stats.bytes==67000 && !stats.pending &&
        AnimationRead::folder("data\\MESHES\\DYNAMICANIMATIONREPLACER\\\\x\\\\y\\\\*") &&
        !AnimationRead::folder("data\\MESHES\\OpenAnimationReplacer\\a\\*") &&
        !AnimationRead::folder("data\\MESHES\\OpenAnimationReplacer\\a.mohidden\\b\\*") &&
        !AnimationRead::folder("data\\MESHES\\NotOpenAnimationReplacer\\a\\b\\*");
}

bool visit(Walk& w,const std::string& dir) {
    WIN32_FIND_DATAA out{};
    HANDLE h=w.first((dir+"\\*").c_str(),&out,GetLastError());
    if (h==INVALID_HANDLE_VALUE) return false;
    bool ok=true;
    do {
        if ((out.dwFileAttributes&FILE_ATTRIBUTE_DIRECTORY) &&
            std::strcmp(out.cFileName,".") && std::strcmp(out.cFileName,".."))
            ok=visit(w,dir+out.cFileName+"\\") && ok;
    } while (w.next(h,&out,GetLastError()));
    if (GetLastError()!=ERROR_NO_MORE_FILES) ok=false;
    return w.close(h,GetLastError()) && ok;
}
bool treeTest() {
    const auto base=fs::temp_directory_path()/("LiveWalk-test-"+std::to_string(GetCurrentProcessId()));
    if (!fs::create_directory(base)) return false;
    const auto data=base/"data",root=data/"MESHES";
    fs::create_directories(root);
    for (unsigned i=0;i<1000;++i) {
        const auto dir=root/std::to_string(i);
        fs::create_directory(dir);
        std::ofstream(dir/"file.nif")<<i;
    }
    const auto test=[&](bool audit,std::uint64_t& hash) {
        Walk w;
        w.init(base.string()+"\\",audit);
        if (visit(w,(data/"GRASS").string()+"\\") || w.fallback!=1 || w.failed ||
            visit(w,(data/"UnknownRoot").string()+"\\") || w.fallback!=2 || w.failed) return false;
        if (!visit(w,root.string()+"\\") || w.opens!=1001 || w.ends!=1001 ||
            w.depth || w.different || w.failed || w.files!=1000 ||
            w.checked+w.used!=1001 || w.checked!=(audit?1001u:8u)) return false;
        w.team.finish();
        hash=w.sequence;
        WIN32_FIND_DATAA out{};
        return w.first((root.string()+"\\not-found\\*").c_str(),&out,0)==INVALID_HANDLE_VALUE &&
               w.fallback==3 && !w.failed && GetLastError()==ERROR_PATH_NOT_FOUND;
    };
    std::uint64_t a{},b{},c{};
    const bool valid=test(true,a) && test(false,b);
    std::ofstream(root/"100"/"file.nif",std::ios::app)<<"extended";
    const bool changed=test(false,c);
    for (unsigned i=0;i<1000;++i) {
        const auto dir=root/std::to_string(i);
        fs::remove(dir/"file.nif");
        fs::remove(dir);
    }
    fs::remove(root);
    fs::remove(data);
    fs::remove(base);
    return valid && changed && a==b && b!=c;
}
int check(HMODULE mod) {
    const Reader r{{PluginImage::mapped(mod)}};
    const auto site=r.find();
    if (!site) return 7;
    std::vector<unsigned char> copy(r.data.size());
    for (auto b:{r.code,r.constants})
        std::memcpy(copy.data()+b.begin,r.data.data()+b.begin,b.end-b.begin);
    Reader alt=r;
    alt.data=copy;
    if (alt.find()!=site) return 8;
    for (auto address:{site.first-1,site.first-19,site.next-1,site.close-1,site.first+0xc4}) {
        copy[address-r.base]^=1;
        if (alt.find()) return 9;
        copy[address-r.base]^=1;
    }
    copy[site.first-r.base-0x9e+0x1e4]^=1;
    if (alt.find()!=site) return 11;
    copy[site.first-r.base-0x9e+0x1e3]^=1;
    if (alt.find()) return 12;
    if (!treeTest()) return 10;
    if (!hintTest()) return 13;
    std::printf("PASS bounded HKX reads, live names, eligibility, cancellation and completion\n");
    std::printf("PASS CRDW search slots, real handles, native order, nested searches, size changes and fallback\n");
    return 0;
}

int wmain(int argc,wchar_t** argv) {
    if (argc!=2) return 1;
    for (int i=1;i<=1;++i) {
        const auto file=CreateFileW(argv[i],GENERIC_READ,FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE,
                                    nullptr,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,nullptr);
        if (file==INVALID_HANDLE_VALUE) return 2;
        const auto map=CreateFileMappingW(file,nullptr,PAGE_READONLY|SEC_IMAGE_NO_EXECUTE,0,0,nullptr);
        CloseHandle(file);
        if (!map) return 3;
        const auto base=MapViewOfFile(map,FILE_MAP_READ,0,0,0);
        CloseHandle(map);
        if (!base) return 4;
        const auto rc=check(static_cast<HMODULE>(base));
        if (!UnmapViewOfFile(base)) return 5;
        if (rc) return rc;
    }
    return 0;
}
