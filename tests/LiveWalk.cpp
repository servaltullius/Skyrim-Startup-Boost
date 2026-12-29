#include "../startup/walkcache/LiveSite.h"
#include "../startup/walkcache/GameSearch.h"
#include "../startup/walkcache/LiveDirectories.h"
#include "../startup/suite/ScopedImport.h"
#include <cstdio>
#include <filesystem>
#include <fstream>
using namespace startup::suite;
using namespace startup::suite::LiveWalk;
namespace fs=std::filesystem;

std::size_t asked{};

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
    Job job(dir.string()+"\\\\*",false);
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
BOOL WINAPI count(LPCSTR path,GET_FILEEX_INFO_LEVELS level,LPVOID out) {
    ++asked;
    return GetFileAttributesExA(path,level,out);
}
// Walks as the game does: it asks for the size of a file before it goes on to the next name.
bool play(Walk& w,const std::string& dir,std::size_t& files) {
    WIN32_FIND_DATAA row{};
    const HANDLE h=w.first((dir+"\\*").c_str(),&row,GetLastError());
    if (h==INVALID_HANDLE_VALUE) return false;
    bool ok=true;
    do {
        const auto path=dir+row.cFileName;
        if (row.dwFileAttributes&FILE_ATTRIBUTE_DIRECTORY) {
            if (std::strcmp(row.cFileName,".") && std::strcmp(row.cFileName,"..")) ok=play(w,path+"\\",files) && ok;
            continue;
        }
        ++files;
        WIN32_FILE_ATTRIBUTE_DATA real{},out{};
        ok=GetFileAttributesExA(path.c_str(),GetFileExInfoStandard,&real) && ok;
        SetLastError(77);
        if (const auto known=w.size(path.c_str(),&out,77))
            ok=*known && !std::memcmp(&out,&real,sizeof out) && GetLastError()==77 && ok;
        // The answer belongs to this file alone.
        ok=!w.size((dir+"other").c_str(),&out,0) && ok;
    } while (w.next(h,&row,GetLastError()));
    return w.close(h,GetLastError()) && ok;
}
bool sizeTest() {
    const auto base=fs::temp_directory_path()/("LiveWalk-size-"+std::to_string(GetCurrentProcessId()));
    if (!fs::create_directory(base)) return false;
    struct Remove {const fs::path& path; ~Remove(){std::error_code e; fs::remove_all(path,e);}} remove{base};
    const auto root=base/"data"/"MESHES";
    for (unsigned i=0;i<40;++i) {
        const auto dir=root/std::to_string(i);
        fs::create_directories(dir);
        for (unsigned k=0;k<100;++k) std::ofstream(dir/(std::to_string(k)+".nif"))<<std::string(i+k,'x');
    }
    const auto begin=[&](Walk& w,bool audit,bool game) {
        w.init(base.string()+"\\",audit);
        w.game=game;
        w.attributes=&count;
    };
    const auto settled=[](const Walk& w) {
        auto& job=*w.stack[w.depth-1].job;
        for (std::size_t i=0;i<job.rows.size();++i) {
            for (int n=0;file(job.rows[i].value) && !job.sizes[i].ready();++n) {
                if (n==500) return false;
                Sleep(10);
            }
        }
        return true;
    };
    const auto start=root.string()+"\\";
    for (const bool audit:{false,true}) {
        Walk w;
        begin(w,audit,true);
        std::size_t files{};
        asked=0;
        if (!play(w,start,files) || files!=4000 || w.different || w.failed || w.fallback ||
            w.sizes.used+w.sizes.checked+w.sizes.late!=4000 || w.sizes.checked!=asked ||
            (audit?w.sizes.used!=0 || !asked:asked>4)) return false;
    }
    // CRDW does not ask, and behind the function of another mod the game does not ask here. So no worker does.
    for (const bool game:{false,true}) {
        Walk w;
        begin(w,false,game);
        if (game) w.attributes=nullptr;
        std::size_t files{};
        if (!play(w,start,files) || files!=4000 || w.sizes.used || w.sizes.checked || w.sizes.late) return false;
    }
    const auto folder=root/"0";
    for (auto& e:fs::directory_iterator(root)) if (e.path()!=folder) fs::remove_all(e.path());
    const auto open=[&](Walk& w,WIN32_FIND_DATAA& row) {
        HANDLE h=w.first((start+"\\*").c_str(),&row,0);
        while (h!=INVALID_HANDLE_VALUE && std::strcmp(row.cFileName,"0")) if (!w.next(h,&row,0)) return false;
        h=w.first((start+"0\\\\*").c_str(),&row,0);
        while (h!=INVALID_HANDLE_VALUE && std::strcmp(row.cFileName,"7.nif")) if (!w.next(h,&row,0)) return false;
        return h!=INVALID_HANDLE_VALUE && settled(w);
    };
    const auto leave=[](Walk& w) {
        WIN32_FIND_DATAA row{};
        while (w.depth) {
            const auto h=w.stack[w.depth-1].handle;
            while (w.next(h,&row,0)) {}
            if (!w.close(h,0)) return false;
        }
        return true;
    };
    const auto target=(folder/"7.nif").string();
    // A file that changes after the worker asked: the comparison finds it and nothing is answered any more.
    {
        Walk w;
        WIN32_FIND_DATAA row{};
        WIN32_FILE_ATTRIBUTE_DATA out{};
        begin(w,true,true);
        if (!open(w,row)) return false;
        std::ofstream(target,std::ios::app)<<"more";
        const auto known=w.size(target.c_str(),&out,0);
        if (!known || !*known || out.nFileSizeLow!=11 || w.different!=1 || w.size(target.c_str(),&out,0) || !leave(w)) return false;
    }
    // A file with two names that was changed under the other one: the folder may still show the old size.
    const auto other=base/"other.nif";
    fs::create_hard_link(target,other);
    std::ofstream(other,std::ios::app)<<"through the other name";
    {
        Walk w;
        WIN32_FIND_DATAA row{};
        WIN32_FILE_ATTRIBUTE_DATA out{};
        begin(w,false,true);
        if (!open(w,row)) return false;
        w.sizes.used=1;  // Past the first answer, which is always compared.
        const auto known=w.size(target.c_str(),&out,0);
        std::printf("A file with two names: %lu bytes in the folder, %lu in the answer\n",row.nFileSizeLow,out.nFileSizeLow);
        if (!known || !*known || out.nFileSizeLow!=33 || w.different || !leave(w)) return false;
    }
    return true;
}
// A folder with a link to another folder is left to Windows, with everything below it. The folders beside it are not.
bool linkTest() {
    const auto base=fs::temp_directory_path()/("LiveWalk-link-"+std::to_string(GetCurrentProcessId()));
    if (!fs::create_directory(base)) return false;
    struct Remove {const fs::path& path; ~Remove(){std::error_code e; fs::remove_all(path,e);}} remove{base};
    const auto root=base/"data"/"MESHES",target=base/"target";
    for (const auto& dir:{root/"a",root/"b"/"plain",root/"c",target/"inside"}) {
        fs::create_directories(dir);
        std::ofstream(dir/"1.nif")<<"one";
        std::ofstream(dir/"2.nif")<<"second";
    }
    const auto link=root/"b"/"link";
    if (std::system(("mklink /J \""+link.string()+"\" \""+target.string()+"\" >nul").c_str()) ||
        !(GetFileAttributesW(link.c_str())&FILE_ATTRIBUTE_REPARSE_POINT)) return false;
    for (const bool audit:{false,true}) {
        Walk w;
        w.init(base.string()+"\\",audit);
        w.game=true;
        w.attributes=&count;
        std::size_t files{};
        // Windows opens b and the three folders below it. The root, a and c have answers.
        if (!play(w,root.string()+"\\",files) || files!=8 || w.fallback!=4 || w.opens!=3 || w.ends!=3 || w.files!=4 ||
            w.different || w.failed || w.depth) return false;
    }
    return true;
}
// Exactly one function of the game is its search object, and a changed byte or another import is refused.
int checkGame(HMODULE game) {
    ScopedImport opening{"FindFirstFileA",nullptr},reading{"FindNextFileA",nullptr};
    const auto image=PluginImage::view(game);
    if (!opening.locate(game,"KERNEL32.dll") || !reading.locate(game,"KERNEL32.dll")) return 20;
    const auto nt=image.read<IMAGE_NT_HEADERS64>(image.read<DWORD>(offsetof(IMAGE_DOS_HEADER,e_lfanew)));
    const auto rows=nt.OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXCEPTION];
    std::uintptr_t found{};
    PluginImage::Index size{};
    for (DWORD i=0;i<rows.Size;i+=sizeof(RUNTIME_FUNCTION)) {
        const auto row=image.read<RUNTIME_FUNCTION>(rows.VirtualAddress+i);
        // Any other function fails the check of the first import too. This skips its digest, which would take a minute.
        const auto back=image.base+row.BeginAddress+0x29;
        if (row.EndAddress-row.BeginAddress<0x29 ||
            image.base+image.relative(row.BeginAddress+0x29)!=reinterpret_cast<std::uintptr_t>(opening.slot)) continue;
        if (!gameSearch(game,back,opening.slot,reading.slot)) continue;
        if (found) return 21;
        found=back;
        size=row.EndAddress-row.BeginAddress;
    }
    if (!found) return 22;
    if (gameSearch(game,found,reading.slot,opening.slot) || gameSearch(game,found+1,opening.slot,reading.slot) ||
        gameSearch(game,0,opening.slot,reading.slot)) return 23;
    const auto code=reinterpret_cast<unsigned char*>(found-0x29);
    DWORD old{};
    if (!VirtualProtect(code,size,PAGE_WRITECOPY,&old)) return 24;
    unsigned refused{};
    for (PluginImage::Index i=0;i<size;++i) {
        code[i]^=0x40;
        refused+=!gameSearch(game,found,opening.slot,reading.slot);
        code[i]^=0x40;
    }
    if (refused!=size) return 25;
    std::printf("PASS search object of the game: %zu bytes\n",size);
    return 0;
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
    if (!sizeTest()) return 14;
    if (!linkTest()) return 15;
    std::printf("PASS a folder with a link goes to Windows, the folders beside it do not\n");
    std::printf("PASS sizes of the current file only, late answers, changed files and files with two names\n");
    std::printf("PASS bounded HKX reads, live names, eligibility, cancellation and completion\n");
    std::printf("PASS CRDW search slots, real handles, native order, nested searches, size changes and fallback\n");
    return 0;
}

int wmain(int argc,wchar_t** argv) {
    if (argc<2) return 1;
    for (int i=1;i<argc;++i) {
        const auto file=CreateFileW(argv[i],GENERIC_READ,FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE,
                                    nullptr,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,nullptr);
        if (file==INVALID_HANDLE_VALUE) return 2;
        const auto map=CreateFileMappingW(file,nullptr,PAGE_READONLY|SEC_IMAGE_NO_EXECUTE,0,0,nullptr);
        CloseHandle(file);
        if (!map) return 3;
        const auto base=MapViewOfFile(map,FILE_MAP_READ,0,0,0);
        CloseHandle(map);
        if (!base) return 4;
        // The first image is CRDW, the others are versions of the game.
        const auto rc=(i==1?check:checkGame)(static_cast<HMODULE>(base));
        if (!UnmapViewOfFile(base)) return 5;
        if (rc) return rc;
    }
    return 0;
}
