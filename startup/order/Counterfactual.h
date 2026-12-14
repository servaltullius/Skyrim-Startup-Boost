#pragma once
// Private measurement only. Never emits identifying records, never adds keywords.
// Control uses the same input and the real rule order. The opposite order is
// evaluated on a second, independent Item::Data, before the real update.
namespace Startup {
struct PairAudit {
    Ids left, right;
    bool valid{}, prior{};
    unsigned forms{}, badPrefix{}, mismatched{}, leftThenRight{}, rightThenLeft{},
             earlyLeft{}, lateLeft{}, leftChanged{}, rightChanged{}, unexpected{};
    std::uint64_t changedDigest{14695981039346656037ull};

    void select(const KeywordDataVec& rules) {
        for (std::size_t i=0; i<rules.size(); ++i) {
            auto* k=rules[i].keyword;
            const char* id=k ? k->GetFormEditorID() : nullptr;
            if (!id || !*id) continue;
            if (std::strcmp(id,"OCF_FeetTypeHeels_Boots")==0) left.push_back(i);
            if (std::strcmp(id,"HighHeel")==0) right.push_back(i);
        }
        if (left.empty() || right.empty()) return;
        prior=left.front()<right.front();
        const auto& a=prior?left:right;
        const auto& b=prior?right:left;
        valid=(a.back()+1==b.front() && b.back()+1-a.front()==a.size()+b.size());
    }

    void compare(Item::Data& state, const KeywordDataVec& rules, const Ids& matched,
                 std::uint32_t item) {
        if (!valid) return;
        ++forms;
        const auto start=(prior?left:right).front();
        bool gotLeft=false, gotRight=false;
        for (auto i:matched) {
            const auto& r=rules[i];
            if (i<start && !state.PassedFilters(r.keyword,r.filters)) ++badPrefix;
            if (r.keyword==rules[left.front()].keyword) gotLeft=true;
            if (r.keyword==rules[right.front()].keyword) gotRight=true;
        }
        auto copy=state;
        auto test=[&](Item::Data& subject,const Ids& set) {
            unsigned n=0;
            for (auto i:set) {
                auto& r=rules[i];
                n+=subject.PassedFilters(r.keyword,r.filters);
            }
            if(n>1) ++unexpected;
            return n!=0;
        };
        bool l1=test(state,left);
        bool r2=test(state,right);
        bool r1=test(copy,right);
        bool l2=test(copy,left);
        earlyLeft+=l1;
        lateLeft+=l2;
        leftThenRight+=r2;
        rightThenLeft+=r1;
        if ((prior?l1:l2)!=gotLeft || (prior?r2:r1)!=gotRight) ++mismatched;
        if (l1!=l2) ++leftChanged;
        if (r1!=r2) {
            ++rightChanged;
            changedDigest=(changedDigest^item)*1099511628211ull;
        }
    }
    void report() const {
        logger::info("KidOrder1 valid={} prior={} left={} right={} forms={} prefix={} mismatches={} duplicates={} firstLeft={} secondLeft={} firstRight={} secondRight={} deltaLeft={} deltaRight={} digest={}",
            unsigned(valid),unsigned(prior),left.size(),right.size(),forms,badPrefix,mismatched,unexpected,
            earlyLeft,lateLeft,rightThenLeft,leftThenRight,leftChanged,rightChanged,changedDigest);
    }
};
}
