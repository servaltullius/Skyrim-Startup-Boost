#include "Watch.h"
#include <cstdio>

int wmain(int argc,wchar_t** argv){
    if(argc!=2)return 1;
    startup::dirs::Watch watch;
    if(watch.clean(argv[1])||!watch.begin(argv[1])||!watch.clean(argv[1])||
       watch.clean(std::wstring(argv[1])+L"x"))return 2;
    puts("ready");
    fflush(stdout);
    if(getchar()!='1')return 3;
    for(int i=0;i<100&&watch.clean(argv[1]);++i)Sleep(10);
    if(watch.clean(argv[1]))return 4;
    watch.reset();
    if(watch.clean(argv[1]))return 5;
    return 0;
}
