#pragma once
#include <algorithm>
#include <atomic>
#include <cstdint>
#include <condition_variable>
#include <deque>
#include <future>
#include <functional>
#include <memory>
#include <mutex>
#include <thread>
#include <stdexcept>
#include <tuple>
#include <utility>
#include <vector>

// A local two-level executor for parsers whose root jobs wait for their children.
// Nothing here reads files or interacts with engine data. Submission and consumption
// stay at the original call sites. Both queues drain before the session is released.
namespace startup::jobs {
struct Session;
enum class Role { sender, parent, leaf };
struct Context { Session* session{}; Role role{}; };
inline thread_local Context current{};

struct Guard {
    Context was;
    Guard(Session* job,Role role) noexcept:was(current) { current={job,role}; }
    Guard(const Guard&)=delete;
    Guard& operator=(const Guard&)=delete;
    ~Guard() { current=was; }
};

class Queue {
    std::mutex gate;
    std::condition_variable ready;
    std::deque<std::packaged_task<void()>> tasks;
    std::vector<std::thread> threads;
    bool closed{};
    void drain() noexcept {
        { std::lock_guard hold(gate); closed=true; }
        ready.notify_all();
        for(auto& thread:threads) if(thread.joinable())thread.join();
    }
    void loop(Session* owner,Role role) {
        Guard context(owner,role);
        while(true) {
            std::packaged_task<void()> next;
            {
                std::unique_lock guard(gate);
                ready.wait(guard,[&]{ return closed || !tasks.empty(); });
                if(tasks.empty())return;
                next=std::move(tasks.front());
                tasks.pop_front();
            }
            next();
        }
    }
public:
    std::atomic_size_t sent{};
    Queue(Session* owner,Role role,std::size_t n) {
        if (!n) throw std::invalid_argument("empty worker queue");
        try {
            threads.reserve(n);
            for(std::size_t i=0;i<n;++i) threads.emplace_back(&Queue::loop,this,owner,role);
        } catch(...) { drain(); throw; }
    }
    Queue(const Queue&)=delete;
    Queue& operator=(const Queue&)=delete;
    ~Queue(){ drain(); }
    auto size() const noexcept { return threads.size(); }
    template<class F,class...Args>
    auto submit(F&& f,Args&&...args) {
        auto invoke=[fn=std::forward<F>(f),input=std::make_tuple(std::forward<Args>(args)...)]() mutable {
            return std::apply(std::move(fn),std::move(input));
        };
        using Result=decltype(invoke());
        std::packaged_task<Result()> job(std::move(invoke));
        auto result=job.get_future();
        {
            std::lock_guard hold(gate);
            if (closed)throw std::logic_error("closed worker queue");
            tasks.emplace_back([job=std::move(job)]()mutable{job();});
            ++sent;
        }
        ready.notify_one();
        return result;
    }
};

struct Counts { unsigned parents,leaves; };
inline Counts plan(unsigned cpus=std::thread::hardware_concurrency()) {
    const auto total=std::clamp(cpus,2u,24u);
    const auto parents=std::max(1u,total/4);
    return {parents,total-parents};
}
struct Session {
    // Reverse destruction order matters. Parents can still enqueue leaves while draining.
    Queue leaves;
    Queue parents;
    Guard here;
    explicit Session(Counts p=plan()):
        leaves(this,Role::leaf,p.leaves),parents(this,Role::parent,p.parents),here(this,Role::sender){}
};

template<bool root,class F,class...Args>
auto submit(F&& f,Args&&...args) {
    auto [team,role]=current;
    if(!team || role==Role::leaf || (root && role!=Role::sender))
        return std::async(std::launch::async,std::forward<F>(f),std::forward<Args>(args)...);
    auto& q=root?team->parents:team->leaves;
    return q.submit(std::forward<F>(f),std::forward<Args>(args)...);
}
} // namespace startup::jobs
