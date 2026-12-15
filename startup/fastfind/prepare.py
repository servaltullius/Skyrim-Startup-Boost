"""Prepare a private 128b FastFind source tree, or check its built x64 API."""
import argparse
import hashlib
from pathlib import Path
import shutil

HERE = Path(__file__).resolve().parent
LOCAL = HERE.parents[1] / ".local"
DLL = Path("src/usvfs_dll")
HOOKLIB = Path("src/thooklib")
PINS = {
    "Cost.h": "234E8CBB0EC2138329772C423305154795563D604B9463FF8A783C1801F75387",
    "Report.inl": "AA7F9C213B2AA2A4A10EC9D0EE3815B523961E65E29695E60361B45E743D1E2C",
    "usvfs.cpp": "2D6AEB49DE8C3B1742F4B7B82247F4BD55D7DC747503557D8C44957DD7E8E891",
    "Start.inl": "D92740096762B4A87BAA797EB84E4F4E05D5114DF909B4DFE901A80FA023B10C",
    "hooks/directory_scan.cpp": "0D37EE0FFA4B602B5A6A9A174DB7B5DC7AC0834B3B29B52FEEF2316C56A4F1CE",
    "hooks/kernel32.cpp": "9AC44F4DC40498FE2E17F4E0FF7E99AD815B00CE0517590F5AD51678707177AE",
    "hooks/kernel32.h": "89FE1CF7F1DCE6ED72139E0FD47980D8671003F34205EE6420390F331E3B20AF",
    "hookmanager.cpp": "68C5E1665C7EFD22C764EF418052CC92ACE4B9C17A0772A0AF0918DEE9BFA268",
    "startup.def": "4C69B492CF9F0FBC7EE67A8BBF69EA0BE4FD5628A97C19AE8ED66563FC4DDA0D",
    "Guard.h": "F8E7ED5EE8C7832C112972A788BCD26CE6D774144993099756CF79F493370ABF",
    "hooklib.h": "EC3A5206D562FE6759CBC65E2BEC3A55564E6CC763372B9D77BCA9FEAA33C7A9",
    "hooklib.cpp": "919E991A5FF5DD779A2F765BD8DE9CEB8A867510F88D6608A956B48BC1277484",
    "ttrampolinepool.h": "1793A6BE1C32C1E41E92464D55D910DF85206B8126D83101998AB312E5377F2A",
    "ttrampolinepool.cpp": "3B3E860EE8335CB057D9BC27156E9C186714153E7850D7CC0B138F2A0785C2E9",
    "udis86wrapper.cpp": "3B8C19B27FC8139DEA0D3310C8C90945BECA57B0C5BCC4B6C9E28F0CD8A84DCE",
}


def edit(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"expected one occurrence of {old!r}")
    return text.replace(old, new)


def pool_header(text):
    text = edit(text, "#include <mutex>", "#include <atomic>\n#include <mutex>")
    text = edit(text, "  bool m_FullBlock{false};", """  std::atomic_bool m_FullBlock{false};
  std::atomic<uint64_t> m_ActiveBarrierCalls{0};""")
    text = edit(text, "  void setBlock(bool block);", """  void setBlock(bool block);
  uint64_t activeExternalHookCalls() const noexcept;""")
    for signature in ("LPVOID returnAddress", "size_t preambleSize,\n                         size_t* rerouteOffset"):
        prefix = "LPVOID storeTrampoline(LPVOID reroute, LPVOID original, " + signature
        text = edit(text, prefix + ");", prefix + ", bool direct = false);")
    return text


def pool(text):
    text = edit(text, "void TrampolinePool::forceUnlockBarrier()", """uint64_t TrampolinePool::activeExternalHookCalls() const noexcept
{
  // ExitProcess and NtTerminateProcess may themselves be inside a hook.
  uint64_t self = 0;
  if (auto* guards = m_ThreadGuards.get()) {
    for (const auto& guard : *guards)
      if (guard.second) ++self;
  }
  const auto total = m_ActiveBarrierCalls.load(std::memory_order_seq_cst);
  return total > self ? total - self : 0;
}

void TrampolinePool::forceUnlockBarrier()""")
    text = edit(text, """    for (auto funcId : *m_ThreadGuards) {
      (*m_ThreadGuards)[funcId.first] = nullptr;
    }""", """    uint64_t cleared = 0;
    for (auto& guard : *m_ThreadGuards) {
      if (guard.second) {
        guard.second = nullptr;
        ++cleared;
      }
    }
    if (cleared)
      m_ActiveBarrierCalls.fetch_sub(cleared, std::memory_order_acq_rel);""")
    text = edit(text, """    (*m_ThreadGuards)[func] = reinterpret_cast<LPVOID>(1);
    return &(*m_ThreadGuards)[func];""", """    auto& slot = (*m_ThreadGuards)[func];
    // Publish admission before the final block check. If teardown raced the
    // initial check, either it sees this reservation or we skip the hook.
    m_ActiveBarrierCalls.fetch_add(1, std::memory_order_seq_cst);
    if (m_FullBlock.load()) {
      m_ActiveBarrierCalls.fetch_sub(1, std::memory_order_acq_rel);
      return nullptr;
    }
    slot = reinterpret_cast<LPVOID>(1);
    return &slot;""")
    text = edit(text, """  LPVOID res              = (*m_ThreadGuards)[func];
  (*m_ThreadGuards)[func] = nullptr;""", """  LPVOID res = iter->second;
  if (res) {
    iter->second = nullptr;
    m_ActiveBarrierCalls.fetch_sub(1, std::memory_order_acq_rel);
  }""")
    # Both overloads retry on a full trampoline page. Propagate direct on retry.
    for signature, args in (("LPVOID returnAddress", "returnAddress"),
                            ("size_t preambleSize, size_t* rerouteOffset", "preambleSize, rerouteOffset")):
        prefix = "LPVOID TrampolinePool::storeTrampoline(LPVOID reroute, LPVOID original,\n"
        prefix += " " * 39 + signature
        text = edit(text, prefix + ")", prefix + ", bool direct)")
        retry = "return storeTrampoline(reroute, original, " + args
        text = edit(text, retry + ");", retry + ", direct);")
    barrier = "  addBarrier(reroute, original, assembler);"
    jump = """  if (direct)
    addAbsoluteJump(assembler, reinterpret_cast<uint64_t>(reroute));
  else"""
    text = edit(text, barrier + "\n#if BOOST_ARCH_X86_64", jump + """ {
    addBarrier(reroute, original, assembler);
#if BOOST_ARCH_X86_64""")
    text = edit(text, "  assembler.jmp(eax);\n#endif\n  size_t codeSize",
                "  assembler.jmp(eax);\n#endif\n  }\n  size_t codeSize")
    return edit(text, barrier + "\n  // insert backup code", jump + """
    addBarrier(reroute, original, assembler);
  // The detour starts after the direct jump, at the saved instructions.
  // insert backup code""")


