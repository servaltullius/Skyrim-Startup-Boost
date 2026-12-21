#include "../startup/suite/AsciiConversion.h"
#include <algorithm>
#include <array>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <thread>
#include <vector>

using namespace startup::suite::text;
static void require(bool ok) { if (!ok) std::abort(); }

template<class S,class D> int systemConvert(UINT cp,DWORD flags,const S* s,int n,D* d,int capacity) {
    if constexpr (sizeof(S)==1) return MultiByteToWideChar(cp,flags,s,n,d,capacity);
    else return WideCharToMultiByte(cp,flags,s,n,d,capacity,nullptr,nullptr);
}

template<class S,class D> void compare() {
    Conversion route;
    route.ansi=ansiRoundTrip();
    route.active=true;
    std::array<S,1026> input{};
    for (int i=0;i<1025;++i) input[i]=static_cast<S>(0x20+i%95);
    std::array<D,1100> expected{},actual{};
    auto test=[&](UINT cp,DWORD flags,int n,int capacity) {
        expected.fill(0x5a);
        actual=expected;
        SetLastError(73);
        auto result=systemConvert(cp,flags,input.data(),n,expected.data(),capacity);
        auto last=GetLastError();
        SetLastError(73);
        int count=route.apply(cp,flags,input.data(),n,actual.data(),capacity,[&] {
            return systemConvert(cp,flags,input.data(),n,actual.data(),capacity);
        });
        require(last==GetLastError() && count==result && expected==actual);
    };
    for (auto cp:{CP_ACP,CP_UTF8}) {
        for (int n=1;n<=1025;++n) {
            test(cp,0,n,0);
            test(cp,0,n,n);
            if (n<64) test(cp,0,n,n-1);
        }
        input[12]=0;
        test(cp,0,-1,1099);
        test(cp,0,37,1099);
    }
    require(route.used()>1000 && route.checked>2 && !route.different);
    input[12]='X';
    for (int i=0;i<3;++i) test(CP_UTF8,0,-1,1099);
    input[1023]=0;
    for (int i=0;i<3;++i) test(CP_UTF8,0,-1,1099);
    const auto before=route.used();
    for (int i=0;i<32;++i) {
        input[i]=static_cast<S>(sizeof(S)==1 ? 0xe1 : 0xd55c);
        test(CP_UTF8,0,32,1099);
        input[i]='A';
    }
    test(CP_UTF8,sizeof(S)==1 ? MB_ERR_INVALID_CHARS : WC_ERR_INVALID_CHARS,32,1099);
    test(CP_UTF8,0,0,1099);
    test(CP_UTF8,0,1025,1099);
    test(CP_UTF8,0,32,2);
    test(932,0,32,1099);
    require(route.apply(CP_UTF8,0,input.data(),32,reinterpret_cast<D*>(input.data()),32,[]{return -7;})==-7);
    require(route.used()==before);
    route.active=false;
    test(CP_UTF8,0,32,32);
    require(route.used()==before);
}

static void policy() {
    Conversion test;
    test.active=true;
    test.audit=true;
    for (int i=0;i<3;++i)
        require(test.apply(CP_UTF8,0,"abc",-1,static_cast<wchar_t*>(nullptr),0,[]{return 4;})==4);
    require(test.checked==3 && !test.used());
    wchar_t out[4]{};
    require(test.apply(CP_UTF8,0,"abc",-1,out,4,[]{SetLastError(456);return 4;})==4);
    require(GetLastError()==456 && !test.active && test.different==1);
    require(test.apply(CP_UTF8,0,"abc",-1,out,4,[]{return -1;})==-1);
    Conversion shared;
    shared.active=true;
    std::vector<std::thread> workers;
    for (int j=0;j<4;++j) workers.emplace_back([&] {
        for (int i=0;i<4000;++i) {
            wchar_t dest[5]{};
            const int n=shared.apply(CP_UTF8,0,"abc",-1,dest,5,[&]{return MultiByteToWideChar(CP_UTF8,0,"abc",-1,dest,5);});
            require(n==4 && !std::wcscmp(dest,L"abc"));
        }
    });
    for (auto& worker:workers) worker.join();
    require(shared.checked+shared.used()==16000 && shared.used() && !shared.different);
}

static void benchmark() {
    char data[257];
    std::fill_n(data,256,'A');
    data[256]=0;
    for (int size:{16,31,48,64,97,256}) {
        Conversion test;
        test.active=true;
        wchar_t out[257]{};
        auto native=[&] { return MultiByteToWideChar(CP_UTF8,0,data,size,out,257); };
        for (bool use:{false,true}) {
            auto start=std::chrono::steady_clock::now();
            unsigned total=0;
            for (int i=0;i<200000;++i) {
                data[i%size]=static_cast<char>('A'+i%26);
                total+=use ? test.apply(CP_UTF8,0,data,size,out,257,native) : native();
                total+=out[i%size];
            }
            auto us=std::chrono::duration_cast<std::chrono::microseconds>(std::chrono::steady_clock::now()-start);
            std::printf("%d %s %lld us sum=%u\n",size,use?"text":"native",us.count(),total);
        }
    }
}

int main(int argc,char**) {
    compare<char,wchar_t>();
    compare<wchar_t,char>();
    policy();
    if (argc>1) benchmark();
    std::puts("PASS Windows text conversion, boundaries, fallback, audit, mismatch and concurrent calls");
}
