  // Fast-path only the requests whose exact names and native record layout
  // were already read by this instance of the process.
  const std::wstring& pathKey() const noexcept { return m_path; }
  size_t requestedCount() const noexcept { return m_fileNames.size(); }
  void readNormally(const DirectoryRecordLayout& layout,std::vector<std::byte>& buf) { read(layout,buf); }
  bool build(const DirectoryRecordLayout& layout,std::vector<std::byte>& buf) {
    m_background=true;
    read(layout,buf);
    if(m_fileNames.size()!=m_recordPlaces.size())return false;
    for(const auto& [name,p]:m_recordPlaces){
        if(p.size<layout.fileNameOffset)return false;
        auto data=std::span(m_records).subspan(p.offset,p.size);
        const DirectoryRecord r(layout,data);
        if(r.isTruncated() || r.fileNameView()!=name)return false;
        if(layout.fileNameOffset>=60){
            DWORD attr{};
            std::memcpy(&attr,data.data()+56,sizeof(attr));
            if((attr&FILE_ATTRIBUTE_REPARSE_POINT)!=0)return false;
        }
    }
    return true;
  }
  bool covers(const SourceDirectory& data,const DirectoryRecordLayout& layout) const {
    if(data.m_recordClass!=layout.informationClass || data.m_recordPlaces.size()<m_fileNames.size())return false;
    for(const auto& name:m_fileNames)if(!data.m_recordPlaces.contains(name))return false;
    return true;
  }
  bool verifyAgainst(const SourceDirectory& data,const DirectoryRecordLayout& layout) const {
    if(m_recordClass!=layout.informationClass || m_recordPlaces.size()!=m_fileNames.size())return false;
    for(const auto& [name,p]:m_recordPlaces) {
        auto found=data.m_recordPlaces.find(name);
        if(found==data.m_recordPlaces.end())return false;
        const auto& other=found->second;
        if(p.size!=other.size || p.size<layout.fileNameOffset)return false;
        auto a=m_records.data()+p.offset;
        auto b=data.m_records.data()+other.offset;
        // NextEntryOffset is reconstructed by DirectoryOutput after merging.
        if(std::memcmp(a+4,b+4,p.size-4)!=0)return false;
    }
    return true;
  }
  void take(const SourceDirectory& data,const DirectoryRecordLayout& layout) {
    // Build into an independent temporary, so a failed allocation can fall back.
    SourceDirectory fresh(m_path);
    for(const auto& name:m_fileNames){
        auto p=data.m_recordPlaces.at(name);
        const auto span=std::span(data.m_records).subspan(p.offset,p.size);
        fresh.keep(name,DirectoryRecord(layout,span));
    }
    m_recordPlaces.swap(fresh.m_recordPlaces);
    m_records.swap(fresh.m_records);
    m_recordClass=layout.informationClass;
  }
