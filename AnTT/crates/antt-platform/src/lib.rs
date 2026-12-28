// Copyright 2026 AnTT PBC
// SPDX-License-Identifier: Apache-2.0

//! The platform calls antt makes, behind one name.
//!
//! On unix this is `libc` itself. On Windows it is the Win32 equivalent of the small subset antt
//! uses, so the rest of the tree keeps writing `antt_platform::mmap` and so on.
//!
//! What Windows does differently, and how it is met:
//! - `mmap` is `VirtualAlloc`. `MAP_FIXED_NOREPLACE` becomes "reserve at this address or fail",
//!   which is what `VirtualAlloc` does with a non-null address.
//! - `munmap` is `VirtualFree(MEM_RELEASE)`.
//! - `mprotect` is `VirtualProtect`.
//! - `madvise(DONTNEED/FREE)` has no direct equivalent; the pages are zeroed, which is what
//!   "pages that read as zero once they are given back" asks of them. `MADV_POPULATE_WRITE`
//!   is a no-op: Windows commits on first touch anyway.
//! - `getrlimit` always reports infinity: Windows has no address-space limit to report.
//! - `signal`/`raise` are the C runtime's, so `abort()` still reaches the handler.
//! - `kill(pid, 0)` is `OpenProcess`.
//! - `getpgrp`/`tcgetpgrp` have no meaning; a Windows console process is never a background job.

#![cfg_attr(windows, feature(windows_by_handle))]
#![allow(unsafe_code)]
#![allow(non_camel_case_types)]
#![allow(clippy::undocumented_unsafe_blocks)]
#![allow(clippy::missing_safety_doc)]

#[cfg(unix)]
pub use ::libc::*;

/// `read_at` without moving the file position. On unix this is `std`'s own `FileExt`; on Windows
/// it is `seek_read`, which reads at an offset in one call.
#[cfg(unix)]
pub use std::os::unix::fs::FileExt;

#[cfg(windows)]
pub trait FileExt {
    /// Read at `at` without moving the file position; returns how many bytes came.
    fn read_at(&self, to: &mut [u8], at: usize) -> std::io::Result<usize>;

    /// Read exactly `to.len()` bytes at `at`, or fail.
    fn read_exact_at(&self, mut to: &mut [u8], mut at: u64) -> std::io::Result<()> {
        while !to.is_empty() {
            let n = self.read_at(to, at as usize)?;
            if n == 0 {
                return Err(std::io::Error::from(std::io::ErrorKind::UnexpectedEof));
            }
            at += n as u64;
            to = &mut to[n..];
        }
        Ok(())
    }
}

#[cfg(windows)]
impl FileExt for std::fs::File {
    fn read_at(&self, to: &mut [u8], at: usize) -> std::io::Result<usize> {
        std::os::windows::fs::FileExt::seek_read(self, to, at as u64)
    }
}

/// How many names the file has. A file with more than one must keep its inode: writing in
/// place is the only way, since renaming a new file over one name leaves the others behind.
#[cfg(unix)]
pub fn link_count(md: &std::fs::Metadata) -> u64 {
    use std::os::unix::fs::MetadataExt as _;
    md.nlink()
}

#[cfg(windows)]
pub fn link_count(md: &std::fs::Metadata) -> u64 {
    use std::os::windows::fs::MetadataExt as _;
    u64::from(md.number_of_links().unwrap_or(1))
}

/// Give the file the owner and group of the file it replaces. A no-op where they do not exist.
#[cfg(unix)]
pub fn keep_owner(file: &std::fs::File, md: &std::fs::Metadata) -> std::io::Result<()> {
    use std::os::unix::fs::MetadataExt as _;
    use std::os::unix::io::AsRawFd as _;
    // SAFETY: the descriptor is the file's, and fchown writes nothing of ours.
    let rc = unsafe { libc::fchown(file.as_raw_fd(), md.uid(), md.gid()) };
    if rc == 0 {
        Ok(())
    } else {
        Err(std::io::Error::last_os_error())
    }
}

