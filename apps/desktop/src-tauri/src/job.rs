//! Windows ownership boundary. The unnamed job handle is never inherited by the child.
use std::io;
use std::mem::size_of;
use std::os::windows::io::{AsRawHandle, FromRawHandle, OwnedHandle};
use std::process::Child;
use windows_sys::Win32::System::JobObjects::{
    AssignProcessToJobObject, CreateJobObjectW, JOB_OBJECT_LIMIT_BREAKAWAY_OK,
    JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE, JOBOBJECT_EXTENDED_LIMIT_INFORMATION,
    JobObjectExtendedLimitInformation, SetInformationJobObject, TerminateJobObject,
};

pub struct ProcessJob(OwnedHandle);

impl ProcessJob {
    pub fn new() -> io::Result<Self> {
        // SAFETY: null security attributes create a non-inheritable, unnamed job.
        let handle = unsafe { CreateJobObjectW(std::ptr::null(), std::ptr::null()) };
        if handle.is_null() {
            return Err(io::Error::last_os_error());
        }
        // SAFETY: ownership of the newly created handle transfers exactly once.
        let owned = unsafe { OwnedHandle::from_raw_handle(handle) };
        // SAFETY: this Win32 POD structure accepts zero initialization.
        let mut limits: JOBOBJECT_EXTENDED_LIMIT_INFORMATION = unsafe { std::mem::zeroed() };
        // Ordinary children stay owned. Explicit user-launched VLC may request
        // CREATE_BREAKAWAY_FROM_JOB so closing MediaMark never kills the player.
        limits.BasicLimitInformation.LimitFlags =
            JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE | JOB_OBJECT_LIMIT_BREAKAWAY_OK;
        // SAFETY: handle is live; the structure pointer and size match the info class.
        let result = unsafe {
            SetInformationJobObject(
                owned.as_raw_handle(),
                JobObjectExtendedLimitInformation,
                &limits as *const _ as *const _,
                size_of::<JOBOBJECT_EXTENDED_LIMIT_INFORMATION>() as u32,
            )
        };
        if result == 0 {
            return Err(io::Error::last_os_error());
        }
        Ok(Self(owned))
    }

    pub fn assign(&self, child: &Child) -> io::Result<()> {
        // SAFETY: both handles stay live throughout this call. No credentials are sent
        // until assignment succeeds; the sidecar cannot start work before bootstrap.
        if unsafe { AssignProcessToJobObject(self.0.as_raw_handle(), child.as_raw_handle()) } == 0 {
            return Err(io::Error::last_os_error());
        }
        Ok(())
    }

    pub fn terminate(&self) {
        // SAFETY: the job handle is live and includes only this supervisor's child tree.
        unsafe {
            TerminateJobObject(self.0.as_raw_handle(), 1);
        }
    }
}
