// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

//! The process-level system calls that std does not offer safely: an exit status in place of an abort where memory runs out
//! ([`exit_where_memory_ran_out`]), no huge pages ([`no_huge_pages`]), an exit that runs nothing more ([`exit_now`]), and two
//! questions about processes. Each unsafe block carries its safety argument; nothing here touches antt's own data.
#![allow(unsafe_code)]
#![deny(unsafe_op_in_unsafe_fn, clippy::undocumented_unsafe_blocks)]

/// End this process NOW with `code`: no destructors, no atexit handlers, no flushing beyond what
/// the caller did. For a thread that must end the whole process (the watcher of what the process holds).
pub fn exit_now(code: u8) -> ! {
    // SAFETY: _exit never returns and touches no Rust state.
    unsafe { antt_platform::_exit(i32::from(code)) }
}

/// Install `handler` for `sig` (SIG_IGN, SIG_DFL or a function), asserting in debug builds that the
/// kernel accepted it.
fn set_signal(sig: antt_platform::c_int, handler: antt_platform::sighandler_t) {
    // SAFETY: signal(2) with a valid disposition; installing one has no memory preconditions
    // (what a HANDLER may do is argued where the handler is defined).
    let previous = unsafe { antt_platform::signal(sig, handler) };
    debug_assert_ne!(previous, antt_platform::SIG_ERR, "signal({sig}) refused");
}

/// From now on, a thread that aborts the process while its `errno` says "out of memory" writes `says` to standard error
/// and ends the process with status `code`, where the process would die of SIGABRT (a shell shows that as 134).
///
/// Where code that cannot go on without memory is refused it (a `Vec` that grows, a `Box`, a `String`), Rust prints
/// "memory allocation of N bytes failed" and aborts. Stable Rust offers no hook there, so the abort's signal is caught.
/// `abort(3)` raises it on the thread that calls it. What tells this abort from another is that thread's `errno`: the
/// system call that refused the allocator memory left ENOMEM there, and between the refusal and the abort Rust as a
/// rule only writes its line. To look at each allocation's result instead can be made exact, and was measured: about one
/// instruction in a hundred more, in every run.
///
/// Any other abort kills the process by the signal, as before: a bug in the program, a SIGABRT sent from outside.
///
/// The test is not exact, either way. It can miss: if Rust's line cannot be written (standard error is closed, or its
/// reader has gone), or Rust prints a backtrace after it (RUST_BACKTRACE is set), or the allocator refuses a size without asking the system, `errno` says something else, and the
/// process dies of the signal as before. And it can take too much: `errno` keeps its value until something else on the
/// thread sets it, so an abort after a refusal that the thread recovered from (a `try_reserve` that failed) is taken
/// for want of memory if nothing has set it in between. Rust's own line above `says`, or its absence, still tells the
/// two apart.
///
/// Forked children inherit the handler, and the forking thread's `errno`. Call it once; a second call changes nothing.
pub fn exit_where_memory_ran_out(code: u8, says: &'static str) {
    static ENDS: std::sync::OnceLock<(u8, &'static str)> = std::sync::OnceLock::new();
    if ENDS.set((code, says)).is_err() {
        return;
    }
    extern "C" fn on_abort(_: antt_platform::c_int) {
        // (it reads the calling thread's errno and allocates nothing)
        let refused = std::io::Error::last_os_error().raw_os_error() == Some(antt_platform::ENOMEM);
        if refused && let Some((code, says)) = ENDS.get() {
            // SAFETY: write and _exit are async-signal-safe (OnceLock::get is an acquire load of an initialized
            // cell); `says` is a static string, read for its own length; _exit never returns.
            unsafe {
                antt_platform::write(2, says.as_ptr().cast(), says.len());
                antt_platform::_exit(i32::from(*code));
            }
        }
        // SAFETY: signal and raise are async-signal-safe. The signal takes its default course.
        unsafe {
            antt_platform::signal(antt_platform::SIGABRT, antt_platform::SIG_DFL);
            antt_platform::raise(antt_platform::SIGABRT);
        }
    }
    set_signal(
        antt_platform::SIGABRT,
        on_abort as extern "C" fn(antt_platform::c_int) as antt_platform::sighandler_t,
    );
}

/// From now on the system gives this process no transparent huge pages, even where its allocator asks for them.
/// Children inherit this. Where the system refuses the call, or is not Linux, nothing changes.
pub fn no_huge_pages() {
    #[cfg(target_os = "linux")]
    {
        let (on, unused): (antt_platform::c_ulong, antt_platform::c_ulong) = (1, 0);
        // SAFETY: the call takes and returns plain numbers and touches no memory of ours.
        unsafe { antt_platform::prctl(antt_platform::PR_SET_THP_DISABLE, on, unused, unused, unused) };
    }
}

/// Whether another process group is in the foreground of standard error's terminal.
pub fn is_a_background_job() -> bool {
    // SAFETY: both calls take and return plain numbers and touch no memory of ours.
    let (in_front, own) = unsafe { (antt_platform::tcgetpgrp(antt_platform::STDERR_FILENO), antt_platform::getpgrp()) };
    in_front != -1 && in_front != own
}

/// Whether a process with this id exists right now (`kill(pid, 0)`: no signal is sent). A process
/// of another user's counts as existing (EPERM).
pub fn pid_alive(pid: u32) -> bool {
    let Ok(pid) = antt_platform::pid_t::try_from(pid) else {
        return false;
    };
    if pid <= 0 {
        return false;
    }
    // SAFETY: kill with signal 0 performs only the existence and permission check.
    let r = unsafe { antt_platform::kill(pid, 0) };
    r == 0 || std::io::Error::last_os_error().raw_os_error() == Some(antt_platform::EPERM)
}

/// From now on, a fault the process cannot handle (an access violation, a bad instruction) prints
/// the return addresses of its stack to standard error, one `antt-fault 0x...` line each, and ends
/// with status 139. Addresses, not names: this runs inside the fault, where allocating is not
/// allowed. `addr2line -e antt.exe <address>` says which line each is.
///
/// Where the system has no such hook, or is not Windows, nothing changes.
#[cfg(windows)]
static BASE: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);

