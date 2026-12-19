"""Read Windows wait-chain snapshots for a stalled worker of the verified game."""
import ctypes as c
from collections import Counter
import struct


# winternl.h SYSTEM_PROCESS_INFORMATION / SYSTEM_THREAD_INFORMATION on Win64.
# Keep the opaque counters raw. Only the target PID and its threads are retained.
_PROCESS = struct.Struct("<II72xQ168x")
_THREAD = struct.Struct("<40xQQiiIII4x")
_WAITING = 5


def _threads(buf, used, pid):
    if not 0 < used <= len(buf) or pid <= 0:
        raise ValueError("Invalid process query")
    off = 0
    while off + _PROCESS.size <= used:
        length, count, owner = _PROCESS.unpack_from(buf, off)
        end = off + length if length else used
        if not off + _PROCESS.size <= end <= used:
            raise ValueError("Invalid process entry")
        if owner == pid:
            start = off + _PROCESS.size
            if start + count * _THREAD.size > end:
                raise ValueError("Invalid thread list")
            rows = {}
            for i in range(count):
                process, tid, priority, base, switches, state, reason = _THREAD.unpack_from(
                    buf, start + i * _THREAD.size)
                if process != pid or not tid or tid in rows:
                    raise ValueError("Unexpected thread owner or ID")
                rows[tid] = dict(state=state, wait=reason if state == _WAITING else None,
                                 priority=priority, base=base, switches_raw=switches)
            return rows
        if not length:
            break
        off = end
    raise ValueError("Process not found")


def _counters(buf, used, pid):
    """Called after layout validation. Do not retain individual background process data."""
    off = 0
    other_ticks = other_bytes = other_faults = 0
    result = {}
    while off + _PROCESS.size <= used:
        length, _, owner = _PROCESS.unpack_from(buf, off)
        if owner:
            faults, = struct.unpack_from("<I", buf, off + 16)
            user, kernel = struct.unpack_from("<QQ", buf, off + 40)
            reads, = struct.unpack_from("<Q", buf, off + 232)
            if owner == pid:
                result.update(hard_faults=faults, cpu=(user + kernel) / 1e7, read_bytes=reads)
            else:
                other_ticks += user + kernel
                other_bytes += reads
                other_faults += faults
        if not length:
            break
        if not _PROCESS.size <= length <= used - off:
            raise ValueError("Invalid process counters")
        off += length
    # These totals also change when unrelated processes start or exit.
    result.update(other_cpu=other_ticks / 1e7, other_bytes=other_bytes, other_faults=other_faults)
    return result


def _io_state(pid, tid):
    """Read-only information about a named game job. Unsupported fields stay absent."""
    k = c.WinDLL("kernel32", use_last_error=True)
    k.OpenThread.argtypes = [c.c_uint32, c.c_int, c.c_uint32]
    k.OpenThread.restype = c.c_void_p
    k.CloseHandle.argtypes = [c.c_void_p]
    k.GetProcessIdOfThread.argtypes = [c.c_void_p]
    k.GetProcessIdOfThread.restype = c.c_uint32
    k.GetThreadIOPendingFlag.argtypes = [c.c_void_p, c.POINTER(c.c_uint32)]
    signature = [c.c_void_p, c.c_uint32, c.POINTER(c.c_uint32), c.c_uint32]
    k.GetThreadInformation.argtypes = signature
    query = c.WinDLL("ntdll").NtQueryInformationThread
    query.argtypes = signature + [c.c_void_p]
    handle = k.OpenThread(0x0040, 0, tid)  # THREAD_QUERY_INFORMATION
    if not handle:
        return dict(query_error=c.get_last_error())
    try:
        if k.GetProcessIdOfThread(handle) != pid:
            return dict(query_error="thread changed")
        value, result = c.c_uint32(), {}
        if k.GetThreadIOPendingFlag(handle, c.byref(value)):
            result["io_pending"] = bool(value.value)
        if k.GetThreadInformation(handle, 0, c.byref(value), 4):  # ThreadMemoryPriority
            result["page_priority"] = value.value
        if query(handle, 22, c.byref(value), 4, None) == 0:  # ThreadIoPriority, advisory only
            result["io_priority"] = value.value
        return result
    finally:
        k.CloseHandle(handle)


