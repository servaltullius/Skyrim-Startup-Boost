#include <windows.h>
#include <cstdint>
#include <array>

extern "C" __declspec(dllexport) DWORD WINAPI usvfsStartupInventoryV1(
    DWORD argc,LPCWSTR const* argv,DWORD bytes,void* raw){
    struct Result {std::uint64_t files,dirs,enabled,reused; std::array<unsigned char,32> stamp;};
    if(argc!=13||bytes!=sizeof(Result)||!raw||!argv||wcscmp(argv[1],L"목록")||wcscmp(argv[12],L"textures"))
        return 1;
    *static_cast<Result*>(raw)=Result{4500,175,125,123,{7}};
    return 0;
}