#[cfg(windows)]
pub fn report_faults() {
    type Handler = unsafe extern "system" fn(*mut ExceptionPointers) -> i32;
    // SAFETY: declared from the platform ABI; each call takes plain numbers and a pointer.
    // `SetUnhandledExceptionFilter` is in kernel32; the walk itself is ntdll's, because the
    // kernel32 import library does not export `CaptureStackBackTrace` (it lives in kernelbase,
    // which is not linked).
    #[link(name = "kernel32")]
    unsafe extern "system" {
        fn SetUnhandledExceptionFilter(handler: Option<Handler>) -> Option<Handler>;
        fn GetModuleHandleW(name: *const u16) -> *mut core::ffi::c_void;
    }
    #[link(name = "ntdll")]
    unsafe extern "system" {
        fn RtlCaptureStackBackTrace(
            frames_to_skip: u32,
            frames_to_capture: u32,
            back_trace: *mut *mut core::ffi::c_void,
            back_trace_hash: *mut u32,
        ) -> u16;
    }
    // The two pointers an EXCEPTION_POINTERS holds; only the record is needed, and only
    // the two words of it that say what happened.
    #[repr(C)]
    struct ExceptionPointers {
        record: *mut ExceptionRecord,
        context: *mut core::ffi::c_void,
    }
    #[repr(C)]
    struct ExceptionRecord {
        code: u32,
        flags: u32,
        next: *mut ExceptionRecord,
        address: *mut core::ffi::c_void,
    }
    unsafe extern "system" fn on_fault(info: *mut ExceptionPointers) -> i32 {
        // The faulting address, before anything else: a backtrace taken here is the
        // handler's own stack, not the one that broke.
        let (mut faulting, mut code) = (0usize, 0u32);
        // SAFETY: `info` is the system's; both fields are read as plain words.
        if !info.is_null() {
            let rec = unsafe { (*info).record };
            if !rec.is_null() {
                // SAFETY: same, and the two fields are the first four words.
                unsafe {
                    faulting = (*rec).address as usize;
                    code = (*rec).code;
                }
            }
        }
        let mut line = *b"antt: fault 0x00000000, at 0x0000000000000000
";
        for i in 0..8 {
            let nibble = ((code >> (28 - i * 4)) & 0xf) as u8;
            line[12 + i] = if nibble < 10 { b'0' + nibble } else { b'a' + nibble - 10 };
        }
        for i in 0..16 {
            let nibble = ((faulting >> (60 - i * 4)) & 0xf) as u8;
            line[24 + i] = if nibble < 10 { b'0' + nibble } else { b'a' + nibble - 10 };
        }
        // SAFETY: write takes a valid pointer and length and touches nothing else.
        unsafe { antt_platform::write(2, line.as_ptr().cast(), line.len()) };
        const DEPTH: usize = 64;
        let mut frames = [core::ptr::null_mut(); DEPTH];
        // SAFETY: writes at most DEPTH pointers into `frames`, which has room for exactly that.
        let n = unsafe { RtlCaptureStackBackTrace(1, DEPTH as u32, frames.as_mut_ptr(), std::ptr::null_mut()) };
        // Read, not asked for: `GetModuleHandleW` takes the loader lock and may allocate, and a
        // fault handler must do neither — doing it here faulted a second time, which is what
        // made the first capture look like it had died in its own frame.
        let base = BASE.load(std::sync::atomic::Ordering::Relaxed);
        let mut head = *b"antt: a fault; image base 0x0000000000000000; the stack, newest first:\n";
        for i in 0..16 {
            let nibble = ((base >> (60 - i * 4)) & 0xf) as u8;
            head[31 + i] = if nibble < 10 { b'0' + nibble } else { b'a' + nibble - 10 };
        }
        // SAFETY: write takes a valid pointer and length and touches nothing else.
        unsafe { antt_platform::write(2, head.as_ptr().cast(), head.len()) };
        for frame in frames.iter().take(n as usize) {
            // Hex by hand: `format!` allocates, and a fault handler may not — it faulted again when
            // it did, and printed the stack instead of the code addresses.
            let mut line = *b"antt-fault 0x0000000000000000\n";
            let bits = *frame as usize;
            for i in 0..16 {
                let nibble = ((bits >> (60 - i * 4)) & 0xf) as u8;
                line[13 + i] = if nibble < 10 { b'0' + nibble } else { b'a' + nibble - 10 };
            }
            // SAFETY: write takes a valid pointer and length and touches nothing else.
            unsafe { antt_platform::write(2, line.as_ptr().cast(), line.len()) };
        }
        // SAFETY: _exit never returns and touches no Rust state.
        unsafe { antt_platform::_exit(139) }
    }
    // SAFETY: a null name means this module; nothing is written.
    BASE.store(unsafe { GetModuleHandleW(std::ptr::null()) } as usize, std::sync::atomic::Ordering::Relaxed);
    // SAFETY: installing a filter takes a function pointer and returns the previous one.
    unsafe { SetUnhandledExceptionFilter(Some(on_fault)) };
}

/// Where the system has no such hook, nothing changes.
#[cfg(not(windows))]
pub fn report_faults() {}
