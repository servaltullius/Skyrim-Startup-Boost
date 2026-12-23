#include "PCH.h"
#include "../suite/Compatibility.h"
#include "OverlaySize.h"
#include "../suite/SuiteModules.h"
#include "../suite/SuiteMinHook.h"
#include "../oar/NameScanGate.h"
#include "../records/BackgroundIndex.h"
#include "ImageSite.h"
#include "PreparedIcons.h"
#include <intrin.h>
#include <map>
#include <objbase.h>

namespace startup::suite::Images {
    bool render(const std::string&,Icon&);
    namespace {
        namespace fs=std::filesystem;
        using Byte=unsigned char;
        using Parse=void*(*)(char*,const char*,float);
        using Raster=void(*)(void*,void*,float,float,float,Byte*,int,int,int);
        // These objects belong to Photo Mode. Only its own decoder, move and
        // release functions construct, transfer and free the pixel storage.
        struct Surface {
            std::size_t width,height;
            unsigned format;
            std::size_t row,slice;
            Byte* pixels;
        };
        struct Scratch {
            std::size_t count,bytes;
            std::size_t width,height,depth,array,mips;
            unsigned flags,flags2,format,dimension;
            Surface* image;
            Byte* pixels;
            bool valid() const {
                return count==1 && fits(width,height) && bytes==width*height*4 &&
                    depth==1 && array==1 && mips==1 && image && pixels && image->pixels==pixels &&
                    image->format==format && image->height==height && image->width==width &&
                    image->row==width*4 && image->slice==bytes;
            }
        };
        static_assert(sizeof(Scratch)==88 && offsetof(Scratch,image)==72 && sizeof(Surface)==48);
        using Decode=HRESULT(*)(const wchar_t*,unsigned,void*,Scratch*,void*);
        using Resize=HRESULT(*)(const Surface*,std::size_t,std::size_t,unsigned,Scratch*);
        constexpr unsigned cubicFilter=0x300000;
        Resize resizeNative{};
        void* resizeTarget{};
        std::uintptr_t resizeFrom{};
        bool resizeActive{};
        using Release=void(*)(Scratch*);
        using Move=Scratch*(*)(Scratch*,Scratch*);
        Parse parse{};
        Raster raster{};
        Decode decode{};
        Photo photo;
        Wheel wheel;
        bool active{},closed{},audit{};
        OarNameScan::Gate iconGate,photoGate;
        bool iconActive{},photoActive{};
        std::mutex lifetime;

