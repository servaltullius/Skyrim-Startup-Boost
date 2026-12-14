// Exercise the release's own worker pool in a separate process. No MO2 instance.
#define NOMINMAX
#include <Windows.h>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdio>
#include <list>
#include <mutex>
#include <numeric>
#include <string>
#include <thread>
#include <vector>
#include <algorithm>

namespace MOShared {
template <class F> std::thread startSafeThread(F&& fn) {
  return std::thread(std::forward<F>(fn));
}
}
#ifdef BASELINE
#include "BaselinePool.h"
#else
#include "EventPool.h"
#endif

struct Job {
  std::mutex m;
  std::condition_variable signal;
  bool ready = false;
  std::atomic_int* seen = nullptr;
  int spins = 0;
  void submit(std::atomic_int* flag, int delay) {
    {
      std::scoped_lock lock(m);
      if (ready) std::terminate();
      seen = flag;
      spins = delay;
      ready = true;
    }
    signal.notify_one();
  }
  void run() {
    std::unique_lock lock(m);
    signal.wait(lock,[&]{return ready;});
    for(int n=0;n<spins;++n) YieldProcessor();
    seen->fetch_add(1);
    ready=false;
  }
};

int main(int argc, char** argv) {
  if (argc!=4) return 1;
  int producers=std::atoi(argv[1]), n=std::atoi(argv[2]), repeat=std::atoi(argv[3]);
  if(n<1 || n>100000 || repeat<1 || repeat>500 || producers<1 || producers>16) return 2;
  env::ThreadPool<Job> pool(4);
  long long total = 0;
  int sizes[] = {10, 8, 2, 6, 12, 1};
  for (int round = 0; round < repeat; ++round) {
    int workers= sizes[round%6];
    pool.setMax(workers);
    std::vector<std::atomic_int> visited(n);
    std::vector<std::jthread> threads;
    const auto start = std::chrono::steady_clock::now();
    for (int i=0;i<producers;++i) {
      threads.emplace_back([&,i] {
        for (int k=i;k<n;k+=producers) {
          pool.request().submit(&visited[k],(k%17)*16);
        }
      });
    }
    threads.clear();
    pool.waitForAll();
    const auto end = std::chrono::steady_clock::now();
    if (std::any_of(visited.begin(),visited.end(),[](auto& s){return s.load()!=1;})) return 3;
    total += n;
    std::printf("%d %d %.4f\n", workers,n,
                std::chrono::duration<double,std::milli>(end-start).count());
    std::fflush(stdout);
  }
  std::printf("verified %lld\n", total);
}
