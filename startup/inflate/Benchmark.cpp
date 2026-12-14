// Read a caller-provided list of local plug-in paths from standard input.
// Do not persist inputs, file names, or records. Measure a second pass with byte comparisons.
#include "BlockIndex.h"
#include <chrono>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>

using namespace startup::inflate;
namespace fs=std::filesystem;
using Clock=std::chrono::steady_clock;
using Bytes=startup::records::Bytes;

template<class Visitor>
void visit(const std::vector<fs::path>& list,Visitor&& process) {
    std::vector<unsigned char> v;
    for(const auto& p:list){
        const auto n=fs::file_size(p);
        if(n<42 || n>=512ull<<20 || fs::is_symlink(p))throw std::invalid_argument("invalid file");
        std::ifstream file(p,std::ios::binary);
        v.resize(n);
        if(!file.read(reinterpret_cast<char*>(v.data()),n)||!process(Bytes(v)))
            throw std::runtime_error("bad input");
    }
}

int main(){
    std::vector<fs::path> files;
    std::string line;
    while(std::getline(std::cin,line)){
        if(line.empty()||files.size()>=8192)return 2;
        auto p=fs::path(std::u8string(reinterpret_cast<const char8_t*>(line.data()),line.size()));
        if(!p.is_absolute())return 3;
        files.push_back(std::move(p));
    }
    if(files.empty())return 4;
    auto t0=Clock::now();
    Index index(1536ull<<20);
    visit(files,[&](Bytes b){return index.append(b,[]{return false;});});
    auto t1=Clock::now();
    auto s=index.summary();
    Count count{},sum{},out{},no{};
    std::vector<unsigned char> buffer;
    visit(files,[&](Bytes b){
        startup::records::Totals tot{};
        return startup::records::scan(b,[&](const startup::records::Record& r){
            if(!(r.flags&0x40000)||r.bytes.size()<4)return true;
            const auto n=startup::records::word(r.bytes,0);
            const auto* hit=index.match(r.bytes.subspan(4),n);
            if(!hit){++no;return true;}
            buffer.resize(n);
            std::memcpy(buffer.data(),hit,n);
            sum+=buffer.front()+buffer[n/2]+buffer.back();
            ++count;
            out+=n;
            return true;
        },tot);
    });
    auto t2=Clock::now();
    std::cout<<"files="<<files.size()<<" blocks="<<s.candidates<<" built="<<s.expanded<<" duplicates="<<s.duplicates
             <<" skipped="<<s.ignored<<" bad="<<s.invalid<<" limit="<<s.limited<<" slabs="<<s.slabs
             <<" input="<<s.input<<" output="<<s.output<<" hits="<<count<<" bytes="<<out<<" misses="<<no
             <<" check="<<sum<<" build_ms="<<std::chrono::duration_cast<std::chrono::milliseconds>(t1-t0).count()
             <<" replay_ms="<<std::chrono::duration_cast<std::chrono::milliseconds>(t2-t1).count()<<"\n";
    return count!=s.expanded+s.duplicates||no!=s.ignored+s.invalid+s.limited;
}