        struct Overlay {
            records::Identity id;
            Scratch data{},scaled{};
            Release release;
            explicit Overlay(Release fn):release(fn) {}
            Overlay(const Overlay&)=delete;
            ~Overlay(){ release(&scaled); release(&data); }
        };
        using Icons=std::map<std::string,Icon,std::less<>>;
        using Photos=std::map<std::wstring,Overlay,std::less<>>;
        struct Work {
            Icons icons;
            Photos photos;
            std::atomic_bool iconsReady{},photosReady{},cancel{};
            bool collectIcons() {
                std::size_t allocated{},count{};
                for (auto dir:{L"icons",L"icons_custom"}) {
                    auto path=fs::path(L"Data\\SKSE\\Plugins\\Wheeler\\resources")/dir;
                    if (!fs::is_directory(path) || fs::is_symlink(path)) continue;
                    for (const auto& item:fs::directory_iterator(path)) {
                        if (cancel.load() || ++count>4096) return false;
                        if (item.path().extension()!=L".svg" || item.is_symlink() || !item.is_regular_file()) continue;
                        const auto name=item.path().filename().wstring();
                        if (std::wstring_view(dir)==L"icons_custom" && !name.starts_with(L"FID_") &&
                            !name.starts_with(L"KWD_")) continue;
                        records::File file(item.path());
                        records::Identity id;
                        if (!id.assign(file.h) || id.info.nFileSizeLow>256*1024) continue;
                        std::string text(id.info.nFileSizeLow,0);
                        DWORD n{};
                        if (!ReadFile(file.h,text.data(),id.info.nFileSizeLow,&n,nullptr) || n!=text.size() ||
                            !id.matches(file.h) || icons.contains(text)) continue;
                        Icon icon;
                        if (!render(text,icon)) continue;
                        allocated+=icon.data.capacity()*4+text.capacity()+sizeof(Icon);
                        if (allocated>192ull*1024*1024) return false;
                        icons.emplace(std::move(text),std::move(icon));
                    }
                }
                return true;
            }
            bool collectPhotos(bool buttons=false) {
                const auto com=CoInitializeEx(nullptr,COINIT_MULTITHREADED);
                if (FAILED(com)) return false;
                struct Done { ~Done(){ CoUninitialize(); } } done;
                const fs::path path(buttons?L"Data/Interface/ImGuiIcons/Icons":L"Data\\Interface\\PhotoMode\\Overlays");
                if (!fs::is_directory(path) || fs::is_symlink(path)) return false;
                std::size_t count{};
                for (const auto& item:fs::recursive_directory_iterator(path)) {
                    if (cancel.load() || ++count>256) return false;
                    if (item.path().extension()!=L".png" || item.is_symlink() || !item.is_regular_file()) continue;
                    if (photos.size()>=(buttons?256u:24u)) break;
                    // At most 24 originals (760 MiB) and, only with additional
                    // headroom, 24 QHD surfaces (338 MiB). No persistent cache.
                    records::File file(item.path());
                    records::Identity id;
                    Byte header[29]{};
                    Extent expected;
                    DWORD n{};
                    if (!id.assign(file.h) || id.info.nFileSizeLow>32u*1024*1024 ||
                        !ReadFile(file.h,header,sizeof(header),&n,nullptr) || n!=sizeof(header) ||
                        !expected.read(header) || (buttons && (expected.w>256 || expected.h>256 ||
                            id.info.nFileSizeLow>512u*1024))) continue;
                    const auto name=buttons?item.path().generic_wstring():item.path().wstring();
                    auto [it,unique]=photos.try_emplace(name,reinterpret_cast<Release>(photo.release));
                    if (!unique) return false;
                    auto& overlay=it->second;
                    alignas(16) Byte emptyCallback[64]{};
                    if (decode(name.c_str(),buttons?0x21:0x20,nullptr,&overlay.data,emptyCallback)!=S_OK ||
                        !overlay.data.valid() || overlay.data.width!=expected.w || overlay.data.height!=expected.h ||
                        !id.matches(file.h)) {
                        photos.erase(it);
                        continue;
                    }
                    overlay.id=id;
                    if (!buttons && resizeActive && expected.w==3840 && expected.h==2160 && !cancel.load()) {
                        auto& result=overlay.scaled;
                        if (resizeNative(overlay.data.image,2560,1440,cubicFilter,&result)!=S_OK ||
                            !result.valid() || result.width!=2560 || result.height!=1440 ||
                            result.format!=overlay.data.format) {
                            overlay.release(&result);
                            result={};
                        }
                    }
                }
                return true;
            }
        };
        std::shared_ptr<Work> work;
        // One independent producer per plugin. A delayed decoder cannot
        // hold up the other producer or the menu. Each task retains its
        // own storage until return, including after an early cancellation.
        struct Task {
            std::shared_ptr<Work> state;
            bool svg;
            static DWORD WINAPI run(void* raw) noexcept {
                std::unique_ptr<Task> task(static_cast<Task*>(raw));
                auto& w=*task->state;
                try {
                    if (w.cancel.load()) return 0;
                    const bool ok=task->svg?w.collectIcons():w.collectPhotos();
                    auto& ready=task->svg?w.iconsReady:w.photosReady;
                    if (ok && !w.cancel.load()) ready.store(true,std::memory_order_release);
                } catch (...) { /* This consumer remains native. */ }
                return 0;
            }
            static bool launch(bool icons) noexcept {
                auto* job=new (std::nothrow) Task{work,icons};
                if (!job) return false;
                auto thread=CreateThread(nullptr,0,run,job,0,nullptr);
                if (!thread) { delete job; return false; }
                CloseHandle(thread);
                return true;
            }
        };
        struct Leave { OarNameScan::Gate& gate; ~Leave(){ gate.commit(0); } };