def disassembler(text):
    # A 64-bit memory operand can have a signed 32-bit RIP displacement.
    return edit(text, "  switch (op->size) {", """  const uint8_t width = (op->type == UD_OP_MEM) ? op->offset : op->size;
  switch (width) {
  case 0:
    return 0;""")


def hook_header(text):
    text = edit(text, "  ERR_RELJUMP  //", "  ERR_PATCH,\n  ERR_RELJUMP  //")
    text = edit(text, "void RemoveHook(HOOKHANDLE handle);", "bool RemoveHook(HOOKHANDLE handle);")
    anchor = "HOOKHANDLE InstallHook(HMODULE module, LPCSTR functionName, LPVOID hookAddress,\n                       HookError* error = nullptr);"
    return edit(text, anchor, anchor + """

// Consumers must handle reentry themselves and use the published original.
HOOKHANDLE InstallDirectHook(HMODULE module, LPCSTR functionName, LPVOID hookAddress,
                             LPVOID* outDetour, HookError* error = nullptr);
HOOKHANDLE InstallDirectHook(LPVOID functionAddress, LPVOID hookAddress,
                             LPVOID* outDetour, HookError* error = nullptr);""")


DIRECT_INSTALL = r'''HOOKHANDLE HookLib::InstallDirectHook(LPVOID functionAddress, LPVOID hookAddress,
                                      LPVOID* outDetour, HookError* error)
{
  if (!functionAddress || !hookAddress || !outDetour) {
    if (error) *error = ERR_INVALIDPARAMETERS;
    return INVALID_HOOK;
  }
  THookInfo info{};
  info.originalFunction = functionAddress;
  info.replacementFunction = hookAddress;
  info.directDetour = outDetour;
  info.type = THookInfo::TYPE_OVERWRITE;
  return applyHook(info, error);
}

HOOKHANDLE HookLib::InstallDirectHook(HMODULE module, LPCSTR functionName, LPVOID hookAddress,
                                      LPVOID* outDetour, HookError* error)
{
  LPVOID address = module && functionName ? MyGetProcAddress(module, functionName) : nullptr;
  // Forwarded exports cannot establish a direct installation in this module.
  MEMORY_BASIC_INFORMATION region{};
  if (!address || !VirtualQuery(address, &region, sizeof(region)) || region.AllocationBase != module)
    address = nullptr;
  return InstallDirectHook(address, hookAddress, outDetour, error);
}

'''


