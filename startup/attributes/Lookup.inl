// SPDX-License-Identifier: GPL-3.0-or-later
namespace startup::projection {
bool pick(std::wstring_view name,Metadata& data,const std::byte*& token) noexcept {
    try{
        if(!catalog::enabled.load(std::memory_order_acquire) || isInternalDirectoryIo())return false;
        auto session=catalog::running().load();
        if(!session || !session->mode || session->unusable.load() || session->cancelled.load())return false;
        const auto mod=session->guard.mod(name);
        if(mod.empty())return false;
        const auto i=name.rfind(L'\\');
        if(i==name.npos || i<session->guard.prefix.size() || i+1>=name.size())return false;
        const std::wstring dir(name.substr(0,i));
        const std::wstring file(name.substr(i+1));
        catalog::Warm::Dir holder;
        {
            std::shared_lock read(session->lock);
            const auto& all=session->cache[0];
            auto it=all.find(dir);
            if(it==all.end())return false;
            holder=it->second;
        }
        return holder && holder->sample(file,data,token) && session->guard.valid(mod);
    }catch(...){return false;}
}
} // namespace startup::projection
