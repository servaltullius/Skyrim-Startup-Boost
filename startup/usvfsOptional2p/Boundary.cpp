// SPDX-License-Identifier: GPL-3.0-or-later
#include "tree_container.h"
#include "redirectiontree.h"
#include <chrono>
#include <iostream>
#include <spdlog/sinks/null_sink.h>

using namespace usvfs;
constexpr size_t MiB = 1 << 20;
using Clock = std::chrono::steady_clock;

std::string path(unsigned i) { return "G:\\TEST\\dir\\" + std::to_string(i) + ".txt"; }
std::string target(unsigned i) { return "G:\\physical\\" + std::string(88, 'x') + std::to_string(i); }

int main(int argc, char** argv)
try {
    auto log = spdlog::null_logger_mt("usvfs");
    const bool writer = argc == 2;
    if ((writer && sizeof(void*) != 8) || (!writer && (sizeof(void*) != 4 || argc != 4)))
        throw std::runtime_error("expected x64 writer or x86 reader");
    const std::string name = writer ? "OptionalBoundary_" + std::to_string(GetCurrentProcessId()) + "_1" : argv[1];
    RedirectionTreeContainer tree(name, 4 * MiB);
    const size_t goal = std::stoul(argv[argc-1]);
    const size_t capacity = goal == 20 ? 64 : 128;
    unsigned count = 0;
    if (writer) {
        const auto start = Clock::now();
        size_t bytes = 0;
        void* ptr;
        std::cout << "{\"mib\":[4";
        for (;;) {
            tree.addFile(path(count), RedirectionDataLocal(target(count)));
            ++count;
            size_t now;
            tree.getBuffer(ptr, now);
            if (now != bytes && now != 4 * MiB) std::cout << "," << now / MiB;
            bytes = now;
            if (bytes > capacity * MiB) throw std::runtime_error("oversized SHM");
            if (bytes >= goal * MiB && count % 512 == 0) {
                shared::SharedMemoryT view(bi::open_only, tree.shmName().c_str());
                size_t used = bytes - view.get_free_memory();
                if (used < goal * MiB) continue;
                auto ms = std::chrono::duration<double, std::milli>(Clock::now()-start).count();
                std::cout << "],\"used\":" << used << ",\"files\":" << count
                          << ",\"ms\":" << ms << ",\"name\":\"" << tree.shmName() << "\"}" << std::endl;
                break;
            }
        }
        // Keep the final block alive until the separate reader has exited.
        if (std::cin.get() != 'Y') throw std::runtime_error("reader failed");
    } else {
        count = std::stoul(argv[2]);
        shared::SharedMemoryT view(bi::open_only, name.c_str());
        if (!count || view.get_size() < goal * MiB || view.get_size() > capacity * MiB) throw std::runtime_error("wrong SHM");
        for (unsigned i = 0; i < count; ++i) {
            auto node = tree->findNode(path(i));
            if (!node || node->data().linkTarget != target(i).c_str())
                throw std::runtime_error("cross-process lookup drift");
        }
        std::cout << "{\"bits\":32,\"capacity\":" << view.get_size() << ",\"lookups\":" << count << "}\n";
    }
    return 0;
} catch (const std::exception& e) {
    std::cerr << e.what() << std::endl;
    return 1;
}
