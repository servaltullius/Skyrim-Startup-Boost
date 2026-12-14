"""Apply the single-scan record reuse experiment. The original reader is the fallback."""
from prepare import edit


def transform(s,mode):
    if mode not in (1,2):
        raise ValueError('Unsupported variant')
    s=edit(s,'  NTSTATUS fill(const DirectoryQuery& query, HANDLE source, DirectoryOutput& output);',
           '''  NTSTATUS fill(const DirectoryQuery& query, HANDLE source, DirectoryOutput& output);
  std::span<const std::byte> remainder{};''')
    s=edit(s,'  // what follows the dots belongs', '''  remainder={};
  // what follows the dots belongs''')
    s=edit(s,'''      if (m_pendingDots->empty()) {
        return;
      }''','''      if (m_pendingDots->empty()) {
        const auto n=record.nextEntryOffset();
        if(n && n<data.size() && n%sizeof(WCHAR)==0) remainder=data.subspan(n);
        return;
      }''')
    s=edit(s,'  void addFileName(std::wstring fileName)',r'''  // Consume only a complete set of exact-name records for this physical source.
  // Partial matches are discarded. Normal read() clears scratch data on fallback.
  void prime(const DirectoryRecordLayout& layout,std::span<const std::byte> data,
             std::wstring_view actual, ScanStats::Group& stats)
  {
    if(m_recordClass || m_fileNames.empty() || m_fileNames.size()>256 ||
       !sameDirectory(actual,m_path)) return;
    while (!data.empty()) {
      const DirectoryRecord record(layout,data);
      if(record.isTruncated()) return;
      auto key=record.fileName();
      if(m_fileNames.contains(key)) {
        if(m_recordPlaces.contains(key)) return;
        keep(std::move(key),record);
        if(m_recordPlaces.size()==m_fileNames.size()){
          m_recordClass=layout.informationClass;
          ++stats.v[ScanStats::primes];
          stats.v[ScanStats::primedFiles]+=m_fileNames.size();
          return;
        }
      }
      const auto n=record.nextEntryOffset();
      if(!n || n>=data.size() || n%sizeof(WCHAR)) return;
      data=data.subspan(n);
    }
  }
  void addFileName(std::wstring fileName)''')
    s=edit(s,'class SourceDirectory\n', '#include "../SameDirectory.h"\nclass SourceDirectory\n')
    s=edit(s,'  explicit VirtualEntryReader(const std::vector<VirtualMatch>& matches);',r'''  explicit VirtualEntryReader(const std::vector<VirtualMatch>& matches);
  void prime(const DirectoryQuery& query,std::span<const std::byte> data,ScanStats::Group& stats)
  {
    if(data.empty() || m_sources.empty() || query.isSingleEntry() || m_nextEntry) return;
    WCHAR path[1024];
    const auto length=GetFinalPathNameByHandleW(query.handle,path,1024,FILE_NAME_OPENED|VOLUME_NAME_DOS);
    if(!length || length>=1024) return;
    const auto layout=findDirectoryRecordLayout(query.informationClass).value();
    for (auto& source:m_sources) source.prime(layout,data,{path,length},stats);
  }''')
    s=edit(s,'''        m_regular->fill(query, source.handleOr(query.handle), output);''','''        m_regular->fill(query, source.handleOr(query.handle), output);
    if (g && g!=&ScanStats::result.group[5] && status==STATUS_SUCCESS &&
        !m_regular->remainder.empty() && (!m_pattern || *m_pattern==L"*")){
      m_virtual.prime(query,m_regular->remainder,*g);
    }''')
    return resolved(s) if mode==2 else s


