"""Run the same ordered parser on the transient, complete directory listings."""
from client import HERE,SRC,OUT,make as base,once,write
import argparse


def parser_from(source):
    start=source.index('std::optional<ReplacementAnimationFile> ParseReplacementAnimationVariants(std::string_view')
    end=source.index('std::vector<ReplacementAnimationFile> ParseAnimationsInDirectory(',start)
    part=source[start:end]
    start=source.index('std::vector<ReplacementAnimationFile> ParseOriginalAnimations(const std::filesystem::directory_entry& a_directory',end)
    stop=source.index('bool IsPathValid(std::filesystem::path a_path)',start)
    part+=source[start:stop]
    param='const ::startup::stream::Index& index,'
    for old,new in [
        ('ParseReplacementAnimationVariants(std::string_view','StreamVariants('+param+'std::string_view'),
        ('ParseReplacementAnimationVariants(fileEntry.path().string())','StreamVariants(index,fileEntry.path().string())'),
        ('ParseOriginalAnimations(const std::filesystem::directory_entry& a_directory','StreamAnimations('+param+'const std::filesystem::path& a_directory'),
        ('ParseOriginalAnimations(fileEntry, a_bIsLegacy)','StreamAnimations(index,fileEntry.path(),a_bIsLegacy)'),
        ('std::filesystem::recursive_directory_iterator(a_directory)','index.range(a_directory,true)'),
        ('std::filesystem::directory_iterator(a_fullVariantsPath)','index.range(std::filesystem::path(a_fullVariantsPath))'),
    ]:part=once(part,old,new)
    for old,new,n in [
        ('std::filesystem::directory_iterator(a_directory)','index.range(a_directory)',2),
        ('if(::startup::ahead::Reader::current)::startup::ahead::examine(fileEntry);','::startup::ahead::examineStream();',4),
        ('Utils::IsDirectory(fileEntry)','fileEntry.is_directory()',1),
        ('Utils::IsRegularFile(fileEntry)','fileEntry.is_regular_file()',3),
    ]:
        if part.count(old)!=n:raise ValueError(old)
        part=part.replace(old,new)
    if 'directory_iterator' in part or 'ParseOriginalAnimations' in part:raise ValueError('traversal')
    return once(source,source[stop:stop+52],part+source[stop:stop+52])


def update(source):
    s=once(source,'#include "../../../startup/stream/DirectoryTable.h"','#include "../../../startup/stream/Iterator.h"')
    s=parser_from(s)
    decl='std::vector<ReplacementAnimationFile> ParseOriginalAnimations(const std::filesystem::directory_entry&,bool);'
    s=once(s,decl,decl+'''
std::vector<ReplacementAnimationFile> StreamAnimations(const ::startup::stream::Index&,const std::filesystem::path&,bool);''')
    s=once(s,'struct Request {','''inline void examineStream(){
    auto* read=Reader::current;
    if(!read || read->limit.stop.load() || read->limit.entries.fetch_add(1)>=400000)
        throw std::runtime_error("stream limit");
}
struct Request {''')
    s=once(s,'    std::optional<Files> files;','    std::optional<Files> files;\n    fs::path raw;')
    s=once(s,'    Limit limit;','''    Limit limit;
    std::unique_ptr<::startup::stream::Table> listings;
    std::unique_ptr<::startup::stream::Index> index;
    long long gatherTime{};''')
    key='        std::vector<Request> requests;'
    loop=s.index(key)+len(key)
    stop=s.index('        total=static_cast<unsigned>(requests.size());',loop)
    collect=s[loop:stop]
    fast=once(collect,'fs::directory_iterator(root)','index->range(root.path())')
    fast=once(fast,'fs::directory_iterator(mod)','index->range(mod.path())')
    fast=once(fast,'examine(mod);','examineStream();')
    fast=once(fast,'examine(sub);','examineStream();')
    fast=once(fast,'requests.push_back({sub,legacy,std::nullopt});',
              'requests.push_back({Entry{},legacy,std::nullopt,sub.path()});')
    s=s[:loop]+'\n        if(index)'+fast+'        else'+collect+'        gatherTime=ms(start);\n'+s[stop:]
    key='request.files=Parsing::ParseOriginalAnimations(request.entry,request.legacy);'
    s=once(s,key,'if(index)request.files=Parsing::StreamAnimations(*index,request.raw,request.legacy);\n                    else '+key)
    s=once(s,'try_emplace(r.entry.path().native(),','try_emplace((index?r.raw:r.entry.path()).native(),')
    s=once(s,'        duration=ms(start);','''        duration=ms(start);
        if(index){
            logger::info("OARS4 pid={} lists={} gather={} elapsed={} requests={} failures={}",
                ::GetCurrentProcessId(),listings->contents.size(),gatherTime,duration,total,failed);
            index.reset();
            listings.reset();
        }''')
    discovery=(HERE/'Discovery.inl').read_text(encoding='utf8')
    discovery=once(discovery,'s.observed=true;',r'''s.observed=true;
            b->listings=std::move(table);
            b->index=std::make_unique<::startup::stream::Index>(*b->listings,fs::path(L"data\\meshes"));''')
    s=once(s,'#include "../../../startup/stream/Discovery.inl"',discovery)
    return s


def make():
    files=base()
    s=files.pop(SRC/'ParsingStream.cpp')
    files[SRC/'ParsingIndexed.cpp']=update(s)
    graph=files.pop(OUT/'Stream.ninja').replace('ParsingStream.cpp','ParsingIndexed.cpp')
    for ext in ('dll','lib','pdb'):
        graph=graph.replace('OpenAnimationReplacerStream.'+ext,'OpenAnimationReplacerIndexed.'+ext)
    files[OUT/'Indexed.ninja']=graph
    return files


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--verify',action='store_true')
    if not parser.parse_args().verify:
        parser.error('Trial 53 had one incompatible directory. Use checked.py instead.')
    write(make(),True)