def snapshot(pid, counters=None):
    if c.sizeof(c.c_void_p) != 8:
        raise OSError("Expected Win64")
    query = c.WinDLL("ntdll").NtQuerySystemInformation
    query.argtypes = [c.c_uint32, c.c_void_p, c.c_uint32, c.POINTER(c.c_uint32)]
    query.restype = c.c_uint32
    size, used = 2 << 20, c.c_uint32()
    while size <= 64 << 20:
        buf = c.create_string_buffer(size)
        status = query(5, buf, size, c.byref(used))  # SystemProcessInformation
        if not status:
            rows = _threads(buf, used.value, pid)
            if counters is not None:
                counters.update(_counters(buf, used.value, pid))
            return rows
        if status != 0xC0000004:  # STATUS_INFO_LENGTH_MISMATCH
            raise OSError(f"Thread snapshot status {status:#x}")
        size = max(2 * size, used.value + 65536)
    raise OSError("Thread snapshot too large")


def activity(pid, jobs, current, previous):
    counters = {}
    rows = snapshot(pid, counters)
    growth = sorted(((current[k] - previous[k], k) for k in current.keys() & previous.keys()
                     if current[k] > previous[k]), reverse=True)
    return dict(process=counters,
                jobs={k: dict(tid=tid, **rows[tid], **_io_state(pid, tid)) for k, tid in jobs.items() if tid in rows},
                states=dict(Counter(r["state"] for r in rows.values())),
                active=len(growth), top=[dict(tid=k, delta=dt, **rows.get(k, {})) for dt, k in growth[:6]])


class _Thread(c.Structure):
    _fields_ = [(name, c.c_uint32) for name in ("pid", "tid", "wait_ms", "switches")]


class _Object(c.Structure):
    _fields_ = [("name", c.c_wchar * 128), ("timeout", c.c_int64), ("alertable", c.c_int32)]


class _Details(c.Union):
    _fields_ = [("thread", _Thread), ("obj", _Object)]


class _Node(c.Structure):
    _fields_ = [("kind", c.c_uint32), ("status", c.c_uint32), ("details", _Details)]


def observe(pid, tid):
    """Never retain object names, other processes or their thread IDs."""
    api = c.WinDLL("advapi32", use_last_error=True)
    api.OpenThreadWaitChainSession.argtypes = [c.c_uint32, c.c_void_p]
    api.OpenThreadWaitChainSession.restype = c.c_void_p
    api.CloseThreadWaitChainSession.argtypes = [c.c_void_p]
    api.CloseThreadWaitChainSession.restype = None
    api.GetThreadWaitChain.argtypes = [c.c_void_p, c.c_size_t, c.c_uint32, c.c_uint32,
                                       c.POINTER(c.c_uint32), c.POINTER(_Node), c.POINTER(c.c_int32)]
    session = api.OpenThreadWaitChainSession(0, None)
    if not session:
        return dict(error=c.get_last_error())
    try:
        nodes, count, cycle = (_Node * 16)(), c.c_uint32(16), c.c_int32()
        # WCT_OUT_OF_PROC_CS_FLAG includes critical sections in the target process.
        if not api.GetThreadWaitChain(session, 0, 4, tid, c.byref(count), nodes, c.byref(cycle)):
            return dict(error=c.get_last_error())
        if (not count.value or nodes[0].kind != 8 or nodes[0].details.thread.pid != pid
                or nodes[0].details.thread.tid != tid):
            return dict(error="unconfirmed")
        chain = []
        for node in nodes[:count.value]:
            row = dict(kind=node.kind, status=node.status)
            if node.kind == 8:
                item = node.details.thread
                if item.pid != pid:
                    break
                row.update(tid=item.tid, wait_raw=item.wait_ms, switches=item.switches)
            chain.append(row)
        return dict(chain=chain, cycle=bool(cycle.value))
    finally:
        api.CloseThreadWaitChainSession(session)
