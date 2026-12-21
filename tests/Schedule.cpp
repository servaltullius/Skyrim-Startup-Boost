#include <cassert>
#include "../startup/schedule/Choice.h"
using namespace startup::schedule;
int main(){
    Slots slots{};
    assert(select(slots,0)==none);
    slots[0]={true,true,0,0,90};
    slots[8]={true,true,0,0,4};
    slots[2]={true,true,1,0,50};
    slots[13]={true,true,1,0,60};
    assert(select(slots,8)==13);
    Slots fresh=slots;
    fresh[8].idle=82;
    assert(coreIdle(fresh,0)==82 && coreIdle(fresh,none)==0);
    assert(loaderChoice(slots,fresh,13,select(fresh,8))==0);
    assert(loaderChoice(slots,fresh,13,none)==13);
    fresh[8].idle=51;
    assert(loaderChoice(slots,fresh,13,0)==13);
    fresh[8].idle=84;
    fresh[8].available=false;
    assert(loaderChoice(slots,fresh,13,0)==13);
    fresh[8].available=true;
    fresh[0].core=4;
    assert(loaderChoice(slots,fresh,13,0)==13);
    fresh[0].core=0;
    slots[13].performance=fresh[13].performance=1;
    assert(loaderChoice(slots,fresh,13,0)==13);
    slots[13].performance=0;
    slots[2].available=false;
    assert(select(slots,13)==0);
    slots[3]={true,true,2,1,20};
    slots[4]={true,true,3,1,20};
    assert(select(slots,4)==4);
    slots[4].idle=0;
    assert(select(slots,4)==3);
    slots[3].available=false;
    slots[8].available=false;
    assert(select(slots,0)==none);
    slots[63]={true,true,8,0,75};
    assert(select(slots,334)==63);
}
