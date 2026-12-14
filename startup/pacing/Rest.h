#pragma once
#include <Windows.h>
namespace startup::pacing {
// Automatic-reset, private high-resolution timer. Leave the global timer
// resolution and the existing frame limiter's clock and deadline alone.
struct Rest {
    HANDLE timer{};
    Rest()=default;
    Rest(const Rest&)=delete;
    Rest& operator=(const Rest&)=delete;
    bool open() noexcept {
        if(!timer)timer=CreateWaitableTimerExW(nullptr,nullptr,CREATE_WAITABLE_TIMER_HIGH_RESOLUTION,
                                             TIMER_MODIFY_STATE|SYNCHRONIZE);
        return timer!=nullptr;
    }
    void close() noexcept {
        if(timer)CloseHandle(timer);
        timer=nullptr;
    }
    bool pause() const noexcept {
        LARGE_INTEGER due{};
        due.QuadPart=-2000; // Relative 200 microseconds. Recheck the deadline after every pause.
        return timer && SetWaitableTimerEx(timer,&due,0,nullptr,nullptr,nullptr,0) &&
               WaitForSingleObject(timer,4)==WAIT_OBJECT_0;
    }
};
} // namespace startup::pacing