        struct Counts {
            unsigned native{},eligible{},checked{},used{},different{};
            std::uint64_t pixels{},sequence{14695981039346656037ull};
            void feed(std::uint64_t id) {
                sequence=(sequence^id)*1099511628211ull;
            }
            void log(const char* component) const {
                SKSE::log::info("IMAGE_COUNTS part={} native={} eligible={} used={} checked={} different={} pixels={} sequence={:016x}",
                    component,native,eligible,used,checked,different,pixels,sequence);
            }
        } icons,photos;
        const Icon* pending{};
        void* parsed{};
        void* onParse(char* input,const char* units,float dpi) {
            if (reinterpret_cast<std::uintptr_t>(_ReturnAddress())!=wheel.fromParse ||
                !iconGate.begin(GetCurrentThreadId())) return parse(input,units,dpi);
            Leave leave{iconGate};
            pending=nullptr;
            if (work->iconsReady.load(std::memory_order_acquire) && input && units && dpi==96 &&
                !std::strcmp(units,"px") && !icons.different) {
                const auto it=work->icons.find(std::string_view(input));
                if (it!=work->icons.end()) {
                    pending=&it->second;
                    for (unsigned char c:it->first) icons.feed(c);
                }
            }
            parsed=parse(input,units,dpi);
            return parsed;
        }
        void onRaster(void* state,void* image,float x,float y,float scale,Byte* dst,int w,int h,int pitch) {
            if (reinterpret_cast<std::uintptr_t>(_ReturnAddress())!=wheel.fromRaster ||
                !iconGate.begin(GetCurrentThreadId())) return raster(state,image,x,y,scale,dst,w,h,pitch);
            Leave leave{iconGate};
            auto* entry=std::exchange(pending,nullptr);
            if (!entry || !state || !image || parsed!=image || x!=0 || y!=0 || scale!=1 || !dst ||
                w!=entry->width || h!=entry->height || pitch!=w*4 || reinterpret_cast<std::uintptr_t>(dst)%4) {
                ++icons.native;
                return raster(state,image,x,y,scale,dst,w,h,pitch);
            }
            ++icons.eligible;
            icons.pixels+=std::size_t(w)*h;
            icons.feed(w);
            icons.feed(h);
            auto* words=reinterpret_cast<Icon::Word*>(dst);
            if (audit || icons.eligible<=32 || icons.eligible%64==0) {
                ++icons.checked;
                raster(state,image,x,y,scale,dst,w,h,pitch);
                if (!entry->emit(words,true)) ++icons.different;
            } else if (entry->emit(words,false)) ++icons.used;
            else {
                ++icons.different;
                raster(state,image,x,y,scale,dst,w,h,pitch);
            }
        }
        Overlay* lookup(const wchar_t* path) noexcept {
            try {
                if (!work->photosReady.load(std::memory_order_acquire)) return nullptr;
                const auto it=work->photos.find(std::wstring_view(path));
                if (it==work->photos.end() || !it->second.data.valid()) return nullptr;
                records::File file(fs::path{path});
                if (it->second.id.matches(file.h)) return &it->second;
            } catch (...) {}
            return nullptr;
        }
        ValidatedSizes sizes,scaledSizes;
        struct PendingResize {
            const Surface* image{};
            const Byte* pixels{};
            Scratch* scaled{};
        } nextResize;
        Counts resizes;
        HRESULT onResize(const Surface* src,std::size_t w,std::size_t h,unsigned flags,Scratch* dst) {
            if (reinterpret_cast<std::uintptr_t>(_ReturnAddress())!=resizeFrom ||
                !photoGate.begin(GetCurrentThreadId())) return resizeNative(src,w,h,flags,dst);
            Leave leave{photoGate};
            const auto current=nextResize;
            nextResize={};
            if (!current.scaled || src!=current.image || src->pixels!=current.pixels ||
                src->width!=3840 || src->height!=2160 || src->row!=3840*4 || src->slice!=3840*2160*4 ||
                w!=2560 || h!=1440 || flags!=cubicFilter || current.scaled->format!=src->format ||
                !dst || dst->count || dst->bytes || dst->pixels || dst->image || resizes.different) {
                ++resizes.native;
                return resizeNative(src,w,h,flags,dst);
            }
            auto& prepared=*current.scaled;
            ++resizes.eligible;
            resizes.pixels+=w*h;
            resizes.feed(src->format);
            if (audit || !scaledSizes.contains(w,h,src->format)) {
                ++resizes.checked;
                const auto hr=resizeNative(src,w,h,flags,dst);
                if (hr!=S_OK || !dst->valid() || std::memcmp(dst,&prepared,offsetof(Scratch,image)) ||
                    std::memcmp(dst->pixels,prepared.pixels,prepared.bytes)) ++resizes.different;
                else scaledSizes.remember(w,h,src->format);
                return hr;
            }
            reinterpret_cast<Move>(photo.move)(dst,&prepared);
            ++resizes.used;
            return S_OK;
        }
        HRESULT onLoad(const wchar_t* path,unsigned flags,void* metadata,Scratch* dst,void* callback) {
            if (reinterpret_cast<std::uintptr_t>(_ReturnAddress())!=photo.caller ||
                !photoGate.begin(GetCurrentThreadId())) return decode(path,flags,metadata,dst,callback);
            Leave leave{photoGate};
            nextResize={};
            if (!path || !dst || !callback || metadata || flags!=0x20 || dst->count || dst->bytes ||
                dst->pixels || dst->image) return decode(path,flags,metadata,dst,callback);
            void* fn{};
            std::memcpy(&fn,static_cast<Byte*>(callback)+56,8);
            auto* item=fn || photos.different?nullptr:lookup(path);
            if (!item) {
                ++photos.native;
                return decode(path,flags,metadata,dst,callback);
            }
            auto& src=item->data;
            ++photos.eligible;
            photos.pixels+=src.width*src.height;
            for (auto p=path;*p;++p) photos.feed(*p);
            photos.feed(src.width);
            photos.feed(src.height);
            photos.feed(src.format);
            if (audit || !sizes.contains(src.width,src.height,src.format)) {
                ++photos.checked;
                const auto hr=decode(path,flags,metadata,dst,callback);
                if (hr!=S_OK || !dst->valid() || std::memcmp(dst,&src,offsetof(Scratch,image)) ||
                    std::memcmp(src.pixels,dst->pixels,src.bytes)) ++photos.different;
                else sizes.remember(src.width,src.height,src.format);
                if (photos.different) return hr;
            } else {
                reinterpret_cast<Move>(photo.move)(dst,&src);
                ++photos.used;
            }
            // The plugin decides whether to resize. Only its immediately
            // following call on this exact decoded image can consume the hint.
            if (resizeActive && item->scaled.valid() && dst->valid())
                nextResize={dst->image,dst->pixels,&item->scaled};
            return S_OK;
        }
        void* iconTargets[2]{};
        void* photoTargets[1]{};
        // Newer Photo Mode consumes icons in parallel before InputLoaded.
        // Keep GPU upload and scaling in the plugin. Only move a decoded
        // surface once, under the lock, to a verified empty destination.
        std::mutex buttonLock;
        std::shared_ptr<Work> buttonWork;
        bool buttonHandled{},buttonInstalled{},buttonOpen{},buttonAudit{};
        constexpr compat::Feature buttonsFeature{"PhotoMode",L"po3_PhotoMode.dll","wic_icons"};
        DWORD WINAPI buildButtons(void* raw) noexcept {
            std::unique_ptr<std::shared_ptr<Work>> ref(static_cast<std::shared_ptr<Work>*>(raw));
            auto& w=**ref;
            try {
                if (w.collectPhotos(true) && !w.cancel.load()) w.photosReady.store(true);
            } catch (...) {}
            return 0;
        }
        HRESULT onButton(const wchar_t* path,unsigned flags,void* metadata,Scratch* dst,void* callback) {
            if (reinterpret_cast<std::uintptr_t>(_ReturnAddress())!=photo.caller || flags!=0x21 ||
                !path || !dst || !callback || metadata || dst->count || dst->bytes || dst->image || dst->pixels)
                return decode(path,flags,metadata,dst,callback);
            void* fn{};
            std::memcpy(&fn,static_cast<Byte*>(callback)+56,8);
            if (!fn) try {
                // The producer publishes an immutable map. File operations
                // and fallback decodes must not serialize parallel consumers.
                std::shared_ptr<Work> state;
                {
                    std::lock_guard lock(buttonLock);
                    if (buttonOpen && buttonWork->photosReady.load()) state=buttonWork;
                }
                if (state) {
                    auto it=state->photos.find(std::wstring_view(path));
                    if (it!=state->photos.end()) {
                        records::File file(fs::path{path});
                        if (it->second.id.matches(file.h)) {
                            std::unique_lock lock(buttonLock);
                            auto& src=it->second.data;
                            if (buttonOpen && !photos.different && src.valid()) {
                                ++photos.eligible;
                                photos.pixels+=src.width*src.height;
                                if (buttonAudit || !sizes.contains(src.width,src.height,src.format)) {
                                    ++photos.checked;
                                    const auto hr=decode(path,flags,metadata,dst,callback);
                                    if (hr!=S_OK || !dst->valid() ||
                                        std::memcmp(dst,&src,offsetof(Scratch,image)) ||
                                        std::memcmp(src.pixels,dst->pixels,src.bytes)) ++photos.different;
                                    else sizes.remember(src.width,src.height,src.format);
                                    return hr;
                                }
                                // Exact 88-byte layout, empty target and the
                                // plugin's own Release on both sides.
                                *dst=std::exchange(src,Scratch{});
                                ++photos.used;
                                return S_OK;
                            }
                        }
                    }
                }
            } catch (...) {}
            return decode(path,flags,metadata,dst,callback);
        }
        void closeButtons(const char* failure=nullptr) {
            if (!buttonInstalled) return;
            bool ready{};
            {
                std::lock_guard lock(buttonLock);
                buttonOpen=false;
                ready=buttonWork->photosReady.load();
                buttonWork->cancel.store(true);
                buttonWork.reset();
            }
            const auto status=SuiteMinHook::disableTargets(photoTargets);
            if (failure || !ready) buttonsFeature.report(failure?failure:"unready",0,0,0,status!=MH_OK);
            else buttonsFeature.finish(buttonAudit,photos.checked,photos.used,photos.different,status!=MH_OK);
            photos.log("buttons");
            buttonInstalled=false;
        }
        bool installIcons() {
            if (!wheel) return false;
            iconTargets[0]=reinterpret_cast<void*>(wheel.parse);
            iconTargets[1]=reinterpret_cast<void*>(wheel.raster);
            return MH_CreateHook(iconTargets[0],reinterpret_cast<void*>(&onParse),reinterpret_cast<void**>(&parse))==MH_OK &&
                MH_CreateHook(iconTargets[1],reinterpret_cast<void*>(&onRaster),reinterpret_cast<void**>(&raster))==MH_OK &&
                parse && raster && SuiteMinHook::enableTargets(iconTargets)==MH_OK;
        }
        bool installPhotos() {
            if (!photo) return false;
            photoTargets[0]=reinterpret_cast<void*>(photo.load);
            return MH_CreateHook(photoTargets[0],reinterpret_cast<void*>(&onLoad),reinterpret_cast<void**>(&decode))==MH_OK &&
                decode && SuiteMinHook::enableTargets(photoTargets)==MH_OK;
        }
    }
    void prepare() {
        std::scoped_lock lock(lifetime);
        if (closed || buttonHandled || !REL::Module::IsAE()) return;
        const auto module=GetModuleHandleW(L"po3_PhotoMode.dll");
        const auto candidate=Reader{{PluginImage::mapped(module)}}.photo();
        if (!candidate.buttons) return;
        // The icon path is consumed before DataLoaded. Once identified it
        // owns the sole PhotoMode decision, even if preparation fails.
        buttonHandled=true;
        if (REL::Module::get().version()!=SKSE::RUNTIME_SSE_1_6_1170)
            return buttonsFeature.report("runtime");
        MEMORYSTATUSEX mem{};
        mem.dwLength=sizeof(mem);
        if (!GlobalMemoryStatusEx(&mem) || mem.ullAvailPhys<(6ull<<30) || mem.ullAvailPageFile<(6ull<<30))
            return buttonsFeature.report("memory");
        std::shared_ptr<Work> state;
        std::unique_ptr<std::shared_ptr<Work>> job;
        try {
            state=std::make_shared<Work>();
            job=std::make_unique<std::shared_ptr<Work>>(state);
        } catch (...) { return buttonsFeature.report("memory"); }
        photo=candidate;
        buttonAudit=settings().audit(Module::Images);
        photoTargets[0]=reinterpret_cast<void*>(photo.load);
        if (SuiteMinHook::initialize()!=MH_OK ||
            MH_CreateHook(photoTargets[0],reinterpret_cast<void*>(&onButton),reinterpret_cast<void**>(&decode))!=MH_OK ||
            !decode || Reader{{PluginImage::mapped(module)}}.photo()!=photo ||
            SuiteMinHook::enableTargets(photoTargets)!=MH_OK) return buttonsFeature.report("hook");
        buttonInstalled=true;
        {
            std::lock_guard guard(buttonLock);
            buttonWork=state;
            buttonOpen=true;
        }
        auto* raw=job.release();
        if (auto thread=CreateThread(nullptr,0,buildButtons,raw,0,nullptr)) CloseHandle(thread);
        else { delete raw; closeButtons("worker"); }
    }
    void start() {
        std::scoped_lock lock(lifetime);
        if (closed || active) return;
        if (!REL::Module::IsAE()) {
            compat::icons.report("runtime");
            compat::photos.report("runtime");
            return;
        }
        MEMORYSTATUSEX mem{};
        mem.dwLength=sizeof(mem);
        if (!GlobalMemoryStatusEx(&mem) || mem.ullAvailPhys<(6ull<<30) || mem.ullAvailPageFile<(6ull<<30)) {
            compat::icons.report("memory");
            if (!buttonHandled) compat::photos.report("memory");
            SKSE::log::info("IMAGES skipped=memory");
            return;
        }
        const Reader reader{{PluginImage::mapped(GetModuleHandleW(L"po3_PhotoMode.dll"))}};
        if (!buttonHandled) {
            photo=reader.photo();
            if (photo.buttons) {
                buttonHandled=true;
                buttonsFeature.report("unready");
            }
        }
#ifdef STARTUP_RUNTIME_170104
        if (!photo || photo.buttons) text::start(Module::Images);
#endif
        wheel=Reader{{PluginImage::mapped(GetModuleHandleW(L"wheeler.dll"))}}.wheel(WheelerPixels::redirects());
        const bool hooks=(wheel || (photo && !photo.buttons)) && SuiteMinHook::initialize()==MH_OK;
        iconActive=hooks && installIcons();
        photoActive=hooks && !photo.buttons && installPhotos();
        if (photoActive && mem.ullAvailPhys>=(8ull<<30) && mem.ullAvailPageFile>=(8ull<<30) &&
            GetSystemMetrics(SM_CXSCREEN)==2560 && GetSystemMetrics(SM_CYSCREEN)==1440) {
            const auto cubic=reader.cubic(photo);
            resizeTarget=reinterpret_cast<void*>(cubic.resize);
            resizeFrom=cubic.from;
            resizeActive=resizeTarget && MH_CreateHook(resizeTarget,reinterpret_cast<void*>(&onResize),
                reinterpret_cast<void**>(&resizeNative))==MH_OK && resizeNative &&
                SuiteMinHook::enableTargets({&resizeTarget,1})==MH_OK;
        }
        if (!iconActive) compat::icons.report(wheel?"hook":"unsupported");
        if (!photoActive && !buttonHandled) compat::photos.report(photo?"hook":"unsupported");
        if (!iconActive && !photoActive) return;
        audit=settings().audit(Module::Images);
        const auto owner=GetCurrentThreadId();
        try { work=std::make_shared<Work>(); } catch (...) {}
        if (iconActive && (!work || !Task::launch(true))) {
            compat::icons.report("worker",0,0,0,SuiteMinHook::disableTargets(iconTargets)!=MH_OK);
            iconActive=false;
        }
        if (photoActive && (!work || !Task::launch(false))) {
            const auto badResize=resizeActive && SuiteMinHook::disableTargets({&resizeTarget,1})!=MH_OK;
            compat::photos.report("worker",0,0,0,SuiteMinHook::disableTargets(photoTargets)!=MH_OK || badResize);
            photoActive=false;
        }
        active=iconActive || photoActive;
        if (!active) { work.reset(); return; }
        if (iconActive) iconGate.start(owner,audit);
        if (photoActive) photoGate.start(owner,audit);
        SKSE::log::info("IMAGES installed=1 audit={} tid={}",audit,owner);
    }
    void finish() {
        std::scoped_lock lock(lifetime);
        if (closed) return;
        closed=true;
        closeButtons();
        if (!active) return;
        const auto a=iconGate.finish(),b=photoGate.finish();
        work->cancel.store(true);
        const auto x=iconActive?SuiteMinHook::disableTargets(iconTargets):MH_OK;
        const auto y=photoActive?SuiteMinHook::disableTargets(photoTargets):MH_OK;
        const auto z=resizeActive?SuiteMinHook::disableTargets({&resizeTarget,1}):MH_OK;
        const bool iconsReady=work->iconsReady.load(),photosReady=work->photosReady.load();
        auto report=[](const compat::Feature& feature,const Counts& counts,OarNameScan::Gate::End end,
                       bool ready,MH_STATUS disabled) {
            if (end.busy) return feature.report("busy",0,0,0,true);
            if (!ready) return feature.report("unready",0,0,0,end.other || disabled!=MH_OK);
            feature.finish(audit,counts.checked,counts.used,counts.different,end.other || disabled!=MH_OK);
        };
        if (iconActive) report(compat::icons,icons,a,iconsReady,x);
        if (photoActive) {
            if (!b.busy && resizes.different)
                compat::photos.report("comparison",photos.checked,photos.used,resizes.different,
                    b.other || y!=MH_OK || z!=MH_OK);
            else report(compat::photos,photos,b,photosReady,y!=MH_OK?y:z);
        }
        if (a.busy || b.busy) {
            SKSE::log::error("IMAGE_RESULT busy=1 disable={}",int(x!=MH_OK || y!=MH_OK));
            return;
        }
        SKSE::log::info("PHOTO_LAYOUTS count={}",sizes.count);
        SKSE::log::info("PHOTO_RESIZE installed={} native={} checked={} used={} different={} disable={}",
            int(resizeActive),resizes.native,resizes.checked,resizes.used,resizes.different,int(z));
        icons.log("icons");
        if (photoActive) photos.log("photos");
        SKSE::log::info("IMAGE_RESULT ready={} other={} disable={}",int((!iconActive || iconsReady) && (!photoActive || photosReady)),
            int(a.other || b.other),int(x!=MH_OK || y!=MH_OK || z!=MH_OK));
        work.reset();
    }
}
