# Render only a private build input. No edits to CommonLib or the standard static library.
[CmdletBinding()]
param(
  [Parameter(Mandatory)][string]$CommonLibRoot,
  [Parameter(Mandatory)][string]$Output,
  [switch]$SimulateFailure
)
$ErrorActionPreference='Stop'
$cpp=Join-Path $CommonLibRoot 'src\SKSE\Trampoline.cpp'
$header=Join-Path $CommonLibRoot 'include\SKSE\Trampoline.h'
if ((Get-FileHash -LiteralPath $cpp).Hash -ne '2A9F0EDB48BEE16D863127B0282B514382B1089ACEA53E0E1E7B4F522394637F' -or
    (Get-FileHash -LiteralPath $header).Hash -ne 'CB7CB96E26AC4B3974A01E9BA4CF14DF58939DB9B0E42B38624CE0987E54E97D') {
  throw 'Review the current CommonLib trampoline layout and error handling first.'
}
$body=[IO.File]::ReadAllText($cpp)
$point='stl::report_and_fail("failed to create trampoline"sv);'
if ($body.Split([string[]]@($point),[StringSplitOptions]::None).Count -ne 2) { throw 'Unexpected allocation error handling.' }
# Restrict the optional error return to the exact object being initialized on
# this thread. Every other error and all existing library checks are unchanged.
$body=$body.Replace($point,'if (startup::bridge::request == this) return;'+"`n`t`t`t"+$point)
if ($SimulateFailure) {
  if ((Split-Path $Output -Leaf) -cne 'OptionalFailureTest.cpp') {throw 'Only the standalone test may simulate failure.'}
  $expr='auto mem = do_create(a_size, reinterpret_cast<std::uintptr_t>(a_module));'
  if (!$body.Contains($expr)) {throw 'Unexpected allocation request.'}
  $body=$body.Replace($expr,'void* mem = nullptr;')
}
# This integration is active only for the verified startup clients. Keep the
# library's type, range, safety, and write checks on both routes. All other
# clients still use the unmodified allocation logic.
$start=$body.IndexOf('void Trampoline::write_5branch(', [StringComparison]::Ordinal)
$next=$body.IndexOf('void Trampoline::write_6branch(', [StringComparison]::Ordinal)
if ($start -lt 0 -or $next -le $start) { throw 'CommonLib method changed.' }
$method=$body.Substring($start,$next-$start)
$key='TrampolineAssembly* mem = nullptr;'
$old='if (const auto it = _5branches.find(a_dst); it != _5branches.end())'
$target='reinterpret_cast<const std::byte*>(mem) -'
$tail='mem->jmp = '
foreach($needle in $key,$old,$target,$tail) {
  if ($method.Split([string[]]@($needle),[StringSplitOptions]::None).Count -ne 2) { throw 'CommonLib integration changed.' }
}
$method=$method.Replace($key,'const bool local = startup::bridge::LocalRoute::matches(this,a_src,a_dst);'+"`n`t`t"+$key)
$method=$method.Replace($old,'if (local) {'+"`n`t`t`t"+'// No additional storage needed for this registered destination.'+"`n`t`t"+'} else '+$old)
$method=$method.Replace($target,'(local ? reinterpret_cast<const std::byte*>(a_dst) : reinterpret_cast<const std::byte*>(mem)) -')
$method=$method.Replace($tail,'if(local) return;'+"`n`t`t"+$tail)
$body=$body.Substring(0,$start)+$method+$body.Substring($next)
$intro=@'
#include "SKSE/Impl/PCH.h"
#include "OptionalStorage.h"
namespace startup::bridge {
    static thread_local SKSE::Trampoline* request{};
}
'@
$end=@'
namespace startup::bridge {
    bool supportsLocalRoute(const LocalRoute& route) noexcept { return route.ready(); }
    bool reserve(SKSE::Trampoline& bridge, std::uintptr_t anchor) {
        if (!anchor || request || !bridge.empty()) return false;
        struct Scope {
            explicit Scope(SKSE::Trampoline& value) { request=&value; }
            ~Scope() { request=nullptr; }
        } scope(bridge);
        bridge.create(block,reinterpret_cast<void*>(anchor));
        return bridge.capacity()==block && !bridge.allocated_size();
    }
}
'@
[IO.File]::WriteAllText($ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Output),$intro+"`n"+$body+"`n"+$end+"`n",[Text.UTF8Encoding]::new($false))
