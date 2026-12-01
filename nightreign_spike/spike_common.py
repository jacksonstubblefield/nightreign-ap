"""Shared ctypes/AOB boilerplate for the nightreign_spike scripts (process/module
resolution, raw ReadProcessMemory, AOB-to-regex, and the `mov reg,[rip+disp32]`
pointer-slot math used by every AOB in this project). Factored out once a 6th
near-identical script (gamedataman_dump.py) would otherwise have copy-pasted this
a 4th time - see project memory for that note.
"""
import ctypes
from ctypes import wintypes
import re
import struct

TH32CS_SNAPPROCESS = 0x00000002
TH32CS_SNAPMODULE = 0x00000008
TH32CS_SNAPMODULE32 = 0x00000010
PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_VM_READ = 0x0010

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

EXE_NAME = "nightreign.exe"

# Both AOBs resolved so far are the x64 `mov reg, [rip+disp32]` shape (7 bytes:
# opcode+modrm at [0:3), disp32 at [3:7)) - the pointer *slot* address is
# `match_addr + 7 + signed_disp32`, and that slot holds the live object address.
GAMEMAN_AOB = "48 8B 05 ?? ?? ?? ?? 83 B8 ?? ?? ?? ?? 00 ?? ?? ?? ?? ?? ?? 48 8D 4C 24"
GAMEDATAMAN_AOB = "48 8B 0D ?? ?? ?? ?? F3 48 0F 2C C0"

# Same pointer-slot shape as the two above, but the `mov reg,[rip+disp32]` instruction isn't at
# the start of the match - it starts MAPITEMMAN_AOB_OFFSET bytes in (ported from
# worlds/nightreign/memory_offsets.py's production copy of the same AOB/offset).
MAPITEMMAN_AOB = "48 8B C8 E8 ?? ?? ?? ?? 0F 28 00 66 0F 7F 44 24 50"
MAPITEMMAN_AOB_OFFSET = 0x11

# Same pointer-slot shape as GAMEMAN_AOB/GAMEDATAMAN_AOB (offset 0), ported from
# worlds/nightreign/memory_offsets.py. Unlike those two, WorldChrMan's live object address changes
# across scenes (re-walk on every read, don't cache) - this is where entity/enemy data would live,
# unlike GameDataMan/MapItemMan which turned out to be reward/pickup-focused.
WORLDCHRMAN_AOB = "48 8B 05 ?? ?? ?? ?? 0F 28 F1 48 85 C0"

# Same zero-offset pointer-slot shape, ported from the user's own CE table (not previously in
# game_data.py/memory_reader.py - new for the POI-completion spike). Ruled out for this purpose:
# a controlled trash-mob-kill negative control showed this manager's busy region reacts to any
# nearby combat generically, not specifically to POI completion (see roadmap memory).
FIELDAREA_AOB = "48 8B 05 ?? ?? ?? ?? 48 85 C0 ?? ?? ?? ?? ?? ?? 4C 8B 68"

# Zero-offset pointer-slot shape, ported from the user's own CE table. Owns the UI popup-banner
# system (a working CE script calls a "popupMessageCall" function with this manager's pointer plus
# an eventId to trigger banners like "Demigod felled"/"Objective Achieved") - candidate for where a
# POI-clear banner's eventId might be readable passively, since banners fire once per encounter
# regardless of how many entities were involved (unlike per-entity signals).
MENUMAN_AOB = "48 8B 0D ?? ?? ?? ?? 83 79 48 00 ?? ?? ?? ?? ?? ?? 49 8B 85 B8 01 00 00 48 8B 88 88 00 00 00 E8"

AOB_TARGETS = {
    "gameman": GAMEMAN_AOB,
    "gamedataman": GAMEDATAMAN_AOB,
    "mapitemman": MAPITEMMAN_AOB,
    "worldchrman": WORLDCHRMAN_AOB,
    "fieldarea": FIELDAREA_AOB,
    "menuman": MENUMAN_AOB,
}

AOB_OFFSETS = {
    "mapitemman": MAPITEMMAN_AOB_OFFSET,
}


class PROCESSENTRY32(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", ctypes.c_char * 260),
    ]


class MODULEENTRY32(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("th32ModuleID", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("GlblcntUsage", wintypes.DWORD),
        ("ProccntUsage", wintypes.DWORD),
        ("modBaseAddr", ctypes.POINTER(ctypes.c_byte)),
        ("modBaseSize", wintypes.DWORD),
        ("hModule", wintypes.HMODULE),
        ("szModule", ctypes.c_char * 256),
        ("szExePath", ctypes.c_char * 260),
    ]


kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
kernel32.Process32First.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32)]
kernel32.Process32First.restype = wintypes.BOOL
kernel32.Process32Next.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32)]
kernel32.Process32Next.restype = wintypes.BOOL
kernel32.Module32First.argtypes = [wintypes.HANDLE, ctypes.POINTER(MODULEENTRY32)]
kernel32.Module32First.restype = wintypes.BOOL
kernel32.Module32Next.argtypes = [wintypes.HANDLE, ctypes.POINTER(MODULEENTRY32)]
kernel32.Module32Next.restype = wintypes.BOOL
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.ReadProcessMemory.argtypes = [
    wintypes.HANDLE,
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.c_size_t,
    ctypes.POINTER(ctypes.c_size_t),
]
kernel32.ReadProcessMemory.restype = wintypes.BOOL
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL


