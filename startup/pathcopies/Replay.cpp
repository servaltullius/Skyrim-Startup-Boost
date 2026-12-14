// SPDX-License-Identifier: GPL-3.0-or-later
// Paths are synthetic. This program has no open or query operations on them.
#define NOMINMAX
#include <Windows.h>
#include <winternl.h>
#include <algorithm>
#include <array>
#include <chrono>
#include <cstdint>
#include <iostream>
#include <memory>
#include <random>
#include <string>
#include <vector>
#include <stdexcept>
#include <utility>

namespace usvfs {
struct CreateRerouter {
    LPCWSTR name;
    bool mapped;
    LPCWSTR fileName() const noexcept {return name;}
    bool wasRerouted() const noexcept {return mapped;}
};
}
#include "original.inl"

using Clock=std::chrono::steady_clock;
static void require(bool ok){if(!ok)throw std::runtime_error("incorrect path fixture");}
struct Item {std::wstring src,dest;bool mapped;};
struct Local {
    OBJECT_ATTRIBUTES temp;
    UNICODE_STRING path;
    wchar_t text[768];
    POBJECT_ATTRIBUTES make(const Item& row, POBJECT_ATTRIBUTES in) {
        if(!row.mapped)return in;
        auto size=row.dest.size();
        require(size+4<std::size(text));
        std::copy_n(L"\\??\\",4,text);
        std::copy_n(row.dest.c_str(),size+1,text+4);
        std::replace(text+4,text+4+size,L'/',L'\\');
        path.Length=static_cast<USHORT>((size+4)*sizeof(wchar_t));
        // In these generated cases MSVC grows a size+1 vector to size+5.
        const auto capacity=std::max(size+5,size+1+(size+1)/2);
        require(capacity<=std::size(text));
        path.MaximumLength=static_cast<USHORT>((capacity-1)*sizeof(wchar_t));
        path.Buffer=text;
        temp=*in;
        temp.RootDirectory=nullptr;
        temp.ObjectName=&path;
        return &temp;
    }
};
// Read outputs through a common consumer so the compiler has to keep the buffers.
__declspec(noinline) static std::uint64_t observe(POBJECT_ATTRIBUTES in) {
    auto& name=*in->ObjectName;
    return name.Length + name.Buffer[5]*7u + name.Buffer[name.Length/2-1]*911u;
}
template<bool fast,bool compare>
static std::uint64_t run(const std::vector<Item>& rows) {
    std::uint64_t sum{};
    for(auto& row:rows){
        const auto bytes=static_cast<USHORT>(row.src.size()*sizeof(wchar_t));
        UNICODE_STRING input{bytes,bytes,const_cast<wchar_t*>(row.src.c_str())};
        OBJECT_ATTRIBUTES oa{};
        oa.Length=sizeof(oa);
        oa.Attributes=OBJ_CASE_INSENSITIVE;
        oa.ObjectName=&input;
        Local temp;
        if constexpr(fast){
            sum+=observe(temp.make(row,&oa));
        }else{
            UnicodeString src;
            src.appendPath(&input);
            const usvfs::CreateRerouter path{row.mapped?row.dest.c_str():static_cast<LPCWSTR>(src),row.mapped};
            auto redir=applyReroute(path);
            auto real=makeObjectAttributes(redir,&oa);
            if constexpr(compare){
                auto p=temp.make(row,&oa);
                require(p->Attributes==real->Attributes&&p->RootDirectory==real->RootDirectory);
                auto a=p->ObjectName,b=real->ObjectName;
                require(a->Length==b->Length&&a->MaximumLength==b->MaximumLength&&
                        !std::memcmp(a->Buffer,b->Buffer,a->Length+sizeof(wchar_t)));
            }
            sum+=observe(real.get());
        }
    }
    return sum;
}
int main(int argc,char**argv) try {
    require(argc==3);
    unsigned n=std::stoul(argv[1]), mapped=std::stoul(argv[2]);
    require(n&&mapped<=n&&n<=1000000);
    std::mt19937 rng(2406);
    for(unsigned count:{78u,168u,340u}){
        std::vector<Item> rows;
        rows.reserve(n);
        for(unsigned i=0;i<n;++i){
            std::wstring name=std::to_wstring(i)+L".esp";
            std::wstring a=L"\\??\\G:\\Game\\Data\\";
            std::wstring b=L"G:\\MO2\\mods\\example-한글\\";
            a.append(count-a.size()-name.size()-12,L'x');
            b.append(count-b.size()-name.size(),L'y');
            rows.push_back({a+name,b+name,i<mapped});
        }
        std::shuffle(rows.begin(),rows.end(),rng);
        const auto expected=run<false,true>(rows);
        for(unsigned i=0;i<10;++i){
            auto test=[&](bool fast){
                auto start=Clock::now();
                auto sum=fast?run<true,false>(rows):run<false,false>(rows);
                const auto us=std::chrono::duration_cast<std::chrono::microseconds>(Clock::now()-start).count();
                require(sum==expected);
                return us;
            };
            auto a=test(i%2!=0),b=test(i%2==0);
            if(i%2)std::swap(a,b);
            std::cout<<count<<' '<<i<<' '<<a<<' '<<b<<' '<<expected<<'\n';
        }
    }
} catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
