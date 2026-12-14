  bool suitable() const noexcept {
    return !m_recordClass && !m_fileNames.empty() && m_fileNames.size()<=128 &&
        m_path.size()>=3 && m_path[1]==L':' && m_path[2]==L'\\' &&
        m_path.find(L'\0')==std::wstring::npos;
  }
  size_t batchSize() const noexcept { return m_recordPlaces.size(); }
  std::unique_ptr<SourceDirectory> readForBatch(const DirectoryRecordLayout& layout,
                                               std::vector<std::byte>& scratch) const {
    auto child=std::make_unique<SourceDirectory>(m_path);
    child->m_fileNames=m_fileNames;
    child->m_tentative=true;
    child->read(layout,scratch);
    if (child->m_recordPlaces.size()!=m_fileNames.size()) return {};
    for(const auto& item:child->m_recordPlaces) {
      const auto& place=item.second;
      if(place.size<layout.fileNameOffset) return {};
      auto data=std::span(child->m_records).subspan(place.offset,place.size);
      const DirectoryRecord value(layout,data);
      if(value.isTruncated()) return {};
    }
    return child;
  }
  void adopt(SourceDirectory& data) noexcept {
    m_recordPlaces.swap(data.m_recordPlaces);
    m_records.swap(data.m_records);
    m_recordClass=data.m_recordClass;
  }
  bool auditBatch(const SourceDirectory& data,const DirectoryRecordLayout& layout) {
    std::vector<std::byte> scratch;
    read(layout,scratch);
    if (m_recordPlaces.size()!=data.m_recordPlaces.size()) return false;
    for(const auto& [key,p]:m_recordPlaces){
      auto i=data.m_recordPlaces.find(key);
      if(i==data.m_recordPlaces.end() || p.size!=i->second.size || p.size<layout.fileNameOffset) return false;
      auto left=m_records.data()+p.offset;
      auto right=data.m_records.data()+i->second.offset;
      // Output rewrites NextEntryOffset and replaces short names, but
      // compare those as well to flag any discrepancy for investigation.
      if(std::memcmp(left,right,p.size)!=0) return false;
    }
    return true;
  }
