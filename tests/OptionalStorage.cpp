#include "PCH.h"
#include "../startup/combo/OptionalStorage.h"
#include "../startup/fonts/MenuRoute.h"
#include <cstdio>
#include <future>

namespace {
using startup::bridge::acceptable;
using startup::bridge::block;
using Address = std::uintptr_t;
constexpr std::uint32_t sites[] = {16,128,700};
constexpr Address base=0x200000000ull;
constexpr Address reach=0x7fffffffull;
static_assert(acceptable(base,sites,base+4096,0,block));
static_assert(!acceptable(base,sites,base+4096,1,block));
static_assert(!acceptable(base,sites,base+4096,0,block-1));
static_assert(!acceptable(base,sites,0,0,block));
static_assert(!acceptable(0,sites,base+4096,0,block));
static_assert(!acceptable(base,{},base+4096,0,block));
static_assert(!acceptable(~Address{0}-4,sites,~Address{0}-1024,0,block));
static_assert(!acceptable(base,sites,~Address{0}-12,0,block));
static_assert(acceptable(base,sites,base+16+5+reach-(block-1),0,block));
static_assert(!acceptable(base,sites,base+16+5+reach-(block-2),0,block));
static_assert(acceptable(base,sites,base+700+5-reach,0,block));
static_assert(!acceptable(base,sites,base+700+4-reach,0,block));
constexpr Address one[]={base+712};
constexpr Address many[]={base+88,base+300,base+1400};
constexpr Address tooDistant[]={base+88,base+300,base+1000+reach};
constexpr Address bad[]={base+88,0,base+1400};
static_assert(startup::bridge::localRange(base,sites,one));
static_assert(startup::bridge::localRange(base,sites,many));
static_assert(!startup::bridge::localRange(base,sites,{}));
static_assert(!startup::bridge::localRange(base,sites,std::span(many).first(2)));
static_assert(!startup::bridge::localRange(base,sites,tooDistant));
static_assert(!startup::bridge::localRange(base,sites,bad));
static_assert(!startup::bridge::localRange(~Address{0}-2,sites,one));
static_assert(!startup::bridge::localRange(0,sites,many));
constexpr Address lower[]={base+705-reach}, upper[]={base+21+reach};
constexpr Address below[]={base+704-reach}, above[]={base+22+reach};
static_assert(startup::bridge::localRange(base,sites,lower));
static_assert(startup::bridge::localRange(base,sites,upper));
static_assert(!startup::bridge::localRange(base,sites,below));
static_assert(!startup::bridge::localRange(base,sites,above));
// A mapped-face call and an adjacent unrelated call, represented by data only.
// Neither the buffer nor either of the dummy destinations is ever executed.
bool roundTrip() {
    std::array<std::uint8_t,96> data{};
    const auto image=reinterpret_cast<Address>(data.data());
    constexpr std::uint32_t offsets[]{32};
    const auto source=image+offsets[0];
    const Address original=image+8, mapped=image+80;
    data[32]=0xe8;
    const std::int32_t displacement=-29;
    std::memcpy(data.data()+33,&displacement,sizeof(displacement));
    std::memcpy(data.data()+37,data.data()+32,5);
    const auto previous=data;
    using startup::suite::MenuFaces::MappedCall;
    MappedCall direct, distant, failed;
    auto change=[&](MappedCall& client,Address handler,bool install,auto reserve) {
        return client.update(image,source+5,original,handler,install,reserve);
    };
    const auto request=startup::bridge::reserve;
    if (!change(direct,mapped,true,request) || direct.relay || !direct.storage.empty() ||
        !startup::modules::directCall(source,mapped) || change(direct,mapped,true,request) ||
        !change(direct,mapped,false,request) || previous!=data) return false;
    const Address farHandler=image+reach+1024;
    if (change(failed,farHandler,true,request) || previous!=data) return false;
    alignas(16) std::array<std::byte,block> scratch{};
    auto supply=[&](SKSE::Trampoline& s,Address) {
        s.set_trampoline(scratch.data(),scratch.size());
        return true;
    };
    if (!change(distant,farHandler,true,supply) || !distant.relay ||
        !startup::modules::directCall(source,reinterpret_cast<Address>(scratch.data())) ||
        !distant.storage.allocated_size() || std::memcmp(data.data()+37,previous.data()+37,5)) return false;
    data[33]^=1;
    const auto external=data;
    if (change(distant,farHandler,false,request) || data!=external) return false;
    data[33]^=1;
    return change(distant,farHandler,false,request) && previous==data;
}
bool exercise() {
    SKSE::Trampoline lib("Local startup tests");
    if (startup::bridge::reserve(lib,0)) return false;
    // The separately generated test object returns a null allocation. Do not
    // link this test with the production object or run it inside the game.
    for (int i=0;i<1200;++i) {
        if (startup::bridge::reserve(lib,base) || !lib.empty() || lib.free_size()) return false;
        using startup::bridge::LocalRoute;
        using startup::bridge::supportsLocalRoute;
        {
            LocalRoute first(lib,base,sites,many);
            LocalRoute second(lib,base,sites,one);
            if(!supportsLocalRoute(first) || supportsLocalRoute(second))return false;
            for(std::size_t j=0;j<3;++j)
                if(!LocalRoute::matches(&lib,base+sites[j],many[j]) ||
                    LocalRoute::matches(&lib,base+sites[j]+1,many[j]) ||
                    LocalRoute::matches(&lib,base+sites[j],many[(j+1)%3]) ||
                    LocalRoute::matches(nullptr,base+sites[j],many[j]))return false;
        }
        if(LocalRoute::matches(&lib,base+sites[0],many[0]))return false;
        LocalRoute failed(lib,base,sites,tooDistant);
        if(supportsLocalRoute(failed))return false;
        LocalRoute shared(lib,base,sites,one);
        if(!supportsLocalRoute(shared) || !LocalRoute::matches(&lib,base+sites[2],one[0]))return false;
    }
    return true;
}
}
int main() {
    if (!roundTrip()) return 2;
    std::puts("PASS menu calls, local and distant, unavailable storage and exact restoration");
    std::future<bool> jobs[4];
    for (auto& j:jobs) j=std::async(std::launch::async,exercise);
    for (auto& j:jobs) if(!j.get())return 1;
    std::puts("Optional SKSE storage: 4800 allocation failures returned without terminating, 4800 route and scope checks passed");
    return 0;
}
