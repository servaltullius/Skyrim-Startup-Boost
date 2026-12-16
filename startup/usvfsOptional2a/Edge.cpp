// SPDX-License-Identifier: GPL-3.0-or-later
#define main replay_entry
#include "../mo2/Replay.cpp"
#undef main
int main()
try {
    auto log = spdlog::null_logger_mt("usvfs");
    std::locale loc(std::locale(), new fs::detail::utf8_codecvt_facet);
    fs::path::imbue(loc);
    RedirectionTreeContainer tree("Edge_" + std::to_string(GetCurrentProcessId()) + "_1", 4 << 20);
    std::string dir = R"(G:\TEST~1\한글\dir)";
    auto check = [&] (const std::string& s) {
        const auto path = fs::path(s);
        const auto& root = *tree.get();
        if (root.originalLookup(path).get() != root.findNode(path).get() ||
            tree->originalLookup(path).get() != tree->findNode(path).get())
            throw std::runtime_error("lookup drift");
    };
    tree.addDirectory(dir, RedirectionDataLocal("folder"), shared::FLAG_DIRECTORY, false);
    tree.addFile(dir+"\\File.txt", RedirectionDataLocal("first"));
    tree.addFile(dir+"\\file.TXT", RedirectionDataLocal("last"));
    if (tree->find(dir+"\\*").size()!=1 ||
        tree->findNode(dir+"\\file.txt")->data().linkTarget!="last")
        throw std::runtime_error("priority or wildcard");
    tree->findNode(dir+"\\file.txt")->removeFromTree();
    if (tree->findNode(dir+"\\file.txt") || !tree->find(dir+"\\*").empty())
        throw std::runtime_error("delete");
    tree.addFile(dir+"\\FILE.txt", RedirectionDataLocal("reinserted"));
    auto fresh = tree->findNode(dir+"\\file.TXT");
    if (!fresh || fresh->data().linkTarget != "reinserted" || tree->find(dir+"\\*").size()!=1)
        throw std::runtime_error("reinsert");
    auto deep=dir;
    for (int i=0;i<120;++i) deep+="\\child";
    tree.addFile(deep, RedirectionDataLocal("written"));
    if (!tree->findNode(deep)) throw std::runtime_error("deep write");
    std::vector<std::future<void>> readers;
    for (int t=0;t<4;++t) readers.push_back(std::async(std::launch::async,[&] {
        for (int j=0;j<500;++j) {
            check(deep);
            check(dir+"\\*");
            check("g:/test~1//한글/./DIR/");
            check("G:/");
            check(R"(\\?\G:\TEST~1\한글\dir)");
        }
    }));
    for (auto& job : readers) job.get();
    std::cout<<"PASS 10000 concurrent lookups, delete, reinsert, write, wildcard, priority\n";
    return 0;
} catch (const std::exception& e) {
    std::cerr<<e.what()<<'\n';
    return 1;
}
