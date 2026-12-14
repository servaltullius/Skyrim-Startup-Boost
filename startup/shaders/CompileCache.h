#pragma once
#include "BlobStore.h"
#include <d3dcompiler.h>
#include <wrl/client.h>
#include <atomic>
#include <chrono>
#include <mutex>
#include <optional>
#include <set>
#include <string>

// No link-time compiler dependency. Each call uses the exports and hash of
// the compiler that received it, including secondary data for D3DCompile2.
namespace StartupD3D {
    using namespace StartupShaders;
    using Blob = Microsoft::WRL::ComPtr<ID3DBlob>;
    using Clock = std::chrono::steady_clock;
    using Path = std::filesystem::path;
    inline auto us(Clock::time_point t) {
        return std::chrono::duration_cast<std::chrono::microseconds>(Clock::now()-t).count();
    }

    struct Compiler {
        Key image{};
        decltype(&D3DCompile) compile{};
        decltype(&D3DCompile2) compile2{};
        decltype(&D3DPreprocess) preprocess{};
        decltype(&D3DCreateBlob) create{};
    };

    struct Request {
        const Compiler& api;
        bool second;
        const void* source;
        SIZE_T size;
        const char* label;
        const D3D_SHADER_MACRO* macros;
        ID3DInclude* includes;
        const char* entry;
        const char* target;
        UINT flags, flags2, secondaryFlags;
        const void* secondary;
        SIZE_T secondarySize;
        ID3DBlob** code;
        ID3DBlob** diagnostics;

        HRESULT run(ID3DInclude* resolver, ID3DBlob** out, ID3DBlob** warnings) const {
            if (second) return api.compile2(source,size,label,macros,resolver,entry,target,flags,flags2,
                                            secondaryFlags,secondary,secondarySize,out,warnings);
            return api.compile(source,size,label,macros,resolver,entry,target,flags,flags2,out,warnings);
        }
        HRESULT native() const { return run(includes,code,diagnostics); }
        bool custom() const { return includes && includes!=D3D_COMPILE_STANDARD_FILE_INCLUDE; }

        Key base() const {
            require(source && size && entry && target && code && code!=diagnostics);
            require(api.create && api.preprocess && !(flags & D3DCOMPILE_DEBUG));
            Stream s;
            s.string("StartupD3D:1");
            s.append(api.image.data(),api.image.size());
            s.u32(second);
            s.field(source,size);
            s.string(label);
            s.string(entry);
            s.string(target);
            s.u32(flags);
            s.u32(flags2);
            s.u32(secondaryFlags);
            s.u32(secondary!=nullptr);
            s.field(secondary,secondarySize);
            s.u32(diagnostics!=nullptr);
            s.u32(custom() ? 2 : includes ? 1 : 0);
            s.u32(macros!=nullptr);
            if (macros) for (size_t i=0; macros[i].Name; ++i) {
                require(i<4096);
                s.string(macros[i].Name);
                s.string(macros[i].Definition);
            }
            s.u32(UINT32_MAX);
            return s.finish();
        }
    };

    // Preserve the nested Open/Close sequence, including which parent an
    // include was resolved against. Never infer dependencies by scanning HLSL.
    struct Includes final : ID3DInclude {
        struct File {
            D3D_INCLUDE_TYPE type;
            std::string name;
            UINT parent;
            Bytes data;
        };
        struct Event { bool open; UINT index; };
        const Request& req;
        std::vector<File> files;
        std::vector<Event> events;
        std::vector<std::pair<const void*,UINT>> active;
        size_t bytes{};
        bool good=true;
        explicit Includes(const Request& r) : req(r) {}

