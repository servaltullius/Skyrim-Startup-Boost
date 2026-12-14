// Each comparison is bound to one build, game version, active order and
// immutable input contents. This file is included inside startup::records.
struct Assurance {
    using Time=std::chrono::steady_clock;
    const receipt::Book& last=receipt::previous();
    receipt::Book current;
    std::vector<receipt::File> files;
    unsigned mode{},due{},changed{},shifts{},paid{},large{},savedCells{},newCells{},matched{},live{};
    std::uint64_t prep{},lookup{},audited{},largeTime{},hashUs{},volume{};
    bool sane{},full{};

    static std::uint64_t us(Time::time_point t) noexcept {
        return std::chrono::duration_cast<std::chrono::microseconds>(Time::now()-t).count();
    }

    // File handles and runtime identity are still checked by indexFile.
    template<class Handler>
    void open(Handler& handler,Collection* inputs,bool& fast,unsigned runVersion) noexcept {
        const auto t=Time::now();
        mode=receipt::flags();
        try {
            if(inputs) {
                hashUs=inputs->hashUs;
                receipt::Fields manifest;
                manifest.text(RECEIPT_BUILD);
                manifest.number(runVersion);
                auto append=[&](auto* file){
                    if(!file||files.size()>=receipt::maxFiles){manifest.ok=false;return;}
                    std::string_view filename=file->GetFilename();
                    const auto name=key(filename);
                    auto it=inputs->files.find(name);
                    if(name.empty()||it==inputs->files.end()){manifest.ok=false;return;}
                    const auto& e=it->second;
                    manifest.text(filename);
                    manifest.number(e.identity.info.nFileSizeLow);
                    manifest.digest(e.contents);
                    volume+=e.identity.info.nFileSizeLow;
                    files.push_back({e.identity.info.nFileSizeLow,static_cast<unsigned>(e.cells.list.size())});
                };
                manifest.number(handler.GetLoadedModCount());
                for(unsigned i=0;i<handler.GetLoadedModCount();++i)append(handler.GetLoadedMods()[i]);
                manifest.number(handler.GetLoadedLightModCount());
                for(unsigned i=0;i<handler.GetLoadedLightModCount();++i)append(handler.GetLoadedLightMods()[i]);
                current.inputs=manifest.finish();
                sane=receipt::valid(current.inputs)&&!files.empty();
                matched=sane&&last.usable(current.inputs);
            }
        }catch(...){sane=false;matched=0;}
        // Explicit validation, missing or changed evidence, expired history
        // and hash failures all use the unabridged reference implementation.
        full=!fast || mode==1 || (mode==2&&!matched);
        if(full)fast=false;
        current.age=full?0:last.age+1;
        prep=us(t);
    }
    template<class File>
    static receipt::Digest provisional(const CellIndex& ix,File& file,unsigned pos) {
        receipt::Fields fields;
        fields.number(pos);
        fields.text(file.GetFilename());
        fields.number(static_cast<U32>(ix.list.size()));
        for(const auto& cell:ix.list) {
            fields.number(cell.rawID);
            fields.number(file.GetRuntimeFormID(cell.rawID));
            fields.number(cell.found);
            fields.text(cell.edid);
        }
        return fields.finish();
    }
    template<class File>
    bool use(File& file,const CellIndex& ix,unsigned pos,bool eligible,bool fast,unsigned errors) noexcept {
        const auto t=Time::now();
        if(!eligible || errors || pos==0){sane=false;return false;}
        const bool original=pos%receipt::group==1;
        if(sane && (pos>files.size() || files[pos-1].bytes!=file.filesize ||
                    files[pos-1].items!=ix.list.size()))sane=false;
        if(!sane)return false;
        if(pos==due){
            ++paid;
            newCells+=static_cast<unsigned>(ix.list.size());
            due=0;
            return false;
        }
        if(!original)return fast;
        if(file.filesize<receipt::costly)return false;
        ++large;
        receipt::Digest signature{};
        try {signature=provisional(ix,file,pos);}catch(...){}
        lookup+=us(t);
        if(!receipt::valid(signature)){sane=false;return false;}
        current.samples[(pos-1)/receipt::group]=signature;
        if(full||!matched)return false;
        if(!last.known(pos,signature)){++changed;sane=false;return false;}
        if(!fast||mode!=2)return false;
        unsigned next=receipt::alternative(files,pos);
        if(!next || due)return false;
        ++shifts;
        savedCells+=static_cast<unsigned>(ix.list.size());
        due=next;
        return true;
    }
    void inspected(unsigned pos,std::uint64_t elapsed) noexcept {
        ++live;
        audited+=elapsed;
        if(pos&&pos<=files.size()&&files[pos-1].bytes>=receipt::costly)largeTime+=elapsed;
    }
    void seal(unsigned opened,unsigned errors,unsigned ok,unsigned compared,unsigned hits,
              unsigned checked,std::uint64_t seq,std::uint64_t map) noexcept {
        const bool checkable=sane && (full||matched) && !due && paid==shifts &&
            !errors && opened==files.size() && ok==opened && compared==hits &&
            live==checked && checked==(full?opened:(opened+receipt::group-1)/receipt::group);
        const bool differs=checkable&&!full&&(seq!=last.sequence||map!=last.map);
        current.sequence=seq;
        current.map=map;
        bool published=false;
        try {
            if(checkable && !differs) {
                auto note=current.encode();
                if(!note.empty()){
                    SKSE::log::info("CellReceipt1 {}",note);
                    published=true;
                }
            }
            SKSE::log::info("CellProof1 pid={} mode={} full={} matching={} published={} age={} entries={} bound_bytes={} large={} reuse={} extra={} saved_cells={} fresh_cells={} changed={} mismatch={} read_us={} prepare_us={} candidate_us={} inspected_us={} heavy_us={}",
                ::GetCurrentProcessId(),mode,unsigned(full),matched,unsigned(published),current.age,files.size(),volume,large,shifts,paid,savedCells,newCells,changed,unsigned(differs),hashUs,prep,lookup,audited,largeTime);
        }catch(...) {}
    }
};
