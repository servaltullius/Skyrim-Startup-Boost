// SPDX-License-Identifier: MIT
#pragma once
#include <algorithm>
#include <cstdint>
#include <vector>

// Only value fields are compared across sessions. Omit process addresses,
// use the plugin's ordered keys, and canonicalize unordered texture maps.
namespace startup::groups {
struct Output {
    std::uint64_t value=14695981039346656037ull;
    std::uint64_t second=0x6a09e667f3bcc909ull;
    std::uint64_t records{}, slots{}, links{},members{};
    void add(std::uint64_t x) noexcept {
        value=(value^x)*1099511628211ull;
        second^=x+0x9e3779b97f4a7c15ull+(second<<6)+(second>>2);
    }
    template<class S> void text(const S& s) noexcept {
        add(s.size());
        for(auto c:s)add(static_cast<std::uint64_t>(c));
    }
    template<class Key> void key(const Key& k){
        text(k.modKey);add(k.formID);text(k.subMODL);
    }
    template<class Map> void textures(const Map& m){
        add(m.size());
        if(m.empty())return;
        std::vector<unsigned> order;
        order.reserve(m.size());
        for(const auto& pair:m)order.push_back(pair.first);
        std::sort(order.begin(),order.end());
        for(unsigned k:order){
            add(k);
            for(const auto& path:m.at(k))text(path);
        }
    }
    template<class A> void attributes(const A& a){
        add(a.isWeighted);add(a.isSinglepassMATO);add(a.isFacegen);
        add(a.isBodySlideShapeData);add(a.isIgnored);add(a.isDummyUse);
        add(static_cast<unsigned>(a.recType));textures(a.alternateTextures);
    }
    template<class V> void references(const V& list){
        add(list.size());
        for(const auto& ref:list){
            ++links;
            add(ref.pathIndex);key(ref.use->formKey);
            text(ref.use->element.subModel);attributes(ref.use->attributes);
        }
    }
    template<class Paths,class Sources,class Families>
    void inspect(const Paths& sorted,const Sources& sources,const Families& groups) {
        add(sorted.size());
        for(const auto& path:sorted){
            text(path.native());
            const auto& v=sources.at(path);
            slots+=v.capacity();
            records+=v.size();
            add(v.size());
            for(const auto& use:v){
                key(use.formKey);text(use.element.subModel);attributes(use.attributes);
            }
        }
        add(groups.size());
        for(auto& ptr:groups){
            const auto& family=*ptr;
            add(family.basePaths.size());
            for(const auto& path:family.basePaths)text(path.native());
            add(family.isBaseUnpatched);references(family.unpatchedUses);
            add(family.members.size());
            for(const auto& member:family.members){
                ++members;
                key(member.formKey);attributes(member.attributes);
                add(member.context.isSinglepassMATO);add(member.context.isGrass);
                textures(member.context.alternateTextures);
                add(member.variantNumber);add(member.paths.size());
                for(const auto& path:member.paths)text(path.native());
                references(member.uses);
            }
        }
    }
};
} // namespace startup::groups
