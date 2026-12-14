// SPDX-License-Identifier: GPL-3.0-or-later
// A fresh private shared-memory segment, entirely local to this program.
#define main replay_original_main
#include "../mo2/Replay.cpp"
#undef main
#include <random>
#include <thread>

namespace trial=::startup::ranks;
using Paths=std::vector<std::string>;

static void expect(bool ok) {
    if(!ok)throw std::runtime_error("guard or lookup mismatch");
}
static void check(const RedirectionTree& root, std::string_view name) {
    bool before=true,after=false,borrowed=false;
    auto ref=root.findNodeView(name,&before);
    trial::Counts c{};
    auto alt=root.rankedSearch<true,false>(name,&after,c);
    auto weak=root.rankedSearch<true,true>(name,&borrowed,c);
    expect(ref==alt && ref==weak && before==after && before==borrowed);
}
static void add(RedirectionTreeContainer& tree,const std::string& name,bool dir) {
    auto entry=RedirectionDataLocal(name+"-target");
    if(dir)tree.addDirectory(fs::path(name),entry,shared::FLAG_DIRECTORY,false);
    else tree.addFile(fs::path(name),entry,true);
}
template<int mode>
static void timePass(RedirectionTreeContainer& tree,const Paths& paths,const char* set) {
    std::size_t found=0,parents=0;
    trial::Counts stats{};
    auto& root=*tree.get();
    auto t=Clock::now();
    for(auto const& name:paths) {
        bool isdir=false;
        auto lookup=[&]{
            if constexpr(mode==0)return root.findNodeView(name,&isdir);
            else return root.rankedSearch<false,mode==2>(name,&isdir,stats);
        };
        auto p=lookup();
        found+=!!p;
        parents+=isdir;
    }
    auto ms=elapsed(t);
    std::cout<<set<<" "<<mode<<" "<<paths.size()<<" "<<found<<" "<<parents<<" "<<ms<<"\n";
}
int main(int argc, char** argv)
try {
    if(argc!=2)throw std::runtime_error("manifest path required");
    auto log=spdlog::null_logger_mt("usvfs");
    std::locale loc(std::locale(),new fs::detail::utf8_codecvt_facet);
    fs::path::imbue(loc);
    const auto label="lookupRank_"+std::to_string(GetCurrentProcessId())+"_"+
                     std::to_string(Clock::now().time_since_epoch().count())+"_1";
    RedirectionTreeContainer tree(label,std::size_t(256)<<20);
    std::ifstream input(argv[1],std::ios::binary);
    std::string line;
    Paths names;
    std::size_t n=0;
    while(std::getline(input,line)) {
        auto tab=line.find('\t',2);
        expect(tab!=line.npos && tab>2 && line[1]=='\t' && (line[0]=='D'||line[0]=='F'));
        auto path=line.substr(2,tab-2);
        auto val=RedirectionDataLocal(line.substr(tab+1));
        if(line[0]=='D')tree.addDirectory(fs::path(path),val,shared::FLAG_DIRECTORY,false);
        else tree.addFile(fs::path(path),val,true);
        names.push_back(path);
        if(++n%4==0)names.push_back(path+".absent-asset");
        if(n%8==0){
            std::replace(path.begin(),path.end(),'\\','/');
            if(path.size()>3&&path[1]==':'&&path[2]=='/'){
                if(path[0]>='A'&&path[0]<='Z')path[0]+='a'-'A';
                else if(path[0]>='a'&&path[0]<='z')path[0]-='a'-'A';
                path.insert(3,"./");
            }
            names.push_back(path);
        }
    }
    expect(n>0 && input.eof());
    void* ptr{};
    size_t bytes{};
    tree.getBuffer(ptr,bytes);
    expect(bytes==(std::size_t(256)<<20));
    for(auto s:{"","/",R"(X:\)","x:","././.","foo//bar","a/../b","한글/모드/메시",
                R"(\\server\share\f)",R"(Y:relative)",R"(\\?\G:\mixed\./path)"})check(*tree.get(),s);
    // Exercise insertion at both ends and between previous answers.
    std::string base="Q:\\private_trial\\테스트";
    for(auto s:{"a","c","m","q","x","Z","1","b","D","h","k","요","가"}){
        auto path=base+'\\'+s;
        check(*tree.get(),path);
        add(tree,path,false);
        expect(!!tree.get()->findNodeView(path));
        for(auto probe:{"0","a","b","c","f","m","n","M","q","z","Z","한","가","있음"})
            check(*tree.get(),base+'\\'+probe);
    }
    trial::run.begin(1);
    // Outside a guard, and under a write guard, must take the original lookup.
    const auto sample=base+"\\a";
    bool parent=false;
    expect(tree.checkedLookup(sample,&parent)==tree.get()->findNodeView(sample));
    tree.enterWrite();
    expect(tree.checkedLookup(sample,&parent)==tree.get()->findNodeView(sample));
    tree.leaveWrite();
    expect(!trial::run.calls.load());
    tree.enterRead();
    expect(!!tree.checkedLookup(sample,&parent));
    expect(parent && trial::run.calls.load()==1);
    std::cout<<std::fixed<<std::setprecision(3);
    for(int p=0;p<2;++p) {
        const auto set=p?"shuffled":"ordered";
        if(p)std::shuffle(names.begin(),names.end(),std::mt19937(104));
        for(auto const& s:names) {
            (void)tree.checkedLookup(s,&parent);
            check(*tree.get(),s);
        }
        for(int j=0;j<4;++j) {
            if(j==0||j==3){
                timePass<0>(tree,names,set);
                timePass<1>(tree,names,set);
                timePass<2>(tree,names,set);
            } else {
                timePass<2>(tree,names,set);
                timePass<1>(tree,names,set);
                timePass<0>(tree,names,set);
            }
        }
    }
    auto& r=trial::run;
    expect(!r.wrong.load() && r.checks.load()==1+2*names.size());
    // Concurrent readers use independent live read-only vectors and a shared
    // table of integers. They cannot publish an address to another reader.
    std::vector<std::thread> threads;
    const auto& root=*tree.get();
    for(std::size_t i=0;i<8;++i)
        threads.emplace_back([&root,&names,i]{for(auto j=i;j<names.size();j+=8)check(root,names[j]);});
    for(auto& t:threads)t.join();
    tree.leaveRead();
    std::cout<<"summary "<<r.checks.load()<<" "<<r.wrong.load()<<" "<<r.steps.load()<<" "
             <<r.tried.load()<<" "<<r.proved.load()<<" "<<r.misses.load()<<"\n";
    return 0;
} catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
