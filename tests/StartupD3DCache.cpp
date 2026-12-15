// Build with -StartupD3DCache -TestD3DCache. Runs in its own process, never launches the game.
#include "../startup/shaders/StartupCompilers.h"
#include <iostream>
#include <thread>
#include <format>

using namespace StartupD3D;
#define checkTest(expr) do { if (!(expr)) throw std::runtime_error( \
    std::format("test failed on line {}: {}",__LINE__,#expr)); } while (0)
namespace {
    constexpr auto source=R"(
#include "one.hlsli"
float4 main():SV_Target { return float4(FACTOR, VALUE, 2.0, 1.0); }
float4 alt():SV_Target { return float4(VALUE, 0.0, 3.0, 1.0); }
)";
    struct Resolver final: ID3DInclude {
        std::string a="#include \"two.hlsli\"\n";
        std::string b="#define VALUE 1.0\n";
        unsigned opens{},closes{};
        HRESULT STDMETHODCALLTYPE Open(D3D_INCLUDE_TYPE,LPCSTR file,LPCVOID,
                                       LPCVOID* out,UINT* len) override {
            auto* found=!strcmp(file,"one.hlsli")? &a : !strcmp(file,"two.hlsli") ? &b : nullptr;
            if (!found) return E_FAIL;
            ++opens;
            *out=found->data();
            *len=static_cast<UINT>(found->size());
            return S_OK;
        }
        HRESULT STDMETHODCALLTYPE Close(LPCVOID) override { ++closes; return S_OK; }
    };
    const D3D_SHADER_MACRO macros[]={{"FACTOR","0.5"},{nullptr,nullptr}};
    void shaderFile(const Path& file,const std::string& value) {
        std::ofstream stream(file,std::ios::binary|std::ios::trunc);
        stream<<value;
        checkTest(stream.good());
    }
    // The mock changes only one result, simulating an unstable compiler key.
    unsigned sequenceNo{},corruptAt{};
    std::atomic<bool> inCompiler{}, resumeWorker{};
    HRESULT WINAPI unstable(LPCVOID p,SIZE_T n,LPCSTR label,const D3D_SHADER_MACRO* defs,ID3DInclude* inc,
                            LPCSTR name,LPCSTR target,UINT flags,UINT flags2,ID3DBlob** out,ID3DBlob** report) {
        if (!corruptAt) {
            inCompiler=true;
            inCompiler.notify_one();
            resumeWorker.wait(false);
        }
        HRESULT hr=D3DCompile(p,n,label,defs,inc,name,target,flags,flags2,out,report);
        if (hr==S_OK && ++sequenceNo==corruptAt) {
            auto view=contents(*out);
            static_cast<Byte*>((*out)->GetBufferPointer())[view.size()-1]^=1;
        }
        return hr;
    }
    void invariants(const Path& dir) {
        Compiler api{{},&D3DCompile,&D3DCompile2,&D3DPreprocess,&D3DCreateBlob};
        Resolver loader;
        Blob code,errors;
        auto base=[&](){
            return Request{api,false,source,strlen(source),"ordinary",macros,&loader,
                "main","ps_5_0",0,0,0,nullptr,0,code.GetAddressOf(),errors.GetAddressOf()};
        };
        auto call=[&](Session& s,Request r) {
            code.Reset();
            errors.Reset();
            checkTest(s.invoke(r)==S_OK && code);
            return copyOf(code.Get());
        };
        const auto slot=dir/L"variants.bin";
        Session first(slot);
        auto expect=call(first,base());
        checkTest(call(first,base())==expect);
        auto cold=first.finish();
        checkTest(cold.checked==1 && cold.compared==2 && cold.native==2 && !cold.hits && cold.written==1);
        auto verify=[&](Request r,bool hit=false) {
            Session s(slot);
            auto value=call(s,r);
            auto stats=s.finish();
            checkTest(!stats.failed && stats.hits==unsigned(hit) && stats.native==unsigned(!hit));
            Blob original,warning;
            checkTest(r.run(r.includes,original.GetAddressOf(),r.diagnostics ? warning.GetAddressOf() : nullptr)==S_OK);
            checkTest(value==copyOf(original.Get()) && equalTo(errors.Get(),warning.Get()));
        };
        verify(base(),true);
        auto r=base();
        std::string changed=std::string(source)+"// same bytecode, different source\n";
        r.source=changed.data();r.size=changed.size();
        verify(r);
        auto make=[&](auto change) { auto job=base(); change(job); verify(job); };
        D3D_SHADER_MACRO other[]={{"FACTOR","0.5"},{"UNUSED","7"},{nullptr,nullptr}};
        make([&](Request& j){j.macros=other;});
        make([](Request& j){j.entry="alt";});
        make([](Request& j){j.target="ps_4_0";});
        make([](Request& j){j.label="different";});
        make([](Request& j){j.flags=D3DCOMPILE_SKIP_OPTIMIZATION;});
        make([](Request& j){j.flags2=1;});
        make([](Request& j){j.diagnostics=nullptr;});
        make([](Request& j){j.second=true;});
        auto extra=base();extra.second=true;
        auto digest=extra.base();
        extra.secondaryFlags=1;
        checkTest(extra.base()!=digest);
        extra.secondaryFlags=0;
        extra.secondary="a";extra.secondarySize=1;
        auto secondary=extra.base();
        extra.secondary="b";checkTest(secondary!=extra.base());
        api.image[0]=1;
        verify(base());
        api.image[0]=0;
        loader.b="#define VALUE 1.0\n// same output, new include bytes\n";
        verify(base());
        verify(base(),true);
        loader.a+="// another include change\n";
        verify(base());
        checkTest(loader.opens==loader.closes);
        Session broken(slot);
        code.Reset();errors.Reset();
        auto bad=base();
        bad.entry="missing";
        checkTest(FAILED(broken.invoke(bad)) && !code && errors);
        auto fail=broken.finish();
        checkTest(fail.failed==1 && fail.hits==0 && !fail.written);
        // No unobservable default-resolver input may become a false hit.
        auto plain=dir/L"standard.bin";
        shaderFile(dir/L"one.hlsli",loader.a);
        shaderFile(dir/L"two.hlsli",loader.b);
        auto stdfile=(dir/L"test.hlsl").string();
        auto stdjob=base();
        stdjob.includes=D3D_COMPILE_STANDARD_FILE_INCLUDE;
        stdjob.label=stdfile.c_str();
        Session hidden(plain);
        call(hidden,stdjob);
        auto opaque=hidden.finish();
        checkTest(!opaque.written && opaque.bypass==1);
        checkTest(!std::filesystem::exists(plain));
        auto nofiles=base();
        nofiles.source="float4 main():SV_Target{return 1;}";
        nofiles.size=strlen(static_cast<LPCSTR>(nofiles.source));
        nofiles.includes=nullptr;
        verify(nofiles);verify(nofiles,true);
        // Preserve an original compiler response even if the independent
        // compile or a later duplicate returns different bytes.
        for (unsigned at:{2u,3u}) {
            api.compile=&unstable;
            sequenceNo=0;corruptAt=at;
            auto file=dir/("reject"+std::to_string(at)+".bin");
            Session inconsistent(file);
            auto good=call(inconsistent,base());
            checkTest(good==expect);
            auto next=call(inconsistent,base());
            checkTest((next!=expect)==(at==3));
            auto badStats=inconsistent.finish();
            checkTest(badStats.rejected==1 && !badStats.written && !std::filesystem::exists(file));
        }
        corruptAt=0;
        Session drain(dir/L"pending.bin");
        std::jthread worker([&](){ call(drain,base()); });
        inCompiler.wait(false);
        auto busy=drain.finish();
        resumeWorker=true;
        resumeWorker.notify_all();
        worker.join();
        checkTest(busy.outstanding==1 && !busy.written);
        auto drained=drain.finish();
        checkTest(drained.written==1 && drained.compared==1 && !drained.outstanding);
        api.compile=&D3DCompile;
        auto bytes=read(slot);
        bytes[bytes.size()/2]^=1;
        std::ofstream(slot,std::ios::binary|std::ios::trunc).write(reinterpret_cast<const char*>(bytes.data()),bytes.size());
        Session damaged(slot);
        call(damaged,base());
        auto recover=damaged.finish();
        checkTest(recover.ioErrors==1 && recover.native==1 && !recover.hits && recover.written==1);
        verify(base(),true);
        Session parallel(dir/L"concurrent.bin");
        std::atomic_int failures{};
        std::vector<std::jthread> jobs;
        for (int i=0;i<8;++i) jobs.emplace_back([&](){
            Resolver local;
            Blob out,log;
            auto j=base(); j.code=out.GetAddressOf(); j.diagnostics=log.GetAddressOf(); j.includes=&local;
            if (parallel.invoke(j)!=S_OK || !out || copyOf(out.Get())!=expect) ++failures;
        });
        jobs.clear();
        auto multi=parallel.finish();
        checkTest(!failures && multi.native==8 && multi.compared==8 && !multi.rejected && multi.written==1);
        auto countTemp=[&]() {
            size_t found=0;
            for (const auto& entry:std::filesystem::directory_iterator(dir)) {
                auto name=entry.path().filename().wstring();
                if (name.size()==5 && name[0]==L'~') ++found;
            }
            return found;
        };
        const auto orphanSlot=dir/L"orphan.bin";
        const auto staleTemp=Path(orphanSlot.wstring()+L".new");
        shaderFile(staleTemp,"stale-temp");
        Session orphan(orphanSlot);
        checkTest(call(orphan,base())==expect);
        auto orphanStats=orphan.finish();
        checkTest(!orphanStats.ioErrors && orphanStats.written==1);
        const Bytes staleBytes{'s','t','a','l','e','-','t','e','m','p'};
        checkTest(read(staleTemp)==staleBytes);
        checkTest(countTemp()==0);
        Session orphanHot(orphanSlot);
        checkTest(call(orphanHot,base())==expect);
        auto orphanHotStats=orphanHot.finish();
        checkTest(orphanHotStats.hits==1 && !orphanHotStats.native && !orphanHotStats.ioErrors);
        auto decoded=decode(read(orphanSlot));
        checkTest(commit(orphanSlot,decoded) && commit(orphanSlot,decoded));
        checkTest(countTemp()==0);
        const auto dirLen=dir.wstring().size();
        if (dirLen<240) {
            const auto leafLen=257-dirLen-1;
            const auto longSlot=dir/(std::wstring(leafLen-4,L'a')+L".bin");
            checkTest(longSlot.wstring().size()==257);
            checkTest(commit(longSlot,decoded) && decode(read(longSlot))==decoded);
            checkTest(countTemp()==0);
        }
        const auto blockedTarget=dir/L"blocked-target";
        std::filesystem::create_directory(blockedTarget);
        checkTest(!commit(blockedTarget,decoded));
        checkTest(countTemp()==0);
        std::cout<<"input variations, nested raw contents, cold comparisons, rejection, corruption, temp cleanup and concurrency OK\n";
    }
    void live(const Path& dir,bool hot) {
        auto hlsl=dir/L"test.hlsl";
        shaderFile(hlsl,source);
        Resolver loader;
        Blob out,errors;
        auto run=[&](int i) {
            HRESULT result;
            if (i==0) result=D3DCompileFromFile(hlsl.c_str(),macros,&loader,"main","ps_5_0",0,0,
                                        out.ReleaseAndGetAddressOf(),errors.ReleaseAndGetAddressOf());
            else if (i==1) result=D3DCompile(source,strlen(source),"test",macros,&loader,"main","ps_5_0",0,0,
                                        out.ReleaseAndGetAddressOf(),errors.ReleaseAndGetAddressOf());
            else result=D3DCompile2(source,strlen(source),"test",macros,&loader,"main","ps_5_0",0,0,0,nullptr,0,
                                        out.ReleaseAndGetAddressOf(),errors.ReleaseAndGetAddressOf());
            if (FAILED(result) && errors) std::cerr<<static_cast<char*>(errors->GetBufferPointer())<<std::endl;
            checkTest(result==S_OK && out);
            return copyOf(out.Get());
        };
        auto known=run(0);
        const auto cache=dir/L"hooks.bin";
        StartupCompilers::begin(cache);
        checkTest(StartupCompilers::scan()>0);
        checkTest(StartupCompilers::scan()==0);
        for (int i=0;i<3;++i) checkTest(run(i)==known);
        static_assert(StartupCompilers::retainSession(false,true,false));
        static_assert(!StartupCompilers::retainSession(false,true,true));
        static_assert(StartupCompilers::retainSession(true,false,true));
        static_assert(StartupCompilers::retainSession(true,true,true));
        static_assert(!StartupCompilers::retainSession(false,false,false));
        auto s=StartupCompilers::finish();
        std::cout<<std::format("api1={} api2={} native={} hit={} independent={} compared={} blocked={} bypass={} read={} wrote={} io={} includes={}\n",
             s.calls1,s.calls2,s.native,s.hits,s.checked,s.compared,s.rejected,s.bypass,s.loaded,s.written,s.ioErrors,s.includes);
        checkTest(s.calls1+s.calls2==3 && s.includes==6 && !s.rejected && !s.bypass && !s.ioErrors);
        if (hot) checkTest(s.hits==3 && !s.native);
        else checkTest(s.native==3 && s.checked==3 && s.compared==3 && s.written==3);
        checkTest(loader.opens==loader.closes);
        checkTest(run(0)==known);
    }
}
int wmain(int argc,wchar_t** argv) {
    try {
        checkTest(argc==3);
        const Path dir(argv[1]);
        const bool hot=std::wstring_view(argv[2])==L"hot";
        if (!hot) invariants(dir);
        live(dir,hot);
        std::cout<<"OK\n";
        return 0;
    } catch (const std::exception& ex) {
        std::cerr<<ex.what()<<std::endl;
        return 1;
    }
}
