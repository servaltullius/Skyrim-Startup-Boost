// SPDX-License-Identifier: GPL-3.0-or-later
// Share the exact input and tree setup of the earlier insertion benchmark.
#define main insertion_replay_main
#include "../mo2/Replay.cpp"
#undef main
#include <random>

template <typename Tree>
void check(Tree& root, const fs::path& path)
{
    if (root.originalLookup(path).get() != root.findNode(path).get())
        throw std::runtime_error("Different target on lookup");
}

template <bool changed, class Tree>
void timePass(Tree& root, const std::vector<fs::path>& queries, const char* kind)
{
    size_t hits = 0;
    const auto t = Clock::now();
    for (const auto& path : queries) {
        auto target = changed ? root.findNode(path) : root.originalLookup(path);
        if (target) ++hits;
    }
    const auto ms = elapsed(t);
    std::cout << kind << " " << (changed?"views":"reference") << " "
              << queries.size() << " " << hits << " " << ms << "\n";
}

int main(int argc, char** argv)
try {
    if (argc != 2) throw std::runtime_error("expected manifest");
    auto log = spdlog::null_logger_mt("usvfs");
    std::locale loc(std::locale(), new fs::detail::utf8_codecvt_facet);
    fs::path::imbue(loc);
    const auto name = "TKL_lookup_" + std::to_string(GetCurrentProcessId()) + "_" +
                      std::to_string(Clock::now().time_since_epoch().count()) + "_1";
    RedirectionTreeContainer tree(name, std::size_t(256)<<20);
    std::ifstream input(argv[1], std::ios::binary);
    if (!input) throw std::runtime_error("missing input");
    std::string line;
    std::vector<fs::path> queries;
    size_t n=0;
    while (std::getline(input, line)) {
        const auto tab=line.find('\t',2);
        if (tab==std::string::npos || line.size()<5 || line[1]!='\t')
            throw std::runtime_error("bad manifest");
        const auto path=line.substr(2,tab-2);
        const auto target=fs::path(path);
        const auto src=RedirectionDataLocal(line.substr(tab+1));
        if (line.front()=='D')
            tree.addDirectory(target,src,shared::FLAG_DIRECTORY,false);
        else if (line.front()=='F')
            tree.addFile(target,src,true);
        else throw std::runtime_error("bad operation");
        queries.push_back(target);
        if ((++n%4)==0) queries.emplace_back(path+".unknown-test-file");
        if (n%8==0) {
            std::string alt=path;
            std::replace(alt.begin(),alt.end(),'\\','/');
            // Exercise equivalent drive-letter case and dot components without
            // changing the volume or damaging a UNC / relative root.
            if (alt.size()>=3 && alt[1]==':' && alt[2]=='/') {
                if (alt[0]>='A' && alt[0]<='Z') alt[0]+='a'-'A';
                else if (alt[0]>='a' && alt[0]<='z') alt[0]-='a'-'A';
                alt.insert(3,"./");
            }
            queries.emplace_back(alt);
        }
    }
    if (!input.eof() || n==0) throw std::runtime_error("incomplete input");
    // The reference to the root is only valid while the segment doesn't grow.
    void* buffer;
    size_t size;
    tree.getBuffer(buffer,size);
    if (size!=(std::size_t(256)<<20)) throw std::runtime_error("unexpected growth");
    auto& root=*tree.get();
    const auto& fixed=root;
    for (auto s: {R"(G:\)", R"(g:)", R"(G:/Stock Game/Data)", R"(G:\Stock Game//./data\\)",
                  R"(\\server\share\folder)", R"(\relative)", R"(data\skse\file.ini)",
                  R"(G:relative)", R"(.\data\path)", R"(G:\Stock Game\data\..)",
                  R"(\\?\G:\Stock Game\Data)", R"(Z:\does-not-exist)", R"(G:/Stock Game/data/한글/파일)"}) {
        check(root,fs::path(s));
        check(fixed,fs::path(s));
    }
    std::mt19937 rng(1245);
    std::shuffle(queries.begin(),queries.end(),rng);
    for (const auto& q:queries) {
        check(root,q);
        check(fixed,q);
    }
    std::cout << std::fixed << std::setprecision(3);
    for (int i=0;i<4;++i) {
        if (i==0 || i==3) {
            timePass<false>(root,queries,"mutable");
            timePass<true>(root,queries,"mutable");
            timePass<true>(fixed,queries,"const");
            timePass<false>(fixed,queries,"const");
        } else {
            timePass<false>(fixed,queries,"const");
            timePass<true>(fixed,queries,"const");
            timePass<true>(root,queries,"mutable");
            timePass<false>(root,queries,"mutable");
        }
    }
    return 0;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