PATCH_WRITERS = r'''// JUMP_SIZE is the disassembly window (13 on x64). E9 rel32 takes five bytes.
constexpr size_t kRel32JumpSize = 1 + sizeof(int32_t);

size_t GetJumpSize(LPBYTE, LPVOID)
{
  return kRel32JumpSize;
}

// All patch kinds share the same current-process freeze. Never take a second
// Toolhelp snapshot while a suspended thread might own the process heap.
class ScopedThreadFreeze
{
  static constexpr size_t kMaxThreads = 512;
  static constexpr size_t kMaxPasses = 8;
  static constexpr DWORD kRights = THREAD_SUSPEND_RESUME | THREAD_GET_CONTEXT |
                                   THREAD_SET_CONTEXT | THREAD_QUERY_LIMITED_INFORMATION;
  using NextThread = LONG (NTAPI*)(HANDLE, HANDLE, ACCESS_MASK, ULONG, ULONG, PHANDLE);
  struct Thread {
    HANDLE handle;
    DWORD id;
    uintptr_t ip;
    bool moved;
  };
  // Save only the original PC, not 512 full CONTEXTs on the loader stack.
  Thread threads[kMaxThreads];
  size_t count{};
  // Even duplicate enumeration handles are closed only after every resume.
  // CloseHandle itself can pass through the NtClose hook.
  HANDLE handles[kMaxPasses * (kMaxThreads + 1)];
  size_t opened{};
  bool committed{};

  static auto& pc(CONTEXT& context) noexcept
  {
#if BOOST_ARCH_X86_64
    return context.Rip;
#else
    return context.Eip;
#endif
  }

  static bool terminated(HANDLE handle) noexcept
  {
    DWORD exitCode = 0;
    return ::GetExitCodeThread(handle, &exitCode) && exitCode != STILL_ACTIVE;
  }

  bool suspendNew(HANDLE handle) noexcept
  {
    if (::GetProcessIdOfThread(handle) != ::GetCurrentProcessId()) return false;
    const DWORD id = ::GetThreadId(handle);
    if (!id) return false;
    if (id == ::GetCurrentThreadId()) return true;
    for (size_t i = 0; i < count; ++i)
      if (threads[i].id == id) return true;
    if (count == kMaxThreads) return false;
    if (::SuspendThread(handle) == DWORD(-1)) return terminated(handle);
    auto& t = threads[count++];
    t = {handle, id, 0, false};
    // SuspendThread can return before the target has actually stopped.
    CONTEXT context{};
    context.ContextFlags = CONTEXT_CONTROL;
    if (!::GetThreadContext(handle, &context)) return terminated(handle);
    t.ip = pc(context);
    return true;
  }

  bool snapshotOnce() noexcept
  {
    const DWORD pid = ::GetCurrentProcessId();
    const DWORD self = ::GetCurrentThreadId();
    HANDLE snapshot = ::CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0);
    if (snapshot == INVALID_HANDLE_VALUE) return false;
    THREADENTRY32 item{};
    item.dwSize = sizeof(item);
    bool ok = ::Thread32First(snapshot, &item) != FALSE;
    while (ok) {
      if (item.th32OwnerProcessID == pid && item.th32ThreadID != self) {
        if (opened == kMaxThreads) { ok = false; break; }
        HANDLE handle = ::OpenThread(kRights, FALSE, item.th32ThreadID);
        if (handle) handles[opened++] = handle;
        else if (::GetLastError() != ERROR_INVALID_PARAMETER) { ok = false; break; }
      }
      item.dwSize = sizeof(item);
      if (!::Thread32Next(snapshot, &item)) {
        ok = ::GetLastError() == ERROR_NO_MORE_FILES;
        break;
      }
    }
    ::CloseHandle(snapshot);
    if (!ok) return false;
    for (size_t i = 0; i < opened; ++i)
      if (!suspendNew(handles[i])) return false;
    return true;
  }

  bool collect() noexcept
  {
    const auto ntdll = ::GetModuleHandleW(L"ntdll.dll");
    const auto next = ntdll ? reinterpret_cast<NextThread>(
        ::GetProcAddress(ntdll, "NtGetNextThread")) : nullptr;
    if (!next) return snapshotOnce();
    for (size_t pass = 0; pass < kMaxPasses; ++pass) {
      const size_t before = count;
      HANDLE previous = nullptr;
      for (;;) {
        HANDLE handle{};
        const LONG status = next(::GetCurrentProcess(), previous, kRights, 0, 0, &handle);
        if (static_cast<ULONG>(status) == 0x8000001Au) break; // STATUS_NO_MORE_ENTRIES
        if (status < 0 || !handle) return false;
        handles[opened++] = handle;
        if (!suspendNew(handle)) return false;
        previous = handle;
        if (opened == std::size(handles)) return false;
      }
      if (count == before) return true;
    }
    return false;
  }

  static bool movePC(const Thread& t, uintptr_t target) noexcept
  {
    CONTEXT context{};
    context.ContextFlags = CONTEXT_CONTROL;
    if (!::GetThreadContext(t.handle, &context)) return false;
    pc(context) = target;
    return ::SetThreadContext(t.handle, &context) != FALSE;
  }

public:
  ScopedThreadFreeze() = default;
  ScopedThreadFreeze(const ScopedThreadFreeze&) = delete;
  ScopedThreadFreeze& operator=(const ScopedThreadFreeze&) = delete;

  bool enter(const THookInfo& info, const Patch& entry, const Patch& prefix,
             bool removing) noexcept
  {
    if (!collect()) return false;

    const auto original = reinterpret_cast<uintptr_t>(info.originalFunction);
    const auto start = reinterpret_cast<uintptr_t>(entry.address);
    const bool copied = info.type == THookInfo::TYPE_OVERWRITE ||
                        info.type == THookInfo::TYPE_WIN64PATCH;
    for (size_t i = 0; i < count; ++i) {
      auto& t = threads[i];
      const uintptr_t ip = t.ip;
      if (ip - reinterpret_cast<uintptr_t>(prefix.address) < prefix.size) return false;
      if (!removing && copied && ip - original < info.preamble.size()) {
        // storeTrampoline embeds these original instructions byte for byte.
        if (info.stub || !info.detour ||
            !movePC(t, reinterpret_cast<uintptr_t>(info.detour) + (ip - original)))
          return false;
        t.moved = true;
      } else if (ip - start < entry.size) {
        // During removal the first byte is a valid restart in the restored
        // function. Never restart in the middle of a chain or a restored jump.
        if (!removing || ip != start || info.type == THookInfo::TYPE_RIPINDIRECT)
          return false;
      }
    }
    return true;
  }

  void commit() noexcept { committed = true; }
  ~ScopedThreadFreeze()
  {
    if (!committed)
      for (size_t i = 0; i < count; ++i)
        if (threads[i].moved) movePC(threads[i], threads[i].ip);
    for (size_t i = 0; i < count; ++i)
      ::ResumeThread(threads[i].handle);
    for (size_t i = 0; i < opened; ++i)
      ::CloseHandle(handles[i]);
  }
};

static bool WritePatch(const Patch& change, Patch* undo = nullptr) noexcept
{
  const auto dst = change.address;
  const auto size = change.size;
  if (!dst || !size || size > sizeof(change.bytes)) return false;
  // Preserve the neighbors of an in-word patch. Both KernelBase consumers
  // have aligned entry points. A spanning write only gets cache coherence.
  const auto offset = reinterpret_cast<uintptr_t>(dst) & 7u;
  const bool inWord = size <= 8 && offset + size <= 8;
  LPBYTE base = inWord ? dst - offset : dst;
  const size_t length = inWord ? 8 : size;
  MEMORY_BASIC_INFORMATION region{};
  if (!::VirtualQuery(base, &region, sizeof(region)) ||
      base + length > static_cast<LPBYTE>(region.BaseAddress) + region.RegionSize)
    return false;
  // Image pages stay copy-on-write. Private code pages cannot use WRITECOPY.
  const DWORD writable = region.Type == MEM_PRIVATE ? PAGE_EXECUTE_READWRITE
                                                    : PAGE_EXECUTE_WRITECOPY;
  DWORD oldProtect, ignored;
  if (!::VirtualProtect(base, length, writable, &oldProtect)) return false;

  Patch saved{dst, size};
  memcpy(saved.bytes, dst, size);
  const auto write = [&](const BYTE* bytes) noexcept {
    if (inWord) {
      __int64 word;
      memcpy(&word, base, sizeof(word));
      memcpy(reinterpret_cast<LPBYTE>(&word) + offset, bytes, size);
      _InterlockedExchange64(reinterpret_cast<volatile __int64*>(base), word);
    } else {
      memcpy(dst, bytes, size);
    }
  };
  write(change.bytes);
  // On either failure the page is still writable. Roll back before retrying
  // the cache flush and the original protection, even on the removal path.
  if (!::FlushInstructionCache(::GetCurrentProcess(), dst, size) ||
      !::VirtualProtect(base, length, oldProtect, &ignored)) {
    write(saved.bytes);
    ::FlushInstructionCache(::GetCurrentProcess(), dst, size);
    ::VirtualProtect(base, length, oldProtect, &ignored);
    return false;
  }
  if (undo) *undo = saved;
  return true;
}

static Patch LongJump(LPBYTE jumpAddr, LPVOID destination) noexcept
{
  Patch jump{jumpAddr, kRel32JumpSize, {0xE9}};
  const auto delta = static_cast<int32_t>(reinterpret_cast<intptr_t>(destination) -
                                         reinterpret_cast<intptr_t>(jumpAddr + jump.size));
  memcpy(jump.bytes + 1, &delta, sizeof(delta));
  return jump;
}

static BOOL Activate(THookInfo& info, HookError* error, const Patch& entry,
                     const Patch& prefix = {}) noexcept
{
  if (error) *error = ERR_PATCH;
  ScopedThreadFreeze freeze;
  if (!freeze.enter(info, entry, prefix, false)) return FALSE;
  if (prefix.size && !WritePatch(prefix, &info.restorePrefix)) return FALSE;
  if (info.directDetour)
    std::atomic_ref<LPVOID>(*info.directDetour).store(info.detour, std::memory_order_release);
  if (!WritePatch(entry, &info.restoreEntry)) {
    if (prefix.size && !WritePatch(info.restorePrefix)) info.partialPatch = true;
    if (info.directDetour)
      std::atomic_ref<LPVOID>(*info.directDetour).store(nullptr, std::memory_order_release);
    return FALSE;
  }
  freeze.commit();
  if (error) *error = ERR_NONE;
  return TRUE;
}

static BOOL WriteSingleJump(THookInfo& info, LPBYTE address, HookError* error)
{
  return Activate(info, error, LongJump(address, info.trampoline));
}

static BOOL WriteIndirectJump(THookInfo& info, size_t jumpSize, HookError* error)
{
  LPBYTE entry = static_cast<LPBYTE>(info.originalFunction);
  const Patch head{entry, 2, {0xEB, static_cast<BYTE>(-static_cast<int>(jumpSize) - 2)}};
  return Activate(info, error, head, LongJump(entry - jumpSize, info.trampoline));
}

'''