        UINT parentIndex(const void* p) const {
            if (!p) return UINT_MAX;
            if (p==req.source) return UINT_MAX-1;
            for (auto i=active.rbegin(); i!=active.rend(); ++i)
                if (i->first==p) return i->second;
            throw std::runtime_error("unknown include parent");
        }
        HRESULT STDMETHODCALLTYPE Open(D3D_INCLUDE_TYPE type,LPCSTR file,LPCVOID parent,
                                       LPCVOID* data,UINT* length) override {
            auto hr=req.includes->Open(type,file,parent,data,length);
            if (good) try {
                require(hr==S_OK && data && *data && length && file && files.size()<4096);
                const size_t cost=std::strlen(file)+size_t(*length);
                require(cost<=maxFile-bytes);
                bytes+=cost;
                auto p=static_cast<const Byte*>(*data);
                auto index=static_cast<UINT>(files.size());
                files.push_back({type,file,parentIndex(parent),Bytes(p,p+*length)});
                events.push_back({true,index});
                active.emplace_back(*data,index);
            } catch (...) { good=false; }
            return hr;
        }
        HRESULT STDMETHODCALLTYPE Close(LPCVOID data) override {
            if (good) try {
                require(!active.empty() && active.back().first==data);
                events.push_back({false,active.back().second});
                active.pop_back();
            } catch (...) { good=false; }
            auto hr=req.includes->Close(data);
            if (hr!=S_OK) good=false;
            return hr;
        }
        bool complete() const { return good && active.empty(); }
        Key signature() const {
            require(complete());
            Stream s;
            s.u32(static_cast<UINT>(events.size()));
            for (auto e:events) {
                s.u32(e.open);
                s.u32(e.index);
                if (!e.open) continue;
                auto& f=files[e.index];
                s.u32(f.type);
                s.string(f.name.c_str());
                s.u32(f.parent);
                s.field(f.data.data(),f.data.size());
            }
            return s.finish();
        }

        // A second, independent compile for a newly seen key must not call
        // into the original mod again. Serve only the captured input bytes.
        struct Replay final : ID3DInclude {
            const Includes& log;
            size_t pos{};
            bool valid=true;
            explicit Replay(const Includes& s) : log(s) {}
            const void* pointer(UINT i) const {
                if (i==UINT_MAX) return nullptr;
                if (i==UINT_MAX-1) return log.req.source;
                auto& f=log.files[i];
                return f.data.empty() ? static_cast<const void*>(&f) : f.data.data();
            }
            HRESULT STDMETHODCALLTYPE Open(D3D_INCLUDE_TYPE type,LPCSTR file,LPCVOID parent,
                                           LPCVOID* out,UINT* n) override {
                if (pos>=log.events.size() || !log.events[pos].open || !file || !out || !n)
                    return fail();
                auto i=log.events[pos++].index;
                auto& f=log.files[i];
                if (f.type!=type || f.name!=file || pointer(f.parent)!=parent) return fail();
                *out=pointer(i);
                *n=static_cast<UINT>(f.data.size());
                return S_OK;
            }
            HRESULT STDMETHODCALLTYPE Close(LPCVOID data) override {
                if (pos>=log.events.size() || log.events[pos].open ||
                    pointer(log.events[pos].index)!=data) return fail();
                ++pos;
                return S_OK;
            }
            HRESULT fail() { valid=false; return E_FAIL; }
            bool complete() const { return valid && pos==log.events.size(); }
        };
    };

    inline View contents(ID3DBlob* blob) {
        require(blob && blob->GetBufferPointer() && blob->GetBufferSize()>0 && blob->GetBufferSize()<=maxBlob);
        return {static_cast<const Byte*>(blob->GetBufferPointer()),blob->GetBufferSize()};
    }
    inline Bytes copyOf(ID3DBlob* b) {
        if (!b) return {};
        auto v=contents(b);
        return {v.begin(),v.end()};
    }
    inline Blob makeBlob(const Compiler& api, View bytes) {
        Blob result;
        if (!bytes.empty()) {
            require(api.create(bytes.size(),result.GetAddressOf())==S_OK && result);
            require(result->GetBufferSize()==bytes.size() && result->GetBufferPointer());
            std::memcpy(result->GetBufferPointer(),bytes.data(),bytes.size());
        }
        return result;
    }
    inline bool equalTo(ID3DBlob* a,ID3DBlob* b) {
        if (!a || !b) return a==b;
        return std::ranges::equal(contents(a),contents(b));
    }
    inline bool matches(const Request& r,const Record& stored) {
        auto code=makeBlob(r.api,stored.code), messages=makeBlob(r.api,stored.warnings);
        return equalTo(*r.code,code.Get()) && equalTo(r.diagnostics ? *r.diagnostics : nullptr,messages.Get());
    }
    inline Key preprocess(const Request& r, const Key& base, ID3DInclude* handler, const Includes& inputs) {
        Blob pp, errors;
        // The opaque standard-file sentinel cannot report the actual bytes.
        // A pass with no resolver must succeed for such a call to qualify.
        auto hr=r.api.preprocess(r.source,r.size,r.label,r.macros,handler,pp.GetAddressOf(),errors.GetAddressOf());
        require(hr==S_OK && pp && pp->GetBufferSize()>0);
        auto deps=inputs.signature();
        Stream s;
        s.append(base.data(),base.size());
        s.append(deps.data(),deps.size());
        s.field(pp->GetBufferPointer(),pp->GetBufferSize());
        return s.finish();
    }

