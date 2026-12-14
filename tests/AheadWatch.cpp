#define NOMINMAX
#include <windows.h>
#include "../startup/ahead/Guard.h"
#include "../startup/ahead/Inputs.h"
#include <fstream>
#include <future>
#include <thread>
#include <iostream>
#include <stdexcept>
#include <source_location>

static void require(bool ok,std::source_location pos=std::source_location::current()) {
    if(!ok){std::cerr<<"failure at "<<pos.line()<<" lastError "<<::GetLastError()<<std::endl;std::exit(4);}
}
int wmain(int argc,wchar_t** argv) {
    std::cout<<std::unitbuf;
    if(argc!=2)return 2;
    namespace fs=std::filesystem;
    fs::path root=argv[1];
    if(!fs::create_directory(root))return 3;
    auto child=root/L"child", file=child/L"sample.txt";
    require(fs::create_directory(child));
    using startup::ahead::Notify;
    {
        Notify a,b;
        std::thread worker([&](){
            require(a.open(root,true));
            require(b.open(root,false));
            require(a.current() && b.current());
        });
        worker.join();
        std::cout<<"issuer exited recursive="<<::WaitForSingleObject(a.handle,100)
                 <<" names="<<::WaitForSingleObject(b.handle,100)<<'\n';
    }
    {
        Notify a,b;
        std::promise<bool> arm,done;
        auto pending=done.get_future();
        std::thread worker([&](){
            arm.set_value(a.open(root,true) && b.open(root,false));
            pending.wait();
        });
        require(arm.get_future().get());
        require(a.current() && b.current());
        std::ofstream(file)<<"x";
        require(::WaitForSingleObject(a.handle,1500)==WAIT_OBJECT_0 && b.current());
        std::cout<<"creation observed\n";
        done.set_value(true);
        worker.join();
    }
    {
        Notify watch;
        require(watch.open(root,true) && watch.current());
        std::ofstream(file)<<"y";
        require(::WaitForSingleObject(watch.handle,1500)==WAIT_OBJECT_0);
        std::cout<<"same length write observed\n";
    }
    {
        Notify watch;
        require(watch.open(root,false) && watch.current());
        fs::rename(child,root/L"moved");
        require(::WaitForSingleObject(watch.handle,1500)==WAIT_OBJECT_0);
        std::cout<<"rename observed\n";
    }
    {
        using Watch=startup::ahead::WatchIO;
        using Kind=Watch::Kind;
        using startup::view::meshesTarget;
        require(meshesTarget("MOD/Meshes"));
        require(meshesTarget("A b\\MESHES\\test.hkx"));
        require(!meshesTarget("A\\sounds\\meshes\\test.hkx"));
        require(!meshesTarget("A\\meshes.old"));
        require(Watch::touches(Kind::Mods,L"source\\MESHES\\actor.hkx"));
        require(Watch::touches(Kind::Mods,L"source"));
        require(Watch::touches(Kind::Game,L"DATA\\meshes"));
        require(Watch::touches(Kind::Game,L"Data\\MESHES~1"));
        require(Watch::touches(Kind::Game,L"data"));
        require(!Watch::touches(Kind::Game,L"Data\\SKSE\\config.json"));
        require(!Watch::touches(Kind::Mods,L"mod\\meshes_old"));
        require(!Watch::touches(Kind::Mods,L"mod\\Plugins\\output"));
        auto mod=root/L"moved";
        auto meshes=mod/L"meshes";
        auto asset=meshes/L"animation.hkx";
        auto config=mod/L"SKSE";
        require(fs::create_directory(config));
        std::ofstream(config/L"sample.txt")<<"other";
        require(fs::create_directory(meshes));
        std::ofstream(asset)<<"x";
        {
            Watch test;
            require(test.open(root,Kind::Mods));
            require(test.current());
            std::ofstream(config/L"sample.txt")<<"z";
            for(int i=0;!test.changes && i<60;++i){ ::Sleep(2);require(test.current()); }
            require(test.changes && !test.error);
            std::ofstream(asset)<<"y";
            for(int i=0;test.current() && i<60;++i)::Sleep(2);
            std::cout<<"after modified "<<test.error<<" count "<<test.changes<<"\n";
            require(!test.current() && test.error==13);
        }
        {
            Watch test;
            require(test.open(root,Kind::Mods));
            fs::rename(meshes,mod/L"else");
            for(int i=0;test.current() && i<60;++i)::Sleep(2);
            std::cout<<"after rename "<<test.error<<" count "<<test.changes<<"\n";
            // NTFS can report the parent timestamp before the renamed child.
            require(!test.current() && (test.error==14 || test.error==13));
            fs::rename(mod/L"else",meshes);
        }
        {
            Watch test;
            require(test.open(root,Kind::Mods));
            require(fs::remove(asset));
            for(int i=0;test.current() && i<60;++i)::Sleep(2);
            std::cout<<"after delete "<<test.error<<" count "<<test.changes<<"\n";
            require(!test.current() && (test.error==12 || test.error==13));
        }
        require(fs::remove(meshes));
        require(fs::remove(config/L"sample.txt"));
        require(fs::remove(config));
        std::cout<<"selective subtree watches passed\n";
    }
    // Only the fixtures created in this run.
    require(fs::remove(root/L"moved"/L"sample.txt"));
    require(fs::remove(root/L"moved"));
    require(fs::remove(root));
    return 0;
}