def replace_until(text, start, end, replacement):
    first = text.index(start)
    last = text.index(end, first + len(start))
    return edit(text, text[first:last], replacement)


def patch_writes(text):
    # udis86 can leave the preceding memory operand's RIP base on a relative
    # immediate. This affects both PRE_PATCHUSED detection and jumpTarget().
    text = text.replace("ud_disassemble(disasm())", "decodeInstruction()")
    anchor = "void PauseOtherThreads()"
    text = edit(text, anchor, """static unsigned decodeInstruction()
{
  for (auto& operand : disasm().obj().operand) operand = {};
  return ud_disassemble(disasm());
}

""" + anchor)
    text = edit(text, "      if (op->base == UD_R_RIP) {",
                "      if (op->type == UD_OP_MEM && op->base == UD_R_RIP) {")
    text = replace_until(text, "size_t GetJumpSize(", "/// implements function hooking using the mechanism",
                         PATCH_WRITERS)
    text = replace_until(text, "  WriteIndirectJump(hookInfo, JUMP_SIZE, error);", "\n}\n",
                         """  hookInfo.type = THookInfo::TYPE_HOTPATCH;
  return WriteIndirectJump(hookInfo, JUMP_SIZE, error);""")
    text = replace_until(text, "  DWORD oldProtect = 0;\n  if (!VirtualProtect(reinterpret_cast<LPVOID>(res), 2,",
                         "\n}\n", """  hookInfo.type = THookInfo::TYPE_RIPINDIRECT;
  Patch slot{reinterpret_cast<LPBYTE>(res), sizeof(LPVOID)};
  memcpy(slot.bytes, &hookInfo.trampoline, sizeof(LPVOID));
  return Activate(hookInfo, error, slot);""")
    text = edit(text, "  auto chainTarget = disasm().jumpTarget();\n\n  size_t size = ud_insn_len(disasm());",
                """  size_t size = ud_insn_len(disasm());
  if (size < kRel32JumpSize) {
    if (error != nullptr) *error = ERR_FUNCEND;
    return FALSE;
  }
  auto chainTarget = disasm().jumpTarget();""")
    text = replace_until(text, "  DWORD oldProtect = 0;\n  if (!VirtualProtect(jumpPos, size,",
                         "\n}\n", """  hookInfo.type = THookInfo::TYPE_CHAINPATCH;
  return WriteSingleJump(hookInfo, jumpPos, error);""")
    text = replace_until(text, "  if (jumpspace) {", "\n}\n",
                         """  if (jumpspace) {
    hookInfo.type = THookInfo::TYPE_WIN64PATCH;
    return WriteIndirectJump(hookInfo, jumpSize, error);
  }
  hookInfo.type = THookInfo::TYPE_OVERWRITE;
  return WriteSingleJump(hookInfo, address, error);""")
    # Reserve the map node before activation. No allocating copy can fail
    # between a successful code write and registration of its undo record.
    text = edit(text, "HOOKHANDLE applyHook(THookInfo info, HookError* error)",
                "static BOOL activateHook(THookInfo& info, HookError* error)")
    text = replace_until(text, "  if (success == TRUE) {", "\n}\n", """  return success;
}

HOOKHANDLE applyHook(THookInfo info, HookError* error)
{
  const auto handle = GenerateHandle();
  auto [it, inserted] = s_Hooks.try_emplace(handle, std::move(info));
  if (!inserted) {
    if (error) *error = ERR_PATCH;
    return INVALID_HOOK;
  }
  try {
    if (activateHook(it->second, error)) return handle;
  } catch (...) {
    s_Hooks.erase(it);
    throw;
  }
  if (it->second.partialPatch) {
    // Log only after ScopedThreadFreeze has resumed all peers. Retain the
    // prefix's exact undo record even though the entry was never activated.
    if (auto log = spdlog::get("usvfs"))
      log->critical("hook {} installation failed and prefix rollback failed at {}",
                    handle, static_cast<void*>(it->second.restorePrefix.address));
    return INVALID_HOOK;
  }
  s_Hooks.erase(it);
  return INVALID_HOOK;""")
    return replace_until(text, "void HookLib::RemoveHook(HOOKHANDLE handle)", "\n}\n",
                         """bool HookLib::RemoveHook(HOOKHANDLE handle)
{
  auto iter = s_Hooks.find(handle);
  if (iter == s_Hooks.end()) return false;
  const auto& info = iter->second;
  bool partial = false;
  {
    ScopedThreadFreeze freeze;
    // Restore exactly the bytes overwritten at installation, including the
    // actual pointer slot for RIP indirection. Keep registration on failure.
    if (!freeze.enter(info, info.restoreEntry, info.restorePrefix, true)) return false;
    Patch installed;
    if (!info.partialPatch && !WritePatch(info.restoreEntry, &installed)) return false;
    if (info.restorePrefix.size && !WritePatch(info.restorePrefix)) {
      if (info.partialPatch || WritePatch(installed)) return false;
      partial = true;
    } else {
      freeze.commit();
    }
  }
  if (partial) {
    iter->second.partialPatch = true;
    if (auto log = spdlog::get("usvfs"))
      log->critical("hook {} removal failed to restore prefix and reinstall entry", handle);
    return false;
  }
  s_Hooks.erase(iter);
  return true;""")


