// Exercise concurrent reads, teardown and snapshot collection.
void handoff() {
    auto old=std::make_unique<Legacy>();
    auto table=std::make_unique<Table>(*old,Mode::audit);
    auto& c=*table;
    c.startup(true);
    for(unsigned i=0;i<4096;++i)c.publish(i,&objects[i],noop);
    NEED(c.find(1)==&objects[1]);
    auto initial=c.snapshot();
    NEED(initial.single==1 && initial.singleHits==1);
    std::array<std::thread,8> readers;
    std::barrier barrier{9};
    std::atomic<unsigned> ready{};
    for(auto& th:readers) th=std::thread([&]{
        barrier.arrive_and_wait();
        for(unsigned j=0;j<60000;++j) {
            unsigned id=j%4096;
            NEED(c.find(id)==&objects[id]);
            if(j==1000)ready.fetch_add(1);
        }
    });
    barrier.arrive_and_wait();
    while(ready.load()!=8)std::this_thread::yield();
    c.startup(false);
    const auto atSwitch=c.snapshot();
    for(auto& th:readers) th.join();
    auto result=c.snapshot();
    NEED(result.reads==480001 && result.hits==result.reads && result.compared==result.reads+4096);
    NEED(atSwitch.single==result.single && result.singleHits==result.single && !result.different);
    std::printf("handoff %llu %llu %llu\n",result.reads,result.single,result.different);
}
