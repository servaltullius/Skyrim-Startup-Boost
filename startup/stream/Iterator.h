// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "DirectoryTable.h"
#include <filesystem>
namespace startup::stream {
namespace fs=std::filesystem;
struct Item {
    fs::path value;
    unsigned attributes{};
    const fs::path& path() const noexcept{return value;}
    bool is_directory() const noexcept{return (attributes&FILE_ATTRIBUTE_DIRECTORY)!=0;}
    bool is_regular_file() const noexcept{
        return !is_directory() && !(attributes&(FILE_ATTRIBUTE_REPARSE_POINT|FILE_ATTRIBUTE_DEVICE));
    }
};
// The same shape as an ordinary directory or recursive range. No lazy file open.
// A missing folder aborts the entire speculative result before anything is used.
struct Index {
    const Table& table;
    const fs::path root;
    Index(const Table& t,fs::path base):table(t),root(std::move(base)){}
    bool collect(std::vector<Item>& result,const fs::path& dir,const std::wstring& key,
                  bool recursive,unsigned depth) const {
        if(depth>64 || dir.native().size()>=MAX_PATH || key.size()>258)return false;
        return table.list(key,[&](std::wstring_view name,unsigned flags){
            if(result.size()>=120000 || (flags&(FILE_ATTRIBUTE_REPARSE_POINT|FILE_ATTRIBUTE_DEVICE)))return false;
            auto child=dir/name;
            if(child.native().size()>256)return false;
            result.push_back({child,flags});
            if(!recursive || !result.back().is_directory())return true;
            auto next=key;
            if(!next.empty())next.push_back(L'\\');
            next.append(name);
            return collect(result,child,next,true,depth+1);
        });
    }
    std::vector<Item> range(const fs::path& dir,bool recursive=false) const{
        std::wstring_view key;
        if(!under(dir.native(),root.native(),key))throw std::runtime_error("excluded path");
        std::vector<Item> result;
        if(!collect(result,dir,std::wstring(key),recursive,0))throw std::runtime_error("absent listing");
        return result;
    }
};
} // namespace startup::stream