def hook_library(text):
    text = edit(text, '#include "hooklib.h"',
                '#include "hooklib.h"\n#include <atomic>\n#include <intrin.h>\n#include <TlHelp32.h>')
    text = edit(text, "struct THookInfo\n{", """struct Patch {
  LPBYTE address{};
  size_t size{};
  BYTE bytes[8]{};
};

struct THookInfo
{
  Patch restoreEntry{}, restorePrefix{};
  bool partialPatch{};""")
    text = edit(text, "  case ERR_FUNCEND:", """  case ERR_PATCH:
    return "Failed to synchronize threads or write patch";
  case ERR_FUNCEND:""")
    text = edit(text, "  LPVOID originalFunction;", """  LPVOID originalFunction;
  LPVOID* directDetour{};

  bool setDetour(LPVOID continuation, HookError* error)
  {
    detour = continuation;
    if (!directDetour) return true;
    if (!continuation || !trampoline) {
      if (error) *error = ERR_INVALIDPARAMETERS;
      return false;
    }
    return true;
  }
""")
    # Pass the flag only to storeTrampoline. The corresponding storeStub calls
    # use the same final arguments, but have no direct variant.
    calls = "hookInfo.trampoline = TrampolinePool::instance().storeTrampoline("
    parts = text.split(calls)
    if len(parts) != 5:
        raise ValueError("unexpected trampoline call sites")
    text = parts[0] + "".join(calls + part.replace(");\n  }", ", hookInfo.directDetour != nullptr);\n  }", 1)
                             for part in parts[1:])
    # Each kind of patch has its own continuation. Move its assignment ahead
    # of activation, including both branches of the disassembled preamble case.
    for continuation, before in (
        ("reinterpret_cast<LPBYTE>(hookInfo.originalFunction) + 2",
         "  WriteIndirectJump(hookInfo, JUMP_SIZE, error);"),
        ("reinterpret_cast<LPVOID>(chainNext)",
         "  DWORD oldProtect = 0;\n  if (!VirtualProtect(reinterpret_cast<LPVOID>(res), 2,"),
        ("reinterpret_cast<LPVOID>(chainTarget)",
         "  DWORD oldProtect = 0;\n  if (!VirtualProtect(jumpPos, size,"),
        ("reinterpret_cast<LPBYTE>(hookInfo.trampoline) + rerouteOffset", "  if (jumpspace) {"),
    ):
        text = edit(text, f"  hookInfo.detour = {continuation};\n", "")
        text = edit(text, before, f"  if (!hookInfo.setDetour({continuation}, error)) return FALSE;\n" + before)
    # The overwrite path embeds the copied instructions verbatim. Decline a
    # relative branch rather than calling a continuation with an invalid target.
    text = edit(text, "            op->base == UD_R_RIP\n",
                "            op->base == UD_R_RIP || op->type == UD_OP_JIMM\n")
    text = patch_writes(text)
    anchor = "bool HookLib::RemoveHook(HOOKHANDLE handle)"
    return edit(text, anchor, DIRECT_INSTALL + anchor)


def cost(text):
    text = edit(text, '#include "Watch.h"', '#include "Watch.h"\n#include "FastFind.h"')
    text = edit(text, "    start=now();", """    startup::fastfind::runtime.beginOnce();
    start=now();""")
    text = edit(text, "    StartupTree::watch.close();", """    StartupTree::watch.close();
    auto& find = startup::fastfind::runtime;
    find.stats.finish([](const startup::fastfind::Stats& stats) noexcept {
        try {
            if (auto log=spdlog::get("usvfs")) {
                log->info("STARTUPFASTFIND_LATE1 {} pending={} raced={} checked={} different={} openDifferent={} partial={} access={}",
                    GetCurrentProcessId(), stats.pending.load(), stats.raced.load(), stats.checked.load(), stats.different.load(),
                    stats.openDifferent.load(), stats.partial.load(), stats.access.load());
            }
        } catch (...) {}
    });""")
    return edit(text, '            std::string row;', '''            log->info("STARTUPFASTFIND1 {} {}", GetCurrentProcessId(),
                find.stats.summary(find.mode.load(), find.hooks, find.ansiReady));
            std::string row;''')


def report(text):
    return edit(text, "                else std::thread([session]{session->start();}).detach();",
                """                else {
                    ::startup::fastfind::runtime.beginOnce();
                    std::thread([session]{session->start();}).detach();
                }""")


HOOKS = {
    "FindNextFileW": "NextW", "FindClose": "Close",
    "FindFirstFileW": "FirstW", "FindFirstFileA": "FirstA",
    "FindFirstFileExA": "ExA", "FindFirstFileExW": "ExW",
}


def manager(text):
    text = edit(text, '#include "hookmanager.h"', '#include "hookmanager.h"\n#include "FastFind.h"')
    # HookManager owns m_Context by value. Give disconnect an internal way to
    # detach the hooks while the owner and its context are still alive.
    anchor = "HookManager* HookManager::s_Instance = nullptr;"
    text = edit(text, anchor, anchor + "\nbool (*detachManagedHooks)(HookManager&) = nullptr;")
    text = edit(text, "  initHooks();", """  detachManagedHooks = [](HookManager& owner) {
    owner.removeHooks();
    // Only failed removals remain in the map.
    return owner.m_Hooks.empty();
  };
  initHooks();""")
    text = edit(text, "  removeHooks();\n  m_Context.unregisterCurrentProcess();",
                "  if (!m_Hooks.empty()) removeHooks();\n  m_Context.unregisterCurrentProcess();")
    text = edit(text, "      RemoveHook(iter->second);\n      m_Hooks.erase(iter);",
                """      if (!RemoveHook(iter->second)) {
        spdlog::get("usvfs")->error("could not restore hook {}", functionName);
        return;
      }
      m_Hooks.erase(iter);""")
    installs = []
    for name, bit in HOOKS.items():
        if bit in ("NextW", "Close"):
            installs.append(f'''  if (kbaseMod) {{
    HMODULE pinned{{}};
    if (!::GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_PIN | GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS,
                              reinterpret_cast<LPCWSTR>(&hook_{name}), &pinned)) {{
      spdlog::get("usvfs")->error("cannot pin DLL for KernelBase hook {name}");
    }} else {{
      HookError error = ERR_NONE;
      const auto id = InstallDirectHook(kbaseMod, "{name}", hook_{name},
                                        &find.real{name}, &error);
      if (id != INVALID_HOOK) {{
        m_Hooks.emplace("{name}", id);
        if (!find.recordConsumer(kbaseMod, ::startup::fastfind::{bit}, true))
          spdlog::get("usvfs")->error("cannot enable KernelBase consumer {name}");
      }} else {{
        spdlog::get("usvfs")->error("failed direct KernelBase hook {name}: {{}}", GetErrorString(error));
      }}
    }}
  }}''')
            continue
        installs.append(f'  installHook(kbaseMod, k32Mod, "{name}", hook_{name});')
        installs.append(f'  if (m_Hooks.contains("{name}")) find.hooks |= ::startup::fastfind::{bit};')
    text = edit(text, '  installHook(kbaseMod, k32Mod, "FindFirstFileExW", hook_FindFirstFileExW);',
                '  auto& find = ::startup::fastfind::runtime;\n' + '\n'.join(installs))
    return replace_until(text, "  while (m_Hooks.size() > 0) {", "\n}\n",
                         """  const bool keep = ::startup::fastfind::runtime.stop();
  // Stop new context-dependent calls before teardown. The direct consumers
  // do not use HookContext and remain callable through this block.
  auto& pool = HookLib::TrampolinePool::instance();
  pool.setBlock(true);
  for (auto iter = m_Hooks.begin(); iter != m_Hooks.end();) {
    if (::startup::fastfind::Registry::retain(keep, iter->first)) {
      iter = m_Hooks.erase(iter);
      continue;
    }
    try {
      if (RemoveHook(iter->second)) {
        spdlog::get("usvfs")->debug("removed hook {}", iter->first);
        iter = m_Hooks.erase(iter);
        continue;
      }
      spdlog::get("usvfs")->critical("hook remains registered: {}", iter->first);
    } catch (const std::exception& e) {
      spdlog::get("usvfs")->critical("failed to remove hook: {}", e.what());
    }
    ++iter;
  }""")


