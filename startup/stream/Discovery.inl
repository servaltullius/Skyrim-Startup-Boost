// Local implementation for Parsing::Discovery. It is strictly a reader.
// The same file order is required even where two directories have equal priority.
struct FeedState {
    ::startup::stream::Feed api{};
    std::shared_ptr<::startup::ahead::Batch> armed;
    std::unique_ptr<::startup::stream::Table> table;
    unsigned stats[5]{};
    bool active{};
};
inline FeedState& feed(){
    static auto* s=new FeedState;
    return *s;
}
void startFeed() noexcept {
    try{
        if(StartupBatch::reference() || !fs::is_regular_file(L"Data\\SKSE\\Plugins\\OARStartup.stream"))return;
        const bool audit=fs::is_regular_file(L"Data\\SKSE\\Plugins\\OARStartup.auditAhead");
        const bool fast=fs::is_regular_file(L"Data\\SKSE\\Plugins\\OARStartup.fastAhead");
        if(audit==fast)return;
        auto& f=feed();
        if(f.api)return;
        const auto h=::GetModuleHandleW(L"usvfs_x64.dll");
        if(!h)return;
        f.api=reinterpret_cast<::startup::stream::Feed>(::GetProcAddress(h,"usvfsStartupDirectoryFeedV1"));
        if(!f.api)return;
        auto b=std::make_shared<::startup::ahead::Batch>(audit);
        auto begin=Clock::now();
        b->guard.first=b->guard.arm();
        b->armTime=elapsed(begin);
        const int s=b->guard.first?100+b->guard.first:
                    f.api(1,b->guard.branch.c_str(),nullptr,nullptr,f.stats);
        if(!s){
            f.armed=b;
            f.active=true;
        }
        logger::info("OARS1 pid={} result={} nodes={} arm={}",::GetCurrentProcessId(),s,
                     b->guard.nodes,b->armTime);
    }catch(...){}
}
inline void finishFeed() noexcept {
    auto& f=feed();
    if(!f.active || !f.armed)return;
    try{
        auto begin=Clock::now();
        auto t=std::make_unique<::startup::stream::Table>();
        auto s=f.api(2,f.armed->guard.branch.c_str(),::startup::stream::Table::add,t.get(),f.stats);
        f.active=false;
        if(!s && !f.armed->valid())s=31;
        logger::info("OARS2 pid={} result={} dirs={} entries={} invalid={} partial={} sent={} duplicates={} ms={}",
                     ::GetCurrentProcessId(),s,f.stats[0],f.stats[1],f.stats[2],f.stats[3],
                     f.stats[4],t->duplicates,elapsed(begin));
        if(!s)f.table=std::move(t);
        else f.armed.reset();
    }catch(...){
        if(f.active && f.armed)f.api(3,f.armed->guard.branch.c_str(),nullptr,nullptr,f.stats);
        f.active=false;
        f.armed.reset();
        f.table.reset();
    }
}
inline bool traverse(const ::startup::stream::Table& t,const fs::path& base,const std::wstring& relative,
                     Snapshot& s,unsigned depth){
    if(depth>64 || base.native().size()>259 || s.files+s.dirs>=600000)return false;
    return t.list(relative,[&](std::wstring_view child,unsigned flags)->bool{
        if((flags&FILE_ATTRIBUTE_DIRECTORY)==0){++s.files;return true;}
        ++s.dirs;
        auto path=base/child;
        if(!IsPathValid(path))return true;
        const auto stem=path.stem().string();
        if(Utils::CompareStringsIgnoreCase(stem,"openanimationreplacer"sv) ||
           Utils::CompareStringsIgnoreCase(stem,"dynamicanimationreplacer"sv)){
            fs::directory_entry entry(path);
            if(entry.is_symlink() || !entry.is_directory())return false;
            s.roots.push_back(entry);
            return true;
        }
        auto key=relative;
        if(!key.empty())key.push_back(L'\\');
        key.append(child);
        return traverse(t,path,key,s,depth+1);
    });
}
inline Snapshot observed(const fs::directory_entry& start){
    auto& f=feed();
    auto table=std::move(f.table);
    auto b=std::move(f.armed);
    if(!table || !b)return scan(start);
    try{
        auto begin=Clock::now();
        Snapshot s{};
        s.base=fs::absolute(start.path());
        bool ok=traverse(*table,start.path(),{},s,0) && !s.roots.empty() && b->valid();
        s.ms=elapsed(begin);
        const auto original=Clock::now();
        if(ok && b->audit){
            auto reference=scan(start,false);
            ok=reference.base==s.base && reference.dirs==s.dirs && reference.files==s.files &&
                reference.roots.size()==s.roots.size();
            if(ok){
                for(std::size_t i=0;i<s.roots.size();++i){
                    if(s.roots[i].path().native()!=reference.roots[i].path().native()){ok=false;break;}
                }
            }
            if(ok)s.roots=std::move(reference.roots);
        }
        logger::info("OARS3 pid={} audit={} ok={} roots={} dirs={} files={} ms={} reference={}",
            ::GetCurrentProcessId(),int(b->audit),int(ok),s.roots.size(),s.dirs,s.files,s.ms,elapsed(original));
        if(ok && b->valid()){
            s.observed=true;
            ::startup::ahead::primed()=std::move(b);
            ::startup::ahead::begin(s.roots);
            return s;
        }
    }catch(...){}
    b.reset();
    ::startup::ahead::primed().reset();
    return scan(start);
}
inline bool confirmed(){
    auto b=::startup::ahead::context().active.load();
    if(b && b->guard.first==0 && b->guard.second==0 && b->valid())return true;
    ::startup::ahead::context().active.store(nullptr);
    return false;
}