#[cfg(windows)]
pub fn keep_owner(_file: &std::fs::File, _md: &std::fs::Metadata) -> std::io::Result<()> {
    Ok(())
}

/// What tells two opens of one file apart: the device and the inode on unix, the volume and the
/// file index on Windows.
#[cfg(unix)]
pub fn file_number(md: &std::fs::Metadata) -> (u64, u64) {
    use std::os::unix::fs::MetadataExt as _;
    (md.dev(), md.ino())
}

#[cfg(windows)]
pub fn file_number(md: &std::fs::Metadata) -> (u64, u64) {
    use std::os::windows::fs::MetadataExt as _;
    (
        u64::from(md.volume_serial_number().unwrap_or(0)),
        md.file_index().unwrap_or(0),
    )
}

#[cfg(windows)]
mod win {
    use std::ffi::c_void;
    use std::sync::OnceLock;

    pub type c_int = i32;
    pub type c_uint = u32;
    pub type c_long = i64;
    pub type c_ulong = u32;
    pub type pid_t = i32;
    pub type sighandler_t = usize;

    #[repr(C)]
    #[derive(Clone, Copy)]
    pub struct rlimit {
        pub rlim_cur: u64,
        pub rlim_max: u64,
    }

    pub const RLIM_INFINITY: u64 = u64::MAX;
    pub const RLIMIT_AS: c_int = 0;
    pub const RLIMIT_DATA: c_int = 1;
    pub const _SC_PAGESIZE: c_int = 0;

    pub const PROT_NONE: c_int = 0;
    pub const PROT_READ: c_int = 1;
    pub const PROT_WRITE: c_int = 2;

    pub const MAP_PRIVATE: c_int = 0x02;
    pub const MAP_ANON: c_int = 0x20;
    pub const MAP_ANONYMOUS: c_int = 0x20;
    pub const MAP_NORESERVE: c_int = 0x4000;
    pub const MAP_FIXED_NOREPLACE: c_int = 0x10_0000;

    pub const MADV_DONTNEED: c_int = 4;
    pub const MADV_FREE: c_int = 8;
    pub const MADV_POPULATE_WRITE: c_int = 23;

    /// `ERROR_NOT_ENOUGH_MEMORY`, what `VirtualAlloc` leaves behind.
    pub const ENOMEM: c_int = 8;
    /// `ERROR_ACCESS_DENIED`, what `OpenProcess` leaves behind for another user's process.
    pub const EPERM: c_int = 5;

    /// MSVC's SIGABRT, not Linux's 6.
    pub const SIGABRT: c_int = 22;
    pub const SIG_DFL: sighandler_t = 0;
    pub const SIG_ERR: sighandler_t = usize::MAX;
    pub const STDERR_FILENO: c_int = 2;
    pub const PR_SET_THP_DISABLE: c_int = 41;

    pub const MAP_FAILED: *mut c_void = -1isize as *mut c_void;

    const PAGE_NOACCESS: u32 = 0x01;
    const PAGE_READWRITE: u32 = 0x04;
    const MEM_COMMIT: u32 = 0x1000;
    const MEM_RESERVE: u32 = 0x2000;
    const MEM_RELEASE: u32 = 0x8000;
    const PROCESS_QUERY_LIMITED_INFORMATION: u32 = 0x1000;

    unsafe extern "system" {
        fn VirtualAlloc(
            address: *mut c_void,
            size: usize,
            kind: u32,
            protect: u32,
        ) -> *mut c_void;
        fn VirtualFree(address: *mut c_void, size: usize, kind: u32) -> i32;
        fn VirtualProtect(
            address: *mut c_void,
            size: usize,
            protect: u32,
            old: *mut u32,
        ) -> i32;
        fn OpenProcess(access: u32, inherit: i32, pid: u32) -> *mut c_void;
        fn CloseHandle(handle: *mut c_void) -> i32;
        fn ExitProcess(code: u32) -> !;
        fn GetCurrentProcess() -> *mut c_void;
        fn AddVectoredExceptionHandler(first: u32, handler: Option<unsafe extern "system" fn(*mut ExceptionPointers) -> i32>) -> *mut c_void;
    }

