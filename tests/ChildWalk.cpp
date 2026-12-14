#include "../startup/children/LiveWalk.h"
#include <stdexcept>
#include <cstdio>
#include <memory>
#include <chrono>
#include <random>
using namespace childwalk;
using ID=std::uint32_t;
struct Handle { ID id; ID native_handle() const { return id; } };
struct Node { Handle item; Node* next; };
void require(bool ok) { if (!ok) throw std::runtime_error("wrong answer"); }
__declspec(noinline) bool scan(const Node* n,ID id) {
    while (n) { if (n->item.id==id) return true; n=n->next; }
    return false;
}
int main() {
    Node head{{1},nullptr};
    Order<Node> order;
    order.reserve(60000);
    std::vector<std::unique_ptr<Node>> nodes;
    std::mt19937 rng(45);
    require(order.search(nullptr,3)==Result::changed);
    require(order.search(&head,1)==Result::present);
    for (ID i=2;i<=50000;++i) {
        auto* moved=nodes.emplace_back(std::make_unique<Node>(head)).get();
        head={{i},moved};order.prepend(moved);
        if (i<1000 || i%100==0) {
            require(order.search(&head,i+1)==Result::absent);
            require(order.search(&head,1+rng()%i)==Result::present);
        }
    }
    for (int i=0;i<1000;++i) {
        auto* live=nodes[rng()%nodes.size()].get();
        auto saved=*live;
        live->item.id=UINT32_MAX;
        require(order.search(&head,UINT32_MAX)==Result::present);
        live->item=saved.item;
        Node outside{{100000},live->next};
        live->next=&outside;
        require(order.search(&head,100000)==Result::changed);
        *live=saved;
    }
    for (bool accelerated : {false,true,true,false}) {
        auto t=std::chrono::steady_clock::now();
        for (ID i=0;i<5000;++i) {
            bool miss=accelerated ? order.search(&head,i+60000)==Result::absent : !scan(&head,i+60000);
            require(miss);
        }
        std::printf("%s %.4fs\n",accelerated?"verified":"linked",
            std::chrono::duration<double>(std::chrono::steady_clock::now()-t).count());
    }
    // The next predicted node was unlinked and freed between calls.
    head.next=head.next->next;
    nodes.pop_back();
    require(order.search(&head,49999)==Result::changed);
    std::puts("PASS");
}
