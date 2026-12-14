// The test builder inserts only Job and its dependencies from the measured client.
// Native Direct3D compiler and real file input. No Skyrim DLLs or game data.
#include "BlobStore.h"
#include <d3dcompiler.h>
#include <wrl/client.h>
#include <chrono>
#include <atomic>
#include <format>
#include <optional>
#include <cassert>
#include <iostream>

namespace {
    // READ_CLIENT
    struct Common final : ID3DInclude {
        std::string line="float4 tint() { return float4(1,0,1,1); }\n";
        HRESULT STDMETHODCALLTYPE Open(D3D_INCLUDE_TYPE,LPCSTR file,LPCVOID,LPCVOID* data,UINT* size) override {
            assert(std::string_view(file)=="common.hlsl");
            *data=line.data();
            *size=static_cast<UINT>(line.size());
            return S_OK;
        }
        HRESULT STDMETHODCALLTYPE Close(LPCVOID) override { return S_OK; }
    };
}
int main() {
    if (!std::filesystem::is_empty(std::filesystem::current_path())) return 2;
    original=&D3DCompileFromFile;
    Common includes;
    D3D_SHADER_MACRO macros[]={{"VALUE","0.75"},{nullptr,nullptr}};
    const auto write=[](const char* value) {
        std::ofstream stream("unit.hlsl",std::ios::binary);
        stream<<"#include \"common.hlsl\"\nfloat4 main():SV_Target { return tint()*VALUE*"<<value
              <<"; }\nfloat4 other():SV_Target { return tint(); }\n";
    };
    const auto run=[&](bool hit,UINT flags=D3DCOMPILE_OPTIMIZATION_LEVEL3,
                       LPCSTR function="main",LPCSTR target="ps_5_0") {
        Blob shader,error;
        Info stats;
        Job job{L"unit.hlsl",macros,&includes,function,target,flags,0,
                shader.GetAddressOf(),error.GetAddressOf()};
        const auto result=job.process(stats);
        assert(result==S_OK && shader);
        assert(stats.hits==unsigned(hit) && stats.compiled==unsigned(!hit));
        assert(!stats.bypass && !stats.failed && !stats.otherDeps && !stats.differing);
        if (state.audit) assert(stats.compare==1);
        return bytes(shader.Get());
    };
    write("1.0");
    const auto originalCode=run(false);
    state.archive=decode(encode(state.archive));
    assert(run(true)==originalCode);
    state.audit=true;
    assert(run(false)==originalCode);
    state.audit=false;
    includes.line="float4 tint() { return float4(0,1,0,1); }\n";
    assert(run(false)!=originalCode); // only the included source changed
    run(true);
    macros[0].Definition="0.25";
    run(false);
    run(true);
    write("0.5");
    run(false);
    run(true);
    run(false,0);
    run(true,0);
    run(false,0,"other");
    run(false,0,"other","ps_4_0");
    state.compiler[0]^=1;
    run(false);
    run(true);
    std::cout<<"Native FXC cache key, invalidation and audit tests passed\n";
}
