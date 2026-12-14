// Compiled after the unchanged digest function used for the earlier read-only hash test.
namespace startup::ahead {
std::string Reader::calculate(std::string_view path){
    if(limit.stop.load() || limit.count.fetch_add(1)>=100000 || path.size()>256 ||
       std::filesystem::path(path).is_absolute())throw std::runtime_error("limit");
    ::startup::assets::Info sample{};
    if(!::startup::assets::digest(std::string(path),sample,scratch) ||
       limit.bytes.fetch_add(sample.size)+sample.size>(4ULL<<30))throw std::runtime_error("read");
    return std::move(sample.hash);
}
}