def disconnect(text):
    anchor = "void WINAPI usvfsDisconnectVFS()\n{"
    text = edit(text, anchor, """namespace usvfs {
extern bool (*detachManagedHooks)(HookManager&);
}

""" + anchor + """
  // ExitProcess and NtTerminateProcess can reach disconnect concurrently.
  static std::atomic_flag disconnecting{};
  if (disconnecting.test_and_set()) return;""")
    text = edit(text, "    delete manager;", """    // The injected process uses manager->context(), a value member. The
    // separate global context is used by usvfsConnectVFS in the controller.
    const bool removed = usvfs::detachManagedHooks && usvfs::detachManagedHooks(*manager);
    auto& pool = HookLib::TrampolinePool::instance();
    const auto start = ::GetTickCount64();
    while (pool.activeExternalHookCalls() && ::GetTickCount64() - start < 50)
      ::Sleep(1);
    const auto active = pool.activeExternalHookCalls();
    if (!removed || active) {
      // Retain the owner and leave disconnecting set for the process lifetime.
      HMODULE pinned{};
      const BOOL pin = ::GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_PIN |
          GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS,
          reinterpret_cast<LPCWSTR>(&usvfsDisconnectVFS), &pinned);
      spdlog::get("usvfs")->warn("retaining hook context: active={} removalFailed={} pinned={}",
                                  active, !removed, pin != FALSE);
      return;
    }
    delete manager;""")
    anchor = '    spdlog::get("usvfs")->debug("vfs unloaded");\n  }'
    return edit(text, anchor, anchor + "\n  disconnecting.clear();")


def declarations(text):
    # Deliberately internal. DLLEXPORT here would change the pinned export table.
    return edit(text, "DLLEXPORT HANDLE WINAPI hook_FindFirstFileExW(", """BOOL WINAPI hook_FindNextFileW(HANDLE, LPWIN32_FIND_DATAW);
BOOL WINAPI hook_FindClose(HANDLE);
HANDLE WINAPI hook_FindFirstFileW(LPCWSTR, LPWIN32_FIND_DATAW);
HANDLE WINAPI hook_FindFirstFileA(LPCSTR, LPWIN32_FIND_DATAA);
HANDLE WINAPI hook_FindFirstFileExA(LPCSTR, FINDEX_INFO_LEVELS, LPVOID,
                                    FINDEX_SEARCH_OPS, LPVOID, DWORD);

DLLEXPORT HANDLE WINAPI hook_FindFirstFileExW(""")


CONSUMERS = r'''
namespace startup::fastfind {
Miss cached(const std::wstring& path, Rows& rows);

static Miss build(const std::wstring& path, std::wstring_view virtualCwd, Rows& rows)
{
  if (!virtualCwd.empty()) {
    // The original non-ExW entry points resolve relative paths against the
    // process directory. Decline if USVFS is presenting a different one.
    usvfs::FunctionGroupLock physical(usvfs::MutExHookGroup::FULL_PATHNAME);
    wchar_t cwd[MAX_PATH];
    DWORD n = ::GetFullPathNameW(L".", MAX_PATH, cwd, nullptr);
    if (!n || n >= MAX_PATH || !sameCwd(virtualCwd, std::wstring_view(cwd, n)))
      return Miss::Path;
  }
  if (usvfs::k32DeleteTracker.intersectsTree(path)) return Miss::Deleted;
  return cached(path, rows);
}
} // namespace startup::fastfind

BOOL WINAPI usvfs::hook_FindNextFileW(HANDLE h, LPWIN32_FIND_DATAW out)
{
  auto& find = ::startup::fastfind::runtime;
  return find.next(h, out, [&] { return find.originalNext()(h, out); });
}

BOOL WINAPI usvfs::hook_FindClose(HANDLE h)
{
  auto& find = ::startup::fastfind::runtime;
  return find.close(h, [&] { return find.originalClose()(h); });
}

'''


def first_hook(name):
    char = name[-1]
    pointer = "LPCWSTR" if char == "W" else "LPCSTR"
    signature = f"{pointer} path, LPWIN32_FIND_DATA{char} data"
    args = "path, data"
    options = "FindExInfoStandard, out, FindExSearchNameMatch, nullptr, 0"
    if "Ex" in name:
        signature = (f"{pointer} path, FINDEX_INFO_LEVELS level, LPVOID data,\n"
                     "    FINDEX_SEARCH_OPS op, LPVOID filter, DWORD flags")
        options = "level, out, op, filter, flags"
        args = "path, level, data, op, filter, flags"
    return f'''HANDLE WINAPI usvfs::hook_{name}({signature})
{{
  HANDLE res = INVALID_HANDLE_VALUE;
  HOOK_START_GROUP(MutExHookGroup::SEARCH_FILES)
  auto* out = static_cast<LPWIN32_FIND_DATA{char}>(data);
  ::startup::fastfind::Attempt attempt{{::startup::fastfind::runtime}};
  if (auto h = attempt.first(callContext.active() && StartupCost::on(), path,
                             {options}, ::startup::fastfind::build)) {{
    callContext.updateLastError();
    return *h;
  }}
  PRE_REALCALL
  res = ::{name}({args});
  POST_REALCALL
  attempt.observe(res, out, callContext.lastError());
  HOOK_END
  return res;
}}

'''


def kernel(text):
    lock = "    std::shared_lock<std::shared_mutex> lock(m_mutex);\n"
    check = "    if (m_perDrive[index].empty())"
    text = edit(text, lock + check, check)
    index = "    int index = m_currentDrive;"
    text = edit(text, index, lock + index)
    text = edit(text, """        .PARAM(std::wstring(lpBuffer, res))
        .PARAM(nBufferLength)
        .PARAM(actualCWD.size())""", """        .PARAM(lpBuffer && res < nBufferLength ? std::wstring(lpBuffer, res) : std::wstring{})
        .PARAM(nBufferLength)
        .PARAM(actualCWD.size())""")
    anchor = "HANDLE WINAPI usvfs::hook_FindFirstFileExW("
    wrappers = "".join(first_hook(name) for name in HOOKS if HOOKS[name] in ("FirstW", "FirstA", "ExA"))
    text = edit(text, anchor, CONSUMERS + wrappers + anchor)
    text = edit(text, "    res = FindFirstFileExW(lpFileName,", "    PRE_REALCALL\n    res = FindFirstFileExW(lpFileName,")
    anchor = "  // FindFirstFileEx() must fail early"
    text = edit(text, anchor, """  ::startup::fastfind::Attempt attempt{::startup::fastfind::runtime};
  auto* out = static_cast<LPWIN32_FIND_DATAW>(lpFindFileData);
  if (auto h = attempt.first(StartupCost::on(), lpFileName, fInfoLevelId, out,
                             fSearchOp, lpSearchFilter, dwAdditionalFlags,
                             ::startup::fastfind::build)) {
    callContext.updateLastError();
    return *h;
  }

""" + anchor)
    anchor = "  LOG_CALL()\n      .PARAM(lpFileName)\n      .PARAM(originalPath.c_str())"
    return edit(text, anchor, "  attempt.observe(res, out, callContext.lastError());\n" + anchor)


