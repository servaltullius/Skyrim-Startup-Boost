// SPDX-License-Identifier: GPL-3.0-or-later
#include "Collect.inl"
namespace startup::catalog {

void Warm::start() noexcept {
    const auto begin=now();
    try {
        const InternalIoScope internal;
        if(!InternalIoScope::isActive())throw std::runtime_error("native reader");
        auto paths=request(data);
        gatherUs=now()-begin;
        records=paths.size();
        std::unordered_map<std::wstring,std::size_t> index;
        struct Batch { std::wstring folder;std::vector<std::wstring> names; };
        std::vector<Batch> dirs;
        dirs.reserve(44000);
        for(const auto& item:paths){
            if(cancelled.load())return;
            auto path=ush::string_cast<std::wstring>(item,ush::CodePage::UTF8);
            if(path.empty() || path.size()>=MAX_PATH || path.back()==L'/')continue;
            if(path.back()==L'\\')path.pop_back();
            if(guard.mod(path).empty())continue;
            auto pos=path.rfind(L'\\');
            if(pos==path.npos || pos<guard.prefix.size() || pos+1>=path.size())continue;
            const auto parent=path.substr(0,pos);
            auto [it,added]=index.try_emplace(parent,dirs.size());
            if(added){
                if(dirs.size()>=62000)throw std::runtime_error("lists");
                dirs.push_back({parent,{}});
            }
            auto& keys=dirs[it->second].names;
            if(keys.size()<=2048)keys.push_back(path.substr(pos+1));
        }
        Names().swap(paths);
        lists=dirs.size();

        // Check each path component. Windows change notification on a parent
        // directory does not cover arbitrary targets reached via junctions.
        std::unordered_map<std::wstring,bool> physical;
        for(auto& b:dirs){
            if(cancelled.load())return;
            auto& name=b.folder;
            for(auto p=guard.prefix.size();;){
                auto q=name.find(L'\\',p);
                auto parent=name.substr(0,q);
                auto [it,added]=physical.try_emplace(parent,false);
                if(added){
                    auto attr=::GetFileAttributesW(parent.c_str());
                    it->second=attr!=INVALID_FILE_ATTRIBUTES && (attr&FILE_ATTRIBUTE_DIRECTORY) &&
                               !(attr&FILE_ATTRIBUTE_REPARSE_POINT);
                }
                if(!it->second){b.names.clear();break;}
                if(q==name.npos)break;
                p=q+1;
            }
        }
        for(auto cls:{FileFullDirectoryInformation,FileBothDirectoryInformation}){
            if(cancelled.load())break;
            auto layout=findDirectoryRecordLayout(cls);
            if(!layout)continue;
            auto& map=cache[slot(cls)];
            {
                std::unique_lock edit(lock);
                map.reserve(dirs.size());
            }
            std::atomic<std::size_t> next{};
            auto read=[&](){
                const InternalIoScope scope;
                if(!InternalIoScope::isActive())return;
                std::vector<std::byte> scratch;
                while(!cancelled.load()){
                    auto i=next.fetch_add(1);
                    if(i>=dirs.size())break;
                    const auto& b=dirs[i];
                    if(b.names.empty() || b.names.size()>2048){++oversize;continue;}
                    auto task=std::make_shared<SourceDirectory>(b.folder);
                    for(const auto& name:b.names)task->addFileName(name);
                    if(!task->build(*layout,scratch)){++misses;continue;}
                    readNames+=task->requestedCount();
                    ++readCount;
                    std::unique_lock write(lock);
                    map.try_emplace(b.folder,std::move(task));
                }
            };
            auto first=std::async(std::launch::async,read);
            auto second=std::async(std::launch::async,read);
            read();
            first.get();
            second.get();
        }
        totalUs=now()-begin;
        done=true;
    } catch (...) {
        unusable=true;
        failed=1;
    }
}

bool Warm::find(SourceDirectory& local,const DirectoryRecordLayout& layout,std::vector<std::byte>& work) {
    const auto p=phase.load();
    if(!p || p>3 || cancelled.load() || unusable.load())return false;
    const auto cls=slot(layout.informationClass);
    auto& counts=bins[p-1][cls];
    ++counts.requests;
    if(!mode || cls>=cache.size())return false;
    Dir dir;
    {
        std::shared_lock read(lock);
        auto it=cache[cls].find(local.pathKey());
        if(it==cache[cls].end())return false;
        dir=it->second;
    }
    ++counts.found;
    if(!local.covers(*dir,layout))return false;
    auto src=guard.mod(local.pathKey());
    if(!guard.valid(src)){++counts.changed;return false;}
    const auto begin=now();
    const auto i=++counts.accepted;
    counts.entries+=local.requestedCount();
    if(mode==1 || (i-1)%128==0){
        local.readNormally(layout,work);
        counts.liveUs+=now()-begin;
        ++counts.checked;
        if(!local.verifyAgainst(*dir,layout)){
            ++counts.different;
            if(mode==2)unusable=true;
        }
        return true;
    }
    local.take(*dir,layout);
    counts.copyUs+=now()-begin;
    ++counts.used;
    counts.cached+=local.requestedCount();
    return true;
}
inline bool supply(SourceDirectory& local,const DirectoryRecordLayout& layout,std::vector<std::byte>& work) noexcept {
    if(!enabled.load(std::memory_order_acquire))return false;
    try{
        auto session=running().load();
        return session && session->find(local,layout,work);
    }catch(...){return false;}
}
} // namespace startup::catalog