def find_pid(exe_name=EXE_NAME):
    snapshot = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snapshot == wintypes.HANDLE(-1).value:
        raise OSError("CreateToolhelp32Snapshot (process) failed")
    entry = PROCESSENTRY32()
    entry.dwSize = ctypes.sizeof(PROCESSENTRY32)
    try:
        if kernel32.Process32First(snapshot, ctypes.byref(entry)):
            while True:
                name = entry.szExeFile.decode(errors="ignore")
                if name.lower() == exe_name.lower():
                    return entry.th32ProcessID
                if not kernel32.Process32Next(snapshot, ctypes.byref(entry)):
                    break
        return None
    finally:
        kernel32.CloseHandle(snapshot)


def find_module(pid, module_name=EXE_NAME):
    snapshot = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, pid)
    if snapshot == wintypes.HANDLE(-1).value:
        raise OSError("CreateToolhelp32Snapshot (module) failed - try running as the same elevation level as the game")
    entry = MODULEENTRY32()
    entry.dwSize = ctypes.sizeof(MODULEENTRY32)
    try:
        if kernel32.Module32First(snapshot, ctypes.byref(entry)):
            while True:
                name = entry.szModule.decode(errors="ignore")
                if name.lower() == module_name.lower():
                    base = ctypes.cast(entry.modBaseAddr, ctypes.c_void_p).value
                    return base, entry.modBaseSize
                if not kernel32.Module32Next(snapshot, ctypes.byref(entry)):
                    break
        return None
    finally:
        kernel32.CloseHandle(snapshot)


def read_bytes(h_process, address, size):
    buffer = ctypes.create_string_buffer(size)
    bytes_read = ctypes.c_size_t(0)
    ok = kernel32.ReadProcessMemory(h_process, ctypes.c_void_p(address), buffer, size, ctypes.byref(bytes_read))
    if not ok or bytes_read.value != size:
        raise OSError(f"ReadProcessMemory failed at {address:#x} (err={ctypes.get_last_error()})")
    return buffer.raw


def aob_to_regex(pattern):
    parts = pattern.split()
    chunks = []
    for p in parts:
        if p in ("??", "?"):
            chunks.append(b".")
        else:
            chunks.append(re.escape(bytes.fromhex(p)))
    return re.compile(b"".join(chunks), re.DOTALL)


def open_process(pid):
    h_process = kernel32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, pid)
    if not h_process:
        raise OSError(f"OpenProcess failed (err={ctypes.get_last_error()})")
    return h_process


def resolve_pointer_slot(h_process, module_base, module_size, aob_pattern, offset=0):
    """Return the pointer-slot address for a `mov reg,[rip+disp32]`-shaped AOB
    (module_base/module_size from find_module(); slot holds the live object addr,
    re-read on every access rather than cached, per every other reader in this repo).
    `offset` shifts the match address forward before the RIP math, for AOBs like
    MAPITEMMAN_AOB where the mov instruction isn't at the start of the match."""
    module_bytes = read_bytes(h_process, module_base, module_size)
    regex = aob_to_regex(aob_pattern)
    match = regex.search(module_bytes)
    if not match:
        raise LookupError("AOB pattern not found in module - build/version likely changed")
    match_addr = module_base + match.start() + offset
    disp = struct.unpack_from("<i", module_bytes, match.start() + offset + 3)[0]
    return match_addr + 7 + disp


def resolve_pid_module_slot(aob_pattern, exe_name=EXE_NAME, offset=0):
    """Convenience wrapper: find the process/module and resolve a pointer slot in
    one call. Returns (h_process, pointer_slot). Caller owns closing h_process."""
    pid = find_pid(exe_name)
    if pid is None:
        raise LookupError(f"Could not find a running process named {exe_name}")
    module = find_module(pid, exe_name)
    if module is None:
        raise LookupError(f"Could not find module {exe_name} within its own process (unexpected)")
    module_base, module_size = module
    h_process = open_process(pid)
    try:
        pointer_slot = resolve_pointer_slot(h_process, module_base, module_size, aob_pattern, offset=offset)
    except Exception:
        kernel32.CloseHandle(h_process)
        raise
    return h_process, pointer_slot
