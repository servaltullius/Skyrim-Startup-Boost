// SPDX-License-Identifier: GPL-3.0-or-later
namespace startup::catalog {
using Names=std::vector<std::string>;
inline void gather(const usvfs::RedirectionTree::NodeT* item,Names& records,unsigned depth,bool recurse=true) {
    if(!item || depth>72 || records.size()>=480000)throw std::runtime_error("capacity");
    const auto& p=item->data().linkTarget;
    if(p.size()>0 && p.size()<1000 && !item->hasFlag(usvfs::shared::FLAG_DUMMY)){
        records.emplace_back(p.c_str(),p.size());
    }
    if(recurse){
        for(auto i=item->filesBegin();i!=item->filesEnd();++i)
            gather(i->second.get().get(),records,depth+1);
    }
}
inline Names request(const std::filesystem::path& data){
    auto root=usvfs::wideToUtf8FastRuntime(data.c_str(),data.native().size());
    if(root.empty())throw std::runtime_error("path");
    Names items;
    items.reserve(260000);
    {
        using namespace usvfs;
        const auto ctx=READ_CONTEXT();
        const auto base=ctx->redirectionTable()->findNodeView(root);
        if(!base.get() || !base->isDirectory())throw std::runtime_error("missing root");
        // Files in Data (including plugins) and the subtrees requested by
        // asset registration. Directory links are only hints for workers.
        for(auto i=base->filesBegin();i!=base->filesEnd();++i)
            gather(i->second.get().get(),items,0,false);
        for(auto branch:{"meshes","interface","textures","scripts","music","sound","strings","grass"}){
            const auto node=ctx->redirectionTable()->findNodeView(root+"\\"+branch);
            if(node.get() && node->isDirectory())gather(node.get().get(),items,0);
        }
    }
    return items;
}
} // namespace startup::catalog
