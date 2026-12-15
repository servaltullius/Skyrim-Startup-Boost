#pragma once
namespace startup::suite::OverlapStudy {
    void prepare();
    void post();
    void rootEnd() noexcept;
    void input();
    void source() noexcept;
    void finish();
}
