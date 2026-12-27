// Forced into MinHook's hook.c. MinHook freezes the threads of its own process,
// but its Toolhelp snapshot lists every thread of the PC, each time a hook changes.
// Answer from the process's own thread list, and use the snapshot if that fails.
#pragma once
#include <windows.h>
#include <tlhelp32.h>

typedef LONG (NTAPI* OwnThreadsNext)(HANDLE process, HANDLE thread, ACCESS_MASK access,
                                     ULONG attributes, ULONG flags, PHANDLE next);

#ifndef OWN_THREADS_LIMIT
#define OWN_THREADS_LIMIT 4096
#endif

// MinHook lists threads only while it holds its spin lock.
static struct {
    DWORD ids[OWN_THREADS_LIMIT];
    DWORD count, next;
} ownThreads;

static BOOL OwnThreadsRead(void)
{
    const LONG noMoreEntries = (LONG)0x8000001A;
    const HANDLE process = GetCurrentProcess();
    OwnThreadsNext next = (OwnThreadsNext)GetProcAddress(GetModuleHandleW(L"ntdll.dll"), "NtGetNextThread");
    HANDLE thread = NULL;
    ownThreads.count = ownThreads.next = 0;
    if (!next)
        return FALSE;
    for (;;)
    {
        HANDLE following = NULL;
        const LONG status = next(process, thread, THREAD_QUERY_LIMITED_INFORMATION, 0, 0, &following);
        DWORD id;
        if (thread)
            CloseHandle(thread);
        if (status == noMoreEntries)
            return ownThreads.count != 0;
        if (status < 0)
            return FALSE;
        thread = following;
        id = GetThreadId(thread);
        if (!id || ownThreads.count == OWN_THREADS_LIMIT)
        {
            CloseHandle(thread);
            return FALSE;
        }
        ownThreads.ids[ownThreads.count++] = id;
    }
}

static HANDLE OwnThreadsSnapshot(DWORD flags, DWORD process)
{
    return OwnThreadsRead() ? (HANDLE)&ownThreads : CreateToolhelp32Snapshot(flags, process);
}

static BOOL OwnThreadsEntry(HANDLE snapshot, LPTHREADENTRY32 entry, BOOL first)
{
    if (snapshot != (HANDLE)&ownThreads)
        return first ? Thread32First(snapshot, entry) : Thread32Next(snapshot, entry);
    if (ownThreads.next == ownThreads.count)
    {
        SetLastError(ERROR_NO_MORE_FILES);
        return FALSE;
    }
    entry->th32OwnerProcessID = GetCurrentProcessId();
    entry->th32ThreadID = ownThreads.ids[ownThreads.next++];
    return TRUE;
}

static BOOL OwnThreadsClose(HANDLE handle)
{
    return handle == (HANDLE)&ownThreads || CloseHandle(handle);
}

#define CreateToolhelp32Snapshot OwnThreadsSnapshot
#define Thread32First(snapshot, entry) OwnThreadsEntry(snapshot, entry, TRUE)
#define Thread32Next(snapshot, entry) OwnThreadsEntry(snapshot, entry, FALSE)
#define CloseHandle OwnThreadsClose
