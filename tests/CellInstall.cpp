#include <Windows.h>
#include "../startup/records/CellInstall.h"
#include <array>
#include <cstdio>
#include <cstdlib>

#define CHECK(x) do { if (!(x)) { std::fprintf(stderr,"failed line %d\n",__LINE__); std::abort(); } } while(false)

int main() {
    using namespace startup::suite;
    auto run=[](unsigned failAt, MH_STATUS failure, bool valid, bool rollback, bool persistent) {
        std::array<unsigned,4> attempts{};
        unsigned errors=0,checks=0;
        auto status=[&](unsigned index) {
            ++attempts[index];
            if (index==failAt && (attempts[index]==1 || persistent)) return failure;
            return MH_OK;
        };
        bool installed=ModexCells::installCells(status,[&] { ++checks;return valid; },
            [&](HookAttempt& t) {
                t.stage="apply";
                t.rollback=rollback?MH_OK:MH_ERROR_MEMORY_PROTECT;
                return status(3);
            },[&](int pass,const HookAttempt& t,MH_STATUS) {
                CHECK(pass==int(++errors));
                CHECK(std::string_view(t.stage)!="validate");
            });
        const bool retry=failAt<3 ? failure==MH_ERROR_MEMORY_ALLOC :
            rollback && (failure==MH_ERROR_MEMORY_ALLOC || failure==MH_ERROR_MEMORY_PROTECT);
        CHECK(checks==unsigned(retry));
        CHECK(installed==(retry && valid && !persistent));
        for(unsigned i=0;i<4;i++) {
            const unsigned count=i==failAt && retry && valid ? 2 : i<=failAt || installed ? 1 : 0;
            CHECK(attempts[i]==count);
        }
    };
    for(unsigned i=0;i<4;i++) {
        run(i,MH_ERROR_MEMORY_ALLOC,true,true,false);
        run(i,MH_ERROR_MEMORY_ALLOC,false,true,false);
        run(i,MH_ERROR_MEMORY_ALLOC,true,true,true);
        run(i,MH_ERROR_UNSUPPORTED_FUNCTION,true,true,false);
        run(i,MH_ERROR_ALREADY_CREATED,true,true,false);
    }
    run(3,MH_ERROR_MEMORY_PROTECT,true,true,false);
    run(3,MH_ERROR_MEMORY_PROTECT,true,false,false);
    std::puts("PASS Modex retry, ownership, revalidation, rollback and persistent failures");
}
