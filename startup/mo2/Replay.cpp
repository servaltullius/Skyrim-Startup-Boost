// GPL-3.0-or-later. Uses the alpha.9 directory tree in a fresh private namespace.
// No MO2 instance, file redirection or game process is involved.
#if defined(TREE_stock)
#include "stock_tree_container.h"
#else
#include "tree_container.h"
#endif
#include "redirectiontree.h"
#include <chrono>
#include <fstream>
#include <iostream>
#include <spdlog/sinks/null_sink.h>

using namespace usvfs;
using Clock = std::chrono::steady_clock;

struct Record {
    bool directory;
    fs::path target;
    RedirectionDataLocal source;
};

double elapsed(Clock::time_point start)
{
    return std::chrono::duration<double, std::milli>(Clock::now() - start).count();
}

// Store the complete tree, including the exact bytes and flags, outside the timer.
std::size_t walk(const RedirectionTree& node, std::ofstream& out)
{
    std::size_t count = 1;
    unsigned flags = 0;
    for (unsigned mask = 1; mask <= 128; mask *= 2)
        if (node.hasFlag(static_cast<shared::TreeFlags>(mask))) flags |= mask;
    out << node.numNodes() << '\t' << flags << '\t' << node.name() << '\t'
        << node.data().linkTarget.c_str() << '\n';
    for (auto it = node.filesBegin(); it != node.filesEnd(); ++it)
        count += walk(*it->second, out);
    return count;
}

int main(int argc, char** argv)
try {
    if (argc != 4) throw std::runtime_error("expected manifest, initial MiB, tree dump");
    const unsigned mib = std::stoul(argv[2]);
    if (mib != 4 && mib != 256) throw std::runtime_error("unexpected starting size");
    std::ifstream input(argv[1], std::ios::binary);
    if (!input) throw std::runtime_error("missing replay input");
    std::string line;
    std::vector<Record> ops;
    auto log = spdlog::null_logger_mt("usvfs");
    std::locale loc(std::locale(), new fs::detail::utf8_codecvt_facet);
    fs::path::imbue(loc);
    while (std::getline(input, line)) {
        const auto delim = line.find('\t', 2);
        if (line.size() < 5 || line[1] != '\t' || delim == std::string::npos ||
            (line[0] != 'F' && line[0] != 'D'))
            throw std::runtime_error("malformed input");
        ops.push_back({line[0] == 'D', fs::path(line.substr(2,delim-2)),
                       RedirectionDataLocal(line.substr(delim+1))});
    }
    if (!input.eof() || ops.empty()) throw std::runtime_error("incomplete input");
    const std::string name = "TKL_replay_" + std::to_string(GetCurrentProcessId()) +
                             "_" + std::to_string(Clock::now().time_since_epoch().count()) + "_1";
    const auto start = Clock::now();
    RedirectionTreeContainer tree(name, std::size_t(mib) << 20);
    void* addr = nullptr;
    size_t capacity = 0;
    unsigned expansions = 0;
    double resizeOperations = 0;
    tree.getBuffer(addr, capacity);
    if (capacity != (std::size_t(mib) << 20)) throw std::runtime_error("reservation failed");
    for (const auto& op : ops) {
        const auto t = Clock::now();
        if (op.directory)
            tree.addDirectory(op.target, op.source, shared::FLAG_DIRECTORY, false);
        else
            tree.addFile(op.target, op.source, true);
        size_t now;
        tree.getBuffer(addr, now);
        if (now != capacity) {
            resizeOperations += elapsed(t);
            ++expansions;
            capacity = now;
        }
    }
    const auto buildMs = elapsed(start);
    std::ofstream out(argv[3], std::ios::binary);
    out.exceptions(std::ios::failbit | std::ios::badbit);
    const auto unique = walk(*tree.get(), out);
    out.close();
    const auto logged = tree->numNodesRecursive();
    if (logged != 2 * unique - 1) throw std::runtime_error("unexpected upstream counting semantics");
    std::cout << std::fixed << std::setprecision(3)
              << "{\"ops\":" << ops.size() << ",\"mib\":" << mib
              << ",\"unique\":" << unique << ",\"reported\":" << logged
              << ",\"capacity\":" << capacity << ",\"growth\":" << expansions
              << ",\"growth_ops_ms\":" << resizeOperations
              << ",\"build_ms\":" << buildMs << "}\n";
    return 0;
} catch (const std::exception& ex) {
    std::cerr << ex.what() << '\n';
    return 1;
}