def guard(text):
    text = edit(text, "#include <atomic>", "#include <atomic>\n#include <span>")
    text = edit(text, """        std::scoped_lock lock(mutex);
        if(modName.empty()){++noSource;return false;}""", """        return validAll({&modName, 1});
    }
    bool validAll(std::span<const std::wstring_view> modsToCheck) noexcept {
        std::scoped_lock lock(mutex);
        if(modsToCheck.empty()){++noSource;return false;}
        for(auto name:modsToCheck)if(name.empty()){++noSource;return false;}""")
    return edit(text, """        for(unsigned i=0;i<count;++i){
            auto r=::CompareStringOrdinal(modName.data(),static_cast<int>(modName.size()),changed[i].key.data(),-1,TRUE);
            if(!r || r==CSTR_EQUAL)return false;
        }""", """        for(auto name:modsToCheck){
            for(unsigned i=0;i<count;++i){
                auto r=::CompareStringOrdinal(name.data(),static_cast<int>(name.size()),
                                               changed[i].key.data(),-1,TRUE);
                if(!r || r==CSTR_EQUAL)return false;
            }
        }""")


def start(text):
    text = edit(text, "        for(auto cls:{FileFullDirectoryInformation,FileBothDirectoryInformation}){",
                """        const auto findMode=fastfind::runtime.activeMode();
        for(auto cls:fastfind::buildOrder<FILE_INFORMATION_CLASS>(deadline,findMode)){
            const bool wantDots=fastfind::wantDots(cls,deadline,findMode);""")
    return edit(text, "task->build(*layout,scratch)", "task->build(*layout,scratch,wantDots)")


def scan(text):
    text = edit(text, "  bool m_background{};", """  bool m_background{};
  std::unique_ptr<startup::fastfind::Dots> m_dots;""")
    text = edit(text, """  bool build(const DirectoryRecordLayout& layout,std::vector<std::byte>& buf) {
    m_background=true;""", """  bool build(const DirectoryRecordLayout& layout,std::vector<std::byte>& buf,
             bool wantDots = false) {
    m_background=true;
    m_dots = wantDots ? std::make_unique<startup::fastfind::Dots>() : nullptr;""")
    text = edit(text, "  size_t requestedCount() const noexcept", """  bool appendDots(startup::fastfind::Rows& rows) const {
    return m_dots && m_dots->append(rows);
  }
  bool cachedMetadata(const std::wstring& name, startup::fastfind::Metadata& info) const {
    auto it = m_recordPlaces.find(name);
    if (it == m_recordPlaces.end()) return false;
    const auto& p = it->second;
    return startup::fastfind::metadata(std::span(m_records).subspan(p.offset, p.size), info);
  }
  size_t requestedCount() const noexcept""")
    text = edit(text, "  m_recordPlaces.clear();\n  if (m_fileNames.size() == 1) {",
                """  m_recordPlaces.clear();
  if (startup::fastfind::Dots::queryOne(m_dots != nullptr, m_fileNames.size())) {""")
    anchor = "  while (const std::optional<DirectoryRecord> record = reader.next()) {"
    text = edit(text, anchor, """  if (m_dots) {
    m_dots->scan(reader, m_fileNames, m_recordPlaces,
                [this](auto name, const auto& record) { keep(std::move(name), record); });
    return;
  }
""" + anchor)
    # The parent target and children must come from the same locked tree snapshot.
    text = edit(text, "snapshotTreeDirectory(const UnicodeString& dirName)",
                "snapshotTreeDirectory(const UnicodeString& dirName, std::wstring* mapped = nullptr)")
    text = edit(text, "  TreeDirectorySnapshot snapshot;", """  if (mapped) {
    const auto& link = node->data().linkTarget;
    if (!node->isDirectory() || node->hasFlag(ush::FLAG_DUMMY) || link.empty())
      return std::nullopt;
    *mapped = ush::string_cast<std::wstring>(link.c_str(), ush::CodePage::UTF8);
  }
  TreeDirectorySnapshot snapshot;""")
    return text + CACHE


