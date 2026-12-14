#pragma once
// Read-only helpers for comparing a subtree of the already running MO2 instance.
// No names are sent out of the VFS. The byte sequence lives for one request pair.
#include <mutex>
#include <string>
#include <vector>

namespace startup::view {
struct Scan {
    const std::string base;
    std::string value;
    unsigned nodes{};
    explicit Scan(std::string b):base(std::move(b)){ value.reserve(8u<<20); }

    bool below(std::string_view path) const noexcept {
        if(path.size()<base.size() || path.size()>4096)return false;
        for(std::size_t i=0;i<base.size();++i) {
            auto normal=[](unsigned char c){return c=='/'?'\\':(c>='A'&&c<='Z'?c+32:c);};
            if(normal(path[i])!=normal(base[i]))return false;
        }
        auto tail=path.substr(base.size());
        if(tail.find_first_of(":*?")!=tail.npos)return false;
        while(!tail.empty()){
            const auto j=tail.find_first_of("/\\");
            auto part=tail.substr(0,j);
            if(part.empty() || part.back()=='.' || part.back()==' ')return false;
            if(j==tail.npos)break;
            tail.remove_prefix(j+1);
        }
        return true;
    }
    void append(std::string_view s) {
        const auto n=static_cast<std::uint32_t>(s.size());
        value.append(reinterpret_cast<const char*>(&n),sizeof(n));
        value.append(s);
    }
    int visit(const usvfs::RedirectionTree::NodeT* node,unsigned depth=0) {
        if(!node || depth>64 || nodes>=500000 || value.size()>(96u<<20))return 10;
        ++nodes;
        const auto& link=node->data().linkTarget;
        const std::string_view dest(link.c_str(),link.size());
        if(!dest.empty() && !below(dest))return 11;
        if(dest.empty() && !node->isDirectory())return 12;
        usvfs::CachedFileStat child{};
        if(node->data().stat.tryRead(child) && (child.attributes&FILE_ATTRIBUTE_REPARSE_POINT))return 13;
        append(node->name());
        append(dest);
        value.push_back(node->isDirectory()?1:0);
        value.push_back(node->hasFlag(usvfs::shared::FLAG_DUMMY)?1:0);
        value.push_back(node->hasFlag(usvfs::shared::FLAG_CREATETARGET)?1:0);
        for(auto childIt=node->filesBegin();childIt!=node->filesEnd();++childIt) {
            if(auto e=visit(childIt->second.get().get(),depth+1))return e;
        }
        value.push_back(0);
        return 0;
    }
};
struct Shared {
    std::mutex mutex;
    std::wstring scope,physical;
    std::string snapshot;
};
inline Shared& one() {
    static Shared session;
    return session;
}
inline int measure(unsigned action,const wchar_t* branch,const wchar_t* watched,unsigned* count) {
    using namespace usvfs;
    if(action<1 || action>3 || !count || !branch || !watched || isFastRuntimeDisabled())return 1;
    auto& session=one();
    std::unique_lock guard(session.mutex,std::try_to_lock);
    if(!guard.owns_lock())return 2;
    if(action==1 && !session.snapshot.empty())return 3;
    if(action>1 && (session.scope!=branch || session.physical!=watched))return 4;
    if(action==3) {
        std::string{}.swap(session.snapshot);
        session.scope.clear();session.physical.clear();
        return 0;
    }
    *count=0;
    std::wstring_view src(branch), dest(watched);
    if(src.size()<4 || dest.size()<4 || dest.back()!=L'\\' || src.back()==L'\\')return 5;
    auto root=wideToUtf8FastRuntime(branch,src.size());
    Scan scan(wideToUtf8FastRuntime(watched,dest.size()));
    if(root.empty() || scan.base.size()<4)return 6;
    {
        auto ctx=READ_CONTEXT();
        if(k32DeleteTracker.intersectsTree(src))return 7;
        const auto item=ctx->redirectionTable()->findNodeView(root);
        if(!item.get() || !item->isDirectory())return 8;
        if(int error=scan.visit(item.get().get())) {
            *count=scan.nodes;
            return error;
        }
    }
    *count=scan.nodes;
    if(action==1) {
        session.scope=src;
        session.physical=dest;
        session.snapshot=std::move(scan.value);
        return 0;
    }
    return session.snapshot==scan.value?0:14;
}
} // namespace startup::view
extern "C" int WINAPI usvfsStartupViewV1(unsigned action,const wchar_t* branch,
                                         const wchar_t* watched,unsigned* count) noexcept {
    try{return startup::view::measure(action,branch,watched,count);}
    catch(...){return 99;}
}
