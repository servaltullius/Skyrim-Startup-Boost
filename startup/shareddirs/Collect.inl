// Reconstruct exactly the input to Inventory.cpp's sorter. No case folding
// or serialization of timestamps on this path. A partial tree is unusable.
Wide decode(const std::string& utf8){
    require(!utf8.empty() && utf8.size()<4096);
    Wide decoded(utf8.size(),L'\0');
    const int n=::MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,utf8.data(),
        static_cast<int>(utf8.size()),decoded.data(),static_cast<int>(decoded.size()));
    require(n>0);
    decoded.resize(n);
    require(decoded.find(L'\0')==Wide::npos && decoded.find(L'\ufffd')==Wide::npos &&
            decoded.find_first_of(L"\\/:")==Wide::npos && decoded.back()!=L'.' && decoded.back()!=L' ');
    return decoded;
}
void collect(const Dir& dir,Level level,const std::vector<Wide>& groups,std::vector<Item>& items){
    require(dir.inventoryOk);
    const auto append=[&](const auto& child,const Dir* next){
        auto name=decode(child.nameU8);
        if(level==Level::Base && !same(name,L"root") &&
           std::none_of(groups.begin(),groups.end(),[&](const auto& s){return same(s,name);}))return;
        if(level==Level::Root && !same(name,L"data"))return;
        const auto& st=child.stat;
        require(st.isValid() && st.attributes && !(st.attributes&FILE_ATTRIBUTE_REPARSE_POINT) &&
                bool(st.attributes&FILE_ATTRIBUTE_DIRECTORY)==(next!=nullptr));
        items.push_back({std::move(name),st.attributes,st.endOfFile,next});
    };
    for(const auto& f:dir.files)append(f,nullptr);
    for(const auto& d:dir.subdirs)append(d,&d);
}