CACHE = r'''
namespace startup::fastfind {
using catalog::Warm;
static_assert(offsetof(FILE_BOTH_DIR_INFORMATION, FileNameLength) == offsetof(Metadata, nameBytes));
static_assert(offsetof(FILE_FULL_DIR_INFORMATION, FileAttributes) == offsetof(Metadata, attributes));

static std::shared_ptr<Warm> activeSession()
{
  using namespace catalog;
  if (enabled.load(std::memory_order_acquire)) return running().load();
  if (!initialAllowed.load(std::memory_order_acquire)) return {};
  auto session = initial().load();
  if (!session || !session->prepared.load(std::memory_order_acquire) ||
      now() >= session->deadline) return {};
  return session;
}

static bool ordinary(const std::wstring& path)
{
  const auto attr = ::GetFileAttributesW(path.c_str());
  return attr != INVALID_FILE_ATTRIBUTES && (attr & FILE_ATTRIBUTE_DIRECTORY) &&
         !(attr & FILE_ATTRIBUTE_REPARSE_POINT);
}

Miss cached(const std::wstring& path, Rows& rows)
{
  using namespace usvfs;
  if (!StartupCost::on() || !StartupTree::enabled || isFastRuntimeDisabled())
    return Miss::Disabled;
  auto session = activeSession();
  if (!session || !sessionAllowed(runtime.mode.load(), session->mode) || session->phase != 1 ||
      session->cancelled || session->unusable) return Miss::Session;
  auto& warm = *session;
  const auto tree = StartupTree::classify(path);
  if (tree.slot < 0 || ::CompareStringOrdinal(tree.data.data(), int(tree.data.size()),
      warm.data.c_str(), -1, TRUE) != CSTR_EQUAL) return Miss::Tree;

  const InternalIoScope internal;
  if (!InternalIoScope::isActive()) return Miss::Physical;
  // One absence proof per virtual root. This never reopens a mapped source.
  if (!StartupTree::watch.lookup(tree, [](const std::wstring& top) {
        const auto source = openScanDirectory(top);
        return !source.handle.isValid() && source.status == STATUS_OBJECT_NAME_NOT_FOUND;
      })) return Miss::Physical;
  // The normal NT path may already have established the absence proof. Check
  // for a dangling reparse point even then. The owner-only watch latches one
  // exact root per slot and permanently stops on a directory change.
  static unsigned verifiedTrees{};
  const unsigned bit = 1u << tree.slot;
  if (!(verifiedTrees & bit)) {
    FunctionGroupLock physical(MutExHookGroup::ALL_GROUPS);
    if (!ordinary(StartupTree::watch.parentPath) || !ordinary(StartupTree::watch.dataPath) ||
        ::GetFileAttributesW(StartupTree::watch.missing[tree.slot].c_str()) != INVALID_FILE_ATTRIBUTES)
      return Miss::Physical;
    verifiedTrees |= bit;
  }

  std::wstring mapped;
  auto snapshot = snapshotTreeDirectory(UnicodeString(path), &mapped);
  if (!snapshot || !normalizeLink(mapped)) return Miss::Tree;
  auto matches = gatherVirtualEntries(*snapshot, std::nullopt);
  std::unordered_map<std::wstring, Warm::Dir> sources;
  const auto& dots = sources.try_emplace(mapped).first->second;
  struct Item {
    const Warm::Dir* source;
    std::wstring file;
    std::wstring_view name;
  };
  std::vector<Item> items;
  items.reserve(matches.size());
  bool allAscii = true;
  for (auto& match : matches) {
    std::wstring file;
    if (match.virtualName.empty() || match.virtualName.size() >= MAX_PATH ||
        match.virtualName == L"." || match.virtualName == L".." ||
        (match.stat.isValid() && (match.stat.attributes & FILE_ATTRIBUTE_REPARSE_POINT)) ||
        !splitLink(match.realPath, file)) return Miss::Record;
    allAscii = allAscii && ascii(match.virtualName);
    // References to mapped values survive unordered_map rehash.
    auto& source = sources.try_emplace(std::move(match.realPath)).first->second;
    items.push_back({&source, std::move(file), match.virtualName});
  }
  {
    std::shared_lock read(warm.lock);
    const auto& cache = warm.cache[Warm::slot(FileBothDirectoryInformation)];
    for (auto& [folder, source] : sources) {
      const auto it = cache.find(folder);
      if (it == cache.end()) return Miss::Cache;
      source = it->second;
    }
  }

  // SkyrimStartupFastFind.fast assumes read-only mods. Zero source reopens:
  // use Warm's LIST_DIRECTORY opens and WatchIO (including security changes).
  // External sharing conflicts and thread impersonation are not emulated.
  // Check for zero open mismatches in a mode 1 game audit before opting in.
  CaseInsensitiveNameSet distinct;
  std::vector<std::wstring_view> mods;
  mods.reserve(sources.size());
  for (const auto& [folder, source] : sources) {
    const auto mod = warm.guard.mod(folder);
    if (mod.empty()) return Miss::Changed;
    if (distinct.insert(mod)) mods.push_back(mod);
  }
  rows.reserve(items.size() + 2);
  if (!dots->appendDots(rows)) return Miss::Cache;
  // As in VirtualEntryReader, the tree already folds all ASCII names.
  std::optional<CaseInsensitiveNameSet> names;
  if (!allAscii) names.emplace();
  for (const auto& item : items) {
    if (names && !names->insert(item.name)) continue;
    Metadata info;
    if (!(*item.source)->cachedMetadata(item.file, info) ||
        !convert(info, item.name, rows.emplace_back())) return Miss::Record;
  }
  if (!warm.guard.validAll(mods) || !StartupTree::watch.available() || warm.cancelled || warm.unusable ||
      (warm.deadline && catalog::now() >= warm.deadline)) return Miss::Changed;
  return Miss::None;
}
} // namespace startup::fastfind
'''


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def pinned(folder, name):
    path = folder / name
    if digest(path) != PINS[name]:
        raise ValueError(f"unexpected 128b SHA-256 for {name}")
    return path


def prepare(source, work):
    if work.exists() or work.is_symlink() or work.is_relative_to(source) or source.is_relative_to(work):
        raise ValueError("need a new, separate output directory")

    def exclude(folder, names):
        skip = {".git", "__pycache__"}
        if Path(folder) == source:
            skip.update({"lib", "bin", "build.log"})
        for name in set(names) - skip:
            entry = Path(folder) / name
            if entry.is_symlink() or entry.resolve() != entry:
                raise ValueError(f"unexpected link {entry}")
        return skip

    # Don't bring a previously linked DLL along. --verify requires a fresh build.
    shutil.copytree(source, work, ignore=exclude)
    folder = work / DLL
    library = {"hooklib.h": hook_header, "hooklib.cpp": hook_library, "udis86wrapper.cpp": disassembler,
               "ttrampolinepool.h": pool_header, "ttrampolinepool.cpp": pool}
    paths = {name: pinned(work / HOOKLIB if name in library else folder, name) for name in PINS}
    for name, patch in (*library.items(), ("Guard.h", guard), ("Cost.h", cost),
                        ("Start.inl", start), ("Report.inl", report), ("hookmanager.cpp", manager),
                        ("usvfs.cpp", disconnect),
                        ("hooks/kernel32.h", declarations), ("hooks/kernel32.cpp", kernel),
                        ("hooks/directory_scan.cpp", scan)):
        path = paths[name]
        path.write_bytes(patch(path.read_text(encoding="utf-8")).replace("\n", "\r\n").encode())
    with (folder / "FastFind.h").open("xb") as out:
        out.write((HERE / "FastFind.h").read_bytes())
    print(f"128b SHA-256 pins OK ({len(PINS)}/{len(PINS)}) -> {work}")


def verify(work):
    import pefile

    spec = pinned(work / DLL, "startup.def").read_text(encoding="ascii")
    expected = sorted((int(index), name) for line in spec.splitlines()[1:] if line.strip()
                      for name, index in [line.strip().rsplit(" @", 1)])
    dll = work / "lib/usvfs_x64.dll"
    pe = pefile.PE(str(dll), fast_load=True)
    try:
        pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_EXPORT"]])
        exports = pe.DIRECTORY_ENTRY_EXPORT
        actual = sorted((s.ordinal, (s.name or b"").decode("ascii")) for s in exports.symbols)
        if (pe.FILE_HEADER.Machine != 0x8664 or exports.struct.NumberOfFunctions != 119 or
                len(expected) != 119 or expected != actual):
            raise ValueError("unexpected x64 exports or ordinals")
    finally:
        pe.close()
    print(f"{dll.name} exports OK (119/119) SHA-256 {digest(dll)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=LOCAL / "earlyViews128b")
    parser.add_argument("--work", type=Path, default=LOCAL / "fastfind")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify:
        verify(args.work.resolve())
    else:
        prepare(args.source.resolve(strict=True), args.work.resolve())