    struct Stats {
        uint64_t calls1{}, calls2{}, hits{}, native{}, sampled{}, bypass{}, failed{}, checked{}, compared{};
        uint64_t rejected{}, changed{}, full{}, includes{}, totalUs{}, originalUs{}, checkUs{}, accepted{};
        uint64_t loaded{}, written{}, diskBytes{}, ioErrors{}, outstanding{};
    };
    // Ready is immutable for the whole startup. Even the second occurrence of
    // an input on its first launch runs the original and is compared bytewise.
    class Session {
        const Path file;
        Cache ready, staged;
        std::set<Key> blocked;
        mutable std::mutex mutex;
        Stats stats;
        size_t archiveBytes=40;
        bool draining=false, closed=false;
        static size_t cost(const Record& r) { return 40+r.code.size()+r.warnings.size(); }
        static void add(Stats& a,const Stats& b) {
            a.calls1+=b.calls1; a.calls2+=b.calls2; a.hits+=b.hits; a.native+=b.native;
            a.sampled+=b.sampled; a.bypass+=b.bypass; a.failed+=b.failed; a.checked+=b.checked;
            a.compared+=b.compared; a.changed+=b.changed; a.includes+=b.includes;
            a.totalUs+=b.totalUs; a.originalUs+=b.originalUs; a.checkUs+=b.checkUs;
        }
        void reject(const Key& key) {
            std::lock_guard guard(mutex);
            if (closed) return;
            if (auto i=staged.find(key); i!=staged.end()) {
                archiveBytes-=cost(i->second);
                staged.erase(i);
            }
            if (blocked.insert(key).second) ++stats.rejected;
        }
        void verify(const Request& r,const Key& key,const Includes& actual,Stats& local) {
            bool conflict=false;
            {
                std::lock_guard guard(mutex);
                if (closed || blocked.contains(key)) return;
                if (auto i=staged.find(key);i!=staged.end()) {
                    ++local.compared;
                    if (matches(r,i->second)) return;
                    conflict=true;
                } else if (staged.size()+ready.size()>=maxCount ||
                           archiveBytes+40+(*r.code)->GetBufferSize()>maxFile) {
                    ++stats.full;
                    return;
                }
            }
            if (conflict) { reject(key); return; }
            Includes::Replay replay(actual);
            Blob result,warnings;
            auto t=Clock::now();
            auto hr=r.run(r.custom() ? &replay : r.includes,result.GetAddressOf(),
                          r.diagnostics ? warnings.GetAddressOf() : nullptr);
            local.checkUs+=us(t);
            ++local.checked;
            if (hr!=S_OK || !result || !replay.complete()) { reject(key); return; }
            Record rec{copyOf(result.Get()),copyOf(warnings.Get())};
            if (!valid(rec.code)) { reject(key); return; }
            // Exercise the same codec and ID3DBlob reconstruction as a disk hit.
            auto single=decode(encode(Cache{{key,rec}}));
            ++local.compared;
            if (!matches(r,single.at(key))) { reject(key); return; }
            {
                std::lock_guard guard(mutex);
                if (closed || blocked.contains(key)) return;
                if (auto i=staged.find(key); i!=staged.end()) {
                    conflict=i->second!=rec;
                } else if (archiveBytes+cost(rec)<=maxFile && staged.size()+ready.size()<maxCount) {
                    size_t n=cost(rec);
                    staged.emplace(key,std::move(rec));
                    archiveBytes+=n;
                } else ++stats.full;
            }
            if (conflict) reject(key);
        }
        HRESULT process(const Request& r,Stats& local) {
            auto native=[&](ID3DInclude* resolver) {
                ++local.native;
                auto t=Clock::now();
                auto hr=r.run(resolver,r.code,r.diagnostics);
                local.originalUs+=us(t);
                if (hr!=S_OK) ++local.failed;
                return hr;
            };
            std::optional<Key> lookup;
            Key base{};
            try {
                base=r.base();
                if (!ready.empty() || r.includes==D3D_COMPILE_STANDARD_FILE_INCLUDE) {
                    Includes current(r);
                    lookup=preprocess(r,base,r.custom()? &current : nullptr,current);
                    if (auto it=ready.find(*lookup);it!=ready.end()) {
                        // Do not publish either output until both allocations have succeeded.
                        auto out=makeBlob(r.api,it->second.code);
                        auto warn=makeBlob(r.api,it->second.warnings);
                        require(out && (!warn || r.diagnostics));
                        local.includes+=current.files.size();
                        if (r.diagnostics) *r.diagnostics=warn.Detach();
                        *r.code=out.Detach();
                        ++local.hits;
                        return S_OK;
                    }
                }
            } catch (...) {
                ++local.bypass;
                return native(r.includes);
            }
            Includes actual(r);
            auto hr=native(r.custom() ? &actual : r.includes);
            if (hr!=S_OK || !*r.code) return hr;
            // From here on never change the game's HRESULT, shader, or diagnostics.
            local.includes+=actual.files.size();
            std::optional<Key> key;
            try {
                require(actual.complete() && valid(contents(*r.code)));
                Includes::Replay replay(actual);
                key=preprocess(r,base,r.custom()? &replay : nullptr,actual);
                require(replay.complete());
                if ((lookup && *lookup!=*key) || r.base()!=base) {
                    ++local.changed;
                    return hr;
                }
                ++local.sampled;
                verify(r,*key,actual,local);
            } catch (...) {
                ++local.bypass;
                if (key) reject(*key);
            }
            return hr;
        }
    public:
        explicit Session(Path archive):file(std::move(archive)) {
            if (std::filesystem::exists(file)) {
                try {
                    auto data=read(file);
                    ready=decode(data);
                    archiveBytes=data.size();
                    stats.loaded=ready.size();
                    stats.diskBytes=archiveBytes;
                } catch (...) { ++stats.ioErrors; }
            }
        }
        HRESULT invoke(const Request& r) {
            {
                std::unique_lock guard(mutex);
                if (draining) { guard.unlock(); return r.native(); }
                ++stats.outstanding;
            }
            Stats local{};
            (r.second ? local.calls2 : local.calls1)++;
            const auto begin=Clock::now();
            const auto hr=process(r,local);
            local.totalUs=us(begin);
            std::lock_guard guard(mutex);
            add(stats,local);
            --stats.outstanding;
            return hr;
        }
        Stats finish() {
            std::lock_guard guard(mutex);
            if (closed) return stats;
            draining=true;
            // If a compiler worker spans InputLoaded, check it again at
            // DataLoaded instead of waiting on it inside an SKSE callback.
            if (stats.outstanding) return stats;
            closed=true;
            if (staged.empty()) return stats;
            try {
                stats.accepted=staged.size();
                Cache next=ready;
                next.merge(staged);
                auto data=encode(next);
                require(data.size()==archiveBytes && decode(data)==next);
                require(commit(file,next));
                auto written=read(file);
                require(written==data);
                stats.diskBytes=written.size();
                stats.written=next.size();
            } catch (...) { ++stats.ioErrors; }
            return stats;
        }
    };
}