    #[link(name = "psapi")]
    unsafe extern "system" {
        fn GetProcessMemoryInfo(
            process: *mut c_void,
            counters: *mut ProcessMemoryCounters,
            size: u32,
        ) -> i32;
    }

    #[link(name = "kernel32")]
    unsafe extern "system" {
        fn GlobalMemoryStatusEx(status: *mut MemoryStatusEx) -> i32;
    }

    unsafe extern "C" {
        #[link_name = "signal"]
        fn crt_signal(signum: c_int, handler: sighandler_t) -> sighandler_t;
        #[link_name = "raise"]
        fn crt_raise(sig: c_int) -> c_int;
        fn _write(fd: c_int, buf: *const c_void, count: u32) -> c_int;
    }

    fn protection(prot: c_int) -> u32 {
        if prot == PROT_NONE {
            PAGE_NOACCESS
        } else {
            PAGE_READWRITE
        }
    }

    /// Mappings large enough to be reserved whole and committed a chunk at a time, as they are
    /// touched. antt asks for several GiB at once (a session's term arena, the globals table) and
    /// on Linux `MAP_NORESERVE` makes that free; Windows charges commit for every committed page,
    /// so without this the process dies at startup on a machine whose commit limit is small.
    mod demand {
        use super::{MEM_COMMIT, PAGE_READWRITE, VirtualAlloc};
        use std::ffi::c_void;
        use std::sync::{Mutex, OnceLock};

        /// How much is committed at a time. Large enough that the exception is rare, small enough
        /// that a mapping nobody touches costs nothing.
        const CHUNK: usize = 1 << 20;

        struct Range {
            start: usize,
            end: usize,
            /// Whether a touch may commit it. A `PROT_NONE` reservation must fault until
            /// `mprotect` says otherwise, so its pages are committed only there.
            writable: bool,
        }

        fn ranges() -> &'static Mutex<Vec<Range>> {
            static RANGES: OnceLock<Mutex<Vec<Range>>> = OnceLock::new();
            RANGES.get_or_init(|| Mutex::new(Vec::new()))
        }

        pub fn add(start: usize, len: usize, writable: bool) {
            let mut all = ranges().lock().unwrap_or_else(|it| it.into_inner());
            all.push(Range { start, end: start + len, writable });
        }

        pub fn remove(start: usize) {
            let mut all = ranges().lock().unwrap_or_else(|it| it.into_inner());
            all.retain(|it| it.start != start);
        }

        /// Mark the pages of `at..at+len` writable without committing them. A touch
        /// commits one chunk, so a mapping nobody writes costs nothing. See `mprotect`.
        pub fn widen(at: usize, len: usize) -> bool {
            let mut all = ranges().lock().unwrap_or_else(|it| it.into_inner());
            let mut found = false;
            for it in all.iter_mut() {
                if at < it.end && at.saturating_add(len) > it.start {
                    it.writable = true;
                    found = true;
                }
            }
            found
        }

        /// Whether `at` lies in a mapping that is committed on demand.
        pub fn holds(at: usize) -> bool {
            let all = ranges().lock().unwrap_or_else(|it| it.into_inner());
            all.iter().any(|it| at >= it.start && at < it.end)
        }

        /// Commit the chunk that holds `at`. Called from the exception handler, so it must not
        /// panic and must leave the range table consistent.
        pub fn commit(at: usize) -> bool {
            commit_span(at, 4096, true)
        }

