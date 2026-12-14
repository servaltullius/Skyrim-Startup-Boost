// This private include is placed after the pinned USVFS applyReroute definitions.
// Match only positive mappings on read-only opens and attribute queries.
// A delete entry for this exact canonical path always goes through the original.
// No file metadata or virtual mapping is retained after the individual call.

namespace startup::paths {
inline bool sameChoice(const usvfs::HookContext::ConstPtr& ctx,
                       const usvfs::HookCallContext& call, POBJECT_ATTRIBUTES attributes,
                       Api api,std::wstring_view candidate) {
    const auto name=CreateUnicodeString(attributes);
    if(api==createExisting) {
        // In the upstream OPEN_EXISTING path RerouteW::create selects the file.
        // A directory has a separate physical-directory check and is ineligible.
        const auto slow=usvfs::RerouteW::create(ctx,call,static_cast<LPCWSTR>(name));
        return slow.wasRerouted() && !slow.isDirectoryNode() && slow.fileName() &&
               candidate.size()>4 && candidate.substr(0,4)==LR"(\??\)" &&
               candidate.substr(4)==std::wstring_view(slow.fileName());
    }
    const auto slow=applyReroute(ctx,call,name);
    return slow.redirected && candidate==std::wstring_view(
        static_cast<LPCWSTR>(slow.path),slow.path.size());
}

inline bool selectExisting(POBJECT_ATTRIBUTES attributes,FastNtRerouteState& out,
                           const usvfs::HookCallContext& call,Api api,Observe& o) noexcept {
    using namespace usvfs;
    if(!o.b || !o.mode || fault.load(std::memory_order_acquire))return false;
    const auto& input=*attributes->ObjectName;
    const auto chars=input.Length/sizeof(wchar_t);
    if((input.Length&1) || chars<=7 || chars>=MAX_PATH+4 ||
       input.Length>input.MaximumLength || !call.active())return false;
    std::size_t narrow{};
    bool slash=false;
    if(!wideNtToAsciiUtf8Stack(input.Buffer,chars,out.utf8Buf,std::size(out.utf8Buf),narrow,slash)
       || slash || narrow!=chars-4 || !safe(std::wstring_view(input.Buffer+4,chars-4))) {
        o.add(sourceReject);
        return false;
    }
    try {
        const std::string_view path(out.utf8Buf,narrow);
        auto ctx=READ_CONTEXT();
        // Input is already exactly the unprefixed drive path which upstream
        // fastCanonicalizePathW would produce. Respect its case-sensitive map.
        if(k32DeleteTracker.contains(std::wstring(input.Buffer+4,chars-4))) {
            o.add(ineligible);
            return false;
        }
        bool parent{};
        auto node=ctx->redirectionTable()->findNodeView(path,&parent);
        if(!node.get() || node->data().linkTarget.empty()) {
            o.add(unmapped);
            return false;
        }
        if(api==createExisting && node->isDirectory()) {
            o.add(directory);
            return false;
        }
        const auto& link=node->data().linkTarget;
        auto actual=std::string_view(link.c_str(),link.length());
        if(actual.size()<4 || actual.back()=='/' ||
           (actual.back()=='\\' && !node->isDirectory())) {
            o.add(otherTarget);
            return false;
        }
        std::size_t n{};
        auto dest=out.outWBuf;
        if(!asciiTargetToNtWideStack(actual,false,dest,std::size(out.outWBuf),n)) {
            if(actual.back()=='\\')actual.remove_suffix(1);
            if(!target(actual,dest,std::size(out.outWBuf),n)){
                o.add(otherTarget);
                return false;
            }
            o.add(physical);
        } else {
            if(n<=4 || !safe(std::wstring_view(dest+4,n-4))){
                o.add(otherTarget);
                return false;
            }
            o.add(ascii);
        }
        o.add(eligible);
        const auto serial=o.b->fields[eligible].load(std::memory_order_relaxed);
        if(o.mode==1 || serial<=8 || serial%128==0) {
            o.add(checked);
            if(!sameChoice(ctx,call,attributes,api,std::wstring_view(dest,n))) {
                o.add(difference);
                fault.store(true,std::memory_order_release);
                return false;
            }
        }
        if(o.mode!=2 || fault.load(std::memory_order_acquire))return false;
        out.usOut.Length=static_cast<USHORT>(n*sizeof(wchar_t));
        out.usOut.MaximumLength=static_cast<USHORT>((n+1)*sizeof(wchar_t));
        out.usOut.Buffer=dest;
        out.oaOut=*attributes;
        out.oaOut.RootDirectory=nullptr;
        out.oaOut.ObjectName=&out.usOut;
        out.hasStat=false;
        o.add(used);
        return true;
    } catch(...) {
        o.add(difference);
        fault.store(true,std::memory_order_release);
        return false;
    }
}
} // namespace startup::paths