def tracked(s,rel):
    """Carry the existing resolved directory name alongside the virtual name."""
    if rel.endswith('/handle_tracker.h'):
        s=edit(s,'  HandleTracker() {','''  struct Tracked {
    info_type virtualPath;
    std::wstring source;
  };
  HandleTracker() {''')
        s=edit(s,'info_type lookup(handle_type handle) const',
               'info_type lookup(handle_type handle, std::wstring* source=nullptr) const')
        s=edit(s,'    return info ? *info : info_type();','''    if(info && source) *source=info->source;
    return info ? info->virtualPath : info_type();''')
        s=edit(s,'void insert(handle_type handle, info_type info)',
               'void insert(handle_type handle, info_type info, std::wstring source={})')
        s=edit(s,'std::make_shared<const info_type>(std::move(info))',
               'std::make_shared<const Tracked>(Tracked{std::move(info),std::move(source)})')
        return edit(s,'HandleRegistry<const info_type> m_paths;', 'HandleRegistry<const Tracked> m_paths;')
    if rel.endswith('/ntdll.cpp'):
        # No new calls into the filesystem. A failed optional copy must never
        # retry an open, alter its status, or keep stale data on fallback.
        for op,opts in [('Open','OpenOptions'),('Create','CreateOptions')]:
            start='NTSTATUS ntdll_mess_Nt'+op+'File('
            a=s.index(start)
            b=s.index(')\n{',a)
            s=s[:b]+', std::wstring& listingSource'+s[b:]
            call='  NTSTATUS res = ntdll_mess_Nt'+op+'File('
            i=s.index(call)
            middle=s[a:i]
            pos=middle.index('    POST_REALCALL',middle.index('adjustedAttributes.get(),'))
            pos=middle.index('\n',pos)
            middle=middle[:pos]+f'''
    if (res==STATUS_SUCCESS && ({opts} & FILE_DIRECTORY_FILE) &&
        redir.redirected && collectingSkyrimDirectories()) {{
      try {{ listingSource.assign(static_cast<LPCWSTR>(redir.path)); }}
      catch (...) {{ listingSource.clear(); }}
    }}'''+middle[pos:]
            if op=='Open':
                j=middle.index('catch (const std::exception&)',pos)
                j=middle.index('{',j)+1
                middle=middle[:j]+'\n    listingSource.clear();'+middle[j:]
            s=s[:a]+middle+s[i:]
            j=s.index(');',s.index(call))
            s=s[:j]+', listingSource'+s[j:]
            s=edit(s,call,'  std::wstring listingSource;\n'+call)
        s=edit(s,'ntdllHandleTracker.insert(*FileHandle, CreateUnicodeString(ObjectAttributes));',
               'ntdllHandleTracker.insert(*FileHandle, CreateUnicodeString(ObjectAttributes),std::move(listingSource));',2)
        return edit(s,'NTSTATUS ntdll_mess_NtOpenFile(', 'bool collectingSkyrimDirectories() noexcept;\nNTSTATUS ntdll_mess_NtOpenFile(')
    raise ValueError('Unknown input')


def resolved(s):
    s=edit(s,'  ScanStats::Group* m_measure{};', '''  ScanStats::Group* m_measure{};
  std::wstring m_sourcePath;''')
    s=edit(s,'const UnicodeString virtualPath = ntdllHandleTracker.lookup(query.handle);\n  if (ScanStats::measuring()) {',
           'const UnicodeString virtualPath = ntdllHandleTracker.lookup(query.handle,&m_sourcePath);\n  if (ScanStats::measuring()) {')
    s=edit(s,'#include "../ScanStats.inl"', '''#include "../ScanStats.inl"
bool collectingSkyrimDirectories() noexcept {return ScanStats::measuring();}''')
    s=edit(s,'  void prime(const DirectoryQuery& query,','  void prime(std::wstring_view actual,const DirectoryQuery& query,')
    a=s.index('    WCHAR path[1024];')
    b=s.index('    const auto layout=',a)
    s=s[:a]+r'''    if(actual.empty()) return;
    std::wstring converted;
    if(actual.starts_with(LR"(\??\)")){
      converted.assign(actual);
      converted[1]=L'\\';
      actual=converted;
    }
'''+s[b:]
    s=edit(s,'source.prime(layout,data,{path,length},stats);','source.prime(layout,data,actual,stats);')
    return edit(s,'m_virtual.prime(query,','m_virtual.prime(m_sourcePath,query,')