        /// Commit the pages of `at..at+len`. `only_writable`: refuse a range that was reserved
        /// `PROT_NONE`, whose faults are meant to be seen.
        pub fn commit_span(at: usize, len: usize, only_writable: bool) -> bool {
            let (start, end) = {
                let all = ranges().lock().unwrap_or_else(|it| it.into_inner());
                match all.iter().find(|it| at >= it.start && at < it.end) {
                    Some(it) if !only_writable || it.writable => (it.start, it.end),
                    _ => return false,
                }
            };
            let from = (at & !(CHUNK - 1)).max(start);
            let to = (from + CHUNK).max((at + len).min(end)).min(end);
            unsafe {
                !VirtualAlloc(from as *mut c_void, to - from, MEM_COMMIT, PAGE_READWRITE).is_null()
            }
        }
    }

    /// `mmap` with `MAP_PRIVATE | MAP_ANON`, and optionally `MAP_FIXED_NOREPLACE` when `address`
    /// is not null. The file descriptor and offset are ignored: antt only maps anonymous memory.
    ///
    /// A large mapping is reserved whole and committed a chunk at a time, as it is touched: see
    /// [`demand`]. A `PROT_NONE` mapping is never committed by a touch — its whole point is that
    /// touching it faults until `mprotect` says otherwise — so it is committed there.
    pub unsafe fn mmap(
        address: *mut c_void,
        length: usize,
        prot: c_int,
        _flags: c_int,
        _fd: c_int,
        _offset: i64,
    ) -> *mut c_void {
        let lazy = length >= (16 << 20);
        let kind = if lazy {
            MEM_RESERVE
        } else {
            MEM_RESERVE | MEM_COMMIT
        };
        let p = unsafe { VirtualAlloc(address, length, kind, protection(prot)) };
        if p.is_null() {
            return MAP_FAILED;
        }
        // VirtualAlloc either puts the mapping at the address it was given or fails; it never
        // returns somewhere else. The check keeps that explicit.
        if !address.is_null() && p != address {
            unsafe { VirtualFree(p, 0, MEM_RELEASE) };
            return MAP_FAILED;
        }
        if lazy {
            install_handler();
            demand::add(p as usize, length, prot != PROT_NONE);
        }
        p
    }

    pub unsafe fn munmap(address: *mut c_void, _length: usize) -> c_int {
        demand::remove(address as usize);
        if unsafe { VirtualFree(address, 0, MEM_RELEASE) } != 0 {
            0
        } else {
            -1
        }
    }

    pub unsafe fn mprotect(address: *mut c_void, length: usize, prot: c_int) -> c_int {
        // Widening a mapping that is committed on demand must not commit it, and that is what
        // this used to do. antt-appendvec moves its writable frontier in 64 MB steps, so every
        // time a vector outgrew its frontier this charged for 64 MB of pages -- whether or not a
        // byte of them was ever written. A few hundred of those is several GiB, and on a machine
        // with no page file that ended the process at a program size the same code coped with on
        // Linux, where mprotect commits nothing.
        //
        // So the range is only marked writable. A touch faults, the handler commits one chunk,
        // and the instruction is retried. A PROT_NONE mapping still commits and protects as it
        // did, because the whole point of one is that a touch faults.
        if demand::holds(address as usize) && prot != PROT_NONE && length > 0 {
            return if demand::widen(address as usize, length) { 0 } else { -1 };
        }
        if demand::holds(address as usize) {
            let mut at = address as usize;
            let end = at + length;
            while at < end {
                if !demand::commit_span(at, 4096, false) {
                    return -1;
                }
                at = (at & !(4095)) + 4096;
            }
        }
        let mut old = 0u32;
        if unsafe { VirtualProtect(address, length, protection(prot), &mut old) } != 0 {
            0
        } else {
            -1
        }
    }

    pub unsafe fn madvise(address: *mut c_void, length: usize, advice: c_int) -> c_int {
        match advice {
            MADV_POPULATE_WRITE => 0,
            MADV_DONTNEED | MADV_FREE => {
                // (the pages are committed now, and zeroing is what a reader expects)
                if demand::holds(address as usize) {
                    let mut at = address as usize;
                    let end = at + length;
                    while at < end {
                        if !demand::commit(at) {
                            return -1;
                        }
                        at = (at & !(4095)) + 4096;
                    }
                }
                unsafe { std::ptr::write_bytes(address.cast::<u8>(), 0, length) };
                0
            }
            _ => 0,
        }
    }

    #[repr(C)]
    pub struct ProcessMemoryCounters {
        pub cb: u32,
        pub page_fault_count: u32,
        pub peak_working_set_size: usize,
        pub working_set_size: usize,
        pub quota_peak_paged_pool_usage: usize,
        pub quota_paged_pool_usage: usize,
        pub quota_peak_non_paged_pool_usage: usize,
        pub quota_non_paged_pool_usage: usize,
        pub pagefile_usage: usize,
        pub peak_pagefile_usage: usize,
    }

    #[repr(C)]
    pub struct MemoryStatusEx {
        pub length: u32,
        pub memory_load: u32,
        pub total_phys: u64,
        pub avail_phys: u64,
        pub total_page_file: u64,
        pub avail_page_file: u64,
        pub total_virtual: u64,
        pub avail_virtual: u64,
        pub avail_extended_virtual: u64,
    }

    /// What the process holds resident, in bytes.
    pub fn resident_bytes() -> Option<u64> {
        let mut counters = ProcessMemoryCounters {
            cb: std::mem::size_of::<ProcessMemoryCounters>() as u32,
            page_fault_count: 0,
            peak_working_set_size: 0,
            working_set_size: 0,
            quota_peak_paged_pool_usage: 0,
            quota_paged_pool_usage: 0,
            quota_peak_non_paged_pool_usage: 0,
            quota_non_paged_pool_usage: 0,
            pagefile_usage: 0,
            peak_pagefile_usage: 0,
        };
        // SAFETY: the struct is zeroed and its size is its own; the process handle is the
        // current process, which is always valid.
        let ok = unsafe {
            GetProcessMemoryInfo(
                GetCurrentProcess(),
                &mut counters,
                std::mem::size_of::<ProcessMemoryCounters>() as u32,
            )
        };
        (ok != 0).then_some(counters.working_set_size as u64)
    }

    /// The most the process has held resident, in bytes.
    pub fn peak_resident_bytes() -> Option<u64> {
        let mut counters = ProcessMemoryCounters {
            cb: std::mem::size_of::<ProcessMemoryCounters>() as u32,
            page_fault_count: 0,
            peak_working_set_size: 0,
            working_set_size: 0,
            quota_peak_paged_pool_usage: 0,
            quota_paged_pool_usage: 0,
            quota_peak_non_paged_pool_usage: 0,
            quota_non_paged_pool_usage: 0,
            pagefile_usage: 0,
            peak_pagefile_usage: 0,
        };
        // SAFETY: the struct is zeroed and its size is its own; the process handle is the
        // current process, which is always valid.
        let ok = unsafe {
            GetProcessMemoryInfo(
                GetCurrentProcess(),
                &mut counters,
                std::mem::size_of::<ProcessMemoryCounters>() as u32,
            )
        };
        (ok != 0).then_some(counters.peak_working_set_size as u64)
    }

    /// The machine's physical memory, in bytes.
    pub fn total_physical() -> Option<u64> {
        let mut status = MemoryStatusEx {
            length: std::mem::size_of::<MemoryStatusEx>() as u32,
            memory_load: 0,
            total_phys: 0,
            avail_phys: 0,
            total_page_file: 0,
            avail_page_file: 0,
            total_virtual: 0,
            avail_virtual: 0,
            avail_extended_virtual: 0,
        };
        // SAFETY: the struct is zeroed and its length is its own.
        let ok = unsafe { GlobalMemoryStatusEx(&mut status) };
        (ok != 0).then_some(status.total_phys)
    }

    /// The machine's available physical memory, in bytes.
    pub fn available_physical() -> Option<u64> {
        let mut status = MemoryStatusEx {
            length: std::mem::size_of::<MemoryStatusEx>() as u32,
            memory_load: 0,
            total_phys: 0,
            avail_phys: 0,
            total_page_file: 0,
            avail_page_file: 0,
            total_virtual: 0,
            avail_virtual: 0,
            avail_extended_virtual: 0,
        };
        // SAFETY: the struct is zeroed and its length is its own.
        let ok = unsafe { GlobalMemoryStatusEx(&mut status) };
        (ok != 0).then_some(status.avail_phys)
    }

    #[repr(C)]
    struct ExceptionRecord {
        code: u32,
        flags: u32,
        /// the record that caused this one, for a chain of exceptions
        record: *mut ExceptionRecord,
        address: *mut c_void,
        number_parameters: u32,
        information: [*mut c_void; 15],
    }

    #[repr(C)]
    struct ExceptionPointers {
        record: *mut ExceptionRecord,
        context: *mut c_void,
    }

    const EXCEPTION_ACCESS_VIOLATION: u32 = 0xC000_0005;
    const EXCEPTION_CONTINUE_EXECUTION: i32 = -1;
    const EXCEPTION_CONTINUE_SEARCH: i32 = 0;

    unsafe extern "system" fn on_fault(info: *mut ExceptionPointers) -> i32 {
        if info.is_null() {
            return EXCEPTION_CONTINUE_SEARCH;
        }
        // SAFETY: the system passes a valid EXCEPTION_POINTERS for the duration of the call.
        let record = unsafe { &*(*info).record };
        if record.code != EXCEPTION_ACCESS_VIOLATION {
            return EXCEPTION_CONTINUE_SEARCH;
        }
        let at = record.information[1] as usize;
        if demand::commit(at) {
            EXCEPTION_CONTINUE_EXECUTION
        } else {
            // The commit was refused: the process has no more commit to give. Letting the
            // fault go unhandled ends the process with a bare access violation and nothing
            // to read, which is what this used to do on a machine with no page file.
            let says: &[u8] = b"antt: out of committed memory: the system refused more pages (the usual cause is a small commit limit with no page file). Raise --memory-limit's complement or add a page file. This process stops here and reported nothing more.\n";
            // SAFETY: write and _exit are async-signal-safe; `says` is a static string.
            unsafe {
                super::write(2, says.as_ptr().cast(), says.len());
                super::_exit(3);
            }
        }
    }

    fn install_handler() {
        static ONCE: OnceLock<()> = OnceLock::new();
        ONCE.get_or_init(|| {
            // SAFETY: the handler takes no state and only commits pages of our own mappings.
            unsafe {
                AddVectoredExceptionHandler(1, Some(on_fault));
            }
        });
    }

    pub unsafe fn getrlimit(_resource: c_int, limit: *mut rlimit) -> c_int {
        // SAFETY: the caller passes a writable rlimit.
        unsafe {
            (*limit).rlim_cur = RLIM_INFINITY;
            (*limit).rlim_max = RLIM_INFINITY;
        }
        0
    }

    /// Windows pages are 4 KiB on every architecture antt builds for.
    pub unsafe fn sysconf(_name: c_int) -> c_long {
        4096
    }

    pub unsafe fn _exit(code: c_int) -> ! {
        unsafe { ExitProcess(code as u32) }
    }

    pub unsafe fn signal(signum: c_int, handler: sighandler_t) -> sighandler_t {
        unsafe { crt_signal(signum, handler) }
    }

    pub unsafe fn raise(sig: c_int) -> c_int {
        unsafe { crt_raise(sig) }
    }

    pub unsafe fn write(fd: c_int, buf: *const c_void, count: usize) -> isize {
        let written = unsafe { _write(fd, buf, count.min(u32::MAX as usize) as u32) };
        written as isize
    }

    pub unsafe fn kill(pid: pid_t, _sig: c_int) -> c_int {
        let Ok(pid) = u32::try_from(pid) else {
            return -1;
        };
        let handle = unsafe { OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, pid) };
        if handle.is_null() {
            -1
        } else {
            unsafe { CloseHandle(handle) };
            0
        }
    }

    /// A Windows console process is never a background job.
    pub unsafe fn getpgrp() -> pid_t {
        0
    }

    pub unsafe fn tcgetpgrp(_fd: c_int) -> pid_t {
        -1
    }

    /// No transparent huge pages to disable on Windows.
    pub unsafe fn prctl(
        _option: c_int,
        _arg2: c_ulong,
        _arg3: c_ulong,
        _arg4: c_ulong,
        _arg5: c_ulong,
    ) -> c_int {
        0
    }
}

#[cfg(windows)]
pub use win::*;
