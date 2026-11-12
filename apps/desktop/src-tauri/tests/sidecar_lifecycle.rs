#![cfg(all(windows, feature = "test-fixtures"))]
use mediamark_shell::supervisor::{LifecycleError, OwnedSidecar, STARTUP_TIMEOUT, StopOutcome};
use std::path::PathBuf;
use std::process::{Command, Stdio};
use std::time::{Duration, Instant};
use windows_sys::Win32::Foundation::CloseHandle;
use windows_sys::Win32::System::Threading::{
    GetExitCodeProcess, OpenProcess, PROCESS_QUERY_LIMITED_INFORMATION, PROCESS_TERMINATE,
    TerminateProcess,
};

struct TestDirectory(std::path::PathBuf);
impl TestDirectory {
    fn new() -> Self {
        let unique = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let path = std::env::temp_dir().join(format!(
            "mediamark-db-tests-{}-{unique}",
            std::process::id()
        ));
        std::fs::create_dir(&path).unwrap();
        Self(path)
    }
}
impl Drop for TestDirectory {
    fn drop(&mut self) {
        let resolved = self.0.canonicalize().unwrap();
        let root = std::env::temp_dir().canonicalize().unwrap();
        assert!(resolved.starts_with(&root) && resolved != root);
        assert!(
            resolved
                .file_name()
                .unwrap()
                .to_string_lossy()
                .starts_with("mediamark-db-tests-")
        );
        let deadline = Instant::now() + Duration::from_secs(5);
        loop {
            match std::fs::remove_dir_all(&resolved) {
                Ok(()) => break,
                Err(error)
                    if matches!(error.raw_os_error(), Some(32 | 33))
                        && Instant::now() < deadline =>
                {
                    // Windows may finish releasing file handles just after process termination.
                    std::thread::sleep(Duration::from_millis(20));
                }
                Err(error) if error.kind() == std::io::ErrorKind::NotFound => break,
                Err(error) => panic!("Remove owned isolated test data only: {error}"),
            }
        }
    }
}

fn frozen() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .join("binaries/mediamark-sidecar-x86_64-pc-windows-msvc.exe")
}

fn fixture(mode: &str) -> Command {
    let mut command = Command::new(env!("CARGO_BIN_EXE_sidecar-fixture"));
    command.arg(mode);
    command
}

fn alive(pid: u32) -> bool {
    // SAFETY: query-only process handle, closed exactly once; no foreign process mutation.
    unsafe {
        let handle = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, pid);
        if handle.is_null() {
            return false;
        }
        let mut code = 0;
        let result = GetExitCodeProcess(handle, &mut code);
        CloseHandle(handle);
        result != 0 && code == 259
    }
}

#[test]
fn frozen_sidecar_starts_and_stops_without_affecting_unrelated_process() {
    let mut sentinel = fixture("hang")
        .stdin(Stdio::piped())
        .stdout(Stdio::null())
        .spawn()
        .unwrap();
    // It is independently owned and blocked on input, outside the supervised job.
    let data = TestDirectory::new();
    let mut child =
        OwnedSidecar::start(&frozen(), STARTUP_TIMEOUT, &data.0).expect("Build sidecar first");
    let pid = child.id();
    assert!(alive(pid));
    assert_eq!(child.stop(Duration::from_secs(5)), StopOutcome::Graceful);
    assert!(!alive(pid));
    assert!(sentinel.try_wait().unwrap().is_none());
    sentinel.kill().unwrap();
    sentinel.wait().unwrap();
}

#[test]
fn startup_timeout_is_bounded_and_owned_child_is_reaped() {
    let start = Instant::now();
    let result = OwnedSidecar::start_test_command(fixture("hang"), Duration::from_millis(150));
    assert_eq!(result.err(), Some(LifecycleError::ReadinessTimeout));
    assert!(start.elapsed() < Duration::from_secs(5));
}

#[test]
fn invalid_nonce_and_oversized_readiness_fail_closed() {
    for mode in ["wrong-nonce", "oversize", "wrong-port", "legacy"] {
        let result = OwnedSidecar::start_test_command(fixture(mode), Duration::from_secs(5));
        assert_eq!(result.err(), Some(LifecycleError::InvalidReadiness));
    }
}

#[test]
fn unsupported_origin_is_rejected_before_spawning() {
    let result =
        OwnedSidecar::start_with_origin(&frozen(), STARTUP_TIMEOUT, "null", &std::env::temp_dir());
    assert_eq!(result.err(), Some(LifecycleError::UnsupportedOrigin));
}

#[test]
fn handshake_connection_reaches_authenticated_api() {
    use std::io::{Read, Write};
    use std::net::TcpStream;
    let data = TestDirectory::new();
    let mut child = OwnedSidecar::start(&frozen(), STARTUP_TIMEOUT, &data.0)
        .expect("Build current sidecar first");
    let connection = child.connection();
    let address = connection.base_url.strip_prefix("http://").unwrap();
    for authenticated in [false, true] {
        let mut stream = TcpStream::connect(address).unwrap();
        stream
            .set_read_timeout(Some(Duration::from_secs(2)))
            .unwrap();
        let authorization = if authenticated {
            format!("Authorization: Bearer {}\r\n", connection.token)
        } else {
            String::new()
        };
        write!(stream, "GET /api/v1/ready HTTP/1.1\r\nHost: {address}\r\n{authorization}Connection: close\r\n\r\n").unwrap();
        let mut response = String::new();
        stream.read_to_string(&mut response).unwrap();
        assert!(response.starts_with(if authenticated {
            "HTTP/1.1 200"
        } else {
            "HTTP/1.1 401"
        }));
        assert!(!response.contains(&connection.token));
    }
    assert_eq!(child.stop(Duration::from_secs(5)), StopOutcome::Graceful);
}

#[test]
fn a_second_sidecar_cannot_use_the_same_database() {
    let data = TestDirectory::new();
    let mut first = OwnedSidecar::start(&frozen(), STARTUP_TIMEOUT, &data.0).unwrap();
    let result = OwnedSidecar::start(&frozen(), STARTUP_TIMEOUT, &data.0);
    assert_eq!(result.err(), Some(LifecycleError::StorageInUse));
    assert!(first.is_running());
    assert_eq!(first.stop(Duration::from_secs(5)), StopOutcome::Graceful);
}

#[test]
fn nonresponsive_child_is_forced_down_within_timeout() {
    let mut child =
        OwnedSidecar::start_test_command(fixture("ignore-shutdown"), Duration::from_secs(5))
            .unwrap();
    let pid = child.id();
    assert_eq!(child.stop(Duration::from_millis(100)), StopOutcome::Forced);
    assert!(!alive(pid));
}

#[test]
fn missing_sidecar_returns_a_sanitized_error() {
    let result = OwnedSidecar::start(
        &frozen().with_file_name("missing-test-sidecar.exe"),
        STARTUP_TIMEOUT,
        &std::env::temp_dir(),
    );
    assert_eq!(result.err(), Some(LifecycleError::SpawnFailed));
}

#[test]
fn explicitly_launched_player_can_survive_sidecar_shutdown() {
    let data = TestDirectory::new();
    let marker = data.0.join("external-player.txt");
    let mut sidecar = OwnedSidecar::start_test_command(
        {
            let mut command = fixture("spawn-external");
            command.arg(&marker);
            command
        },
        Duration::from_secs(5),
    )
    .unwrap();
    let pid: u32 = std::fs::read_to_string(marker).unwrap().parse().unwrap();
    // SAFETY: this PID is our just-spawned synthetic test child, not a user's player.
    let handle = unsafe {
        OpenProcess(
            PROCESS_TERMINATE | PROCESS_QUERY_LIMITED_INFORMATION,
            0,
            pid,
        )
    };
    assert!(!handle.is_null());
    let outcome = sidecar.stop(Duration::from_secs(5));
    drop(sidecar);
    let survived = alive(pid);
    // Always remove the owned escaped fixture, including when the assertion fails.
    unsafe {
        TerminateProcess(handle, 0);
        CloseHandle(handle);
    }
    assert_eq!(outcome, StopOutcome::Graceful);
    assert!(
        survived,
        "Closing MediaMark must not kill a user-launched player"
    );
}

#[test]
fn killing_owner_closes_job_and_removes_its_frozen_sidecar() {
    let data = TestDirectory::new();
    let marker = data.0.join("owner-marker.txt");
    let mut owner = fixture("crash-owner")
        .arg(frozen())
        .arg(&marker)
        .arg(&data.0)
        .spawn()
        .unwrap();
    let deadline = Instant::now() + Duration::from_secs(15);
    while !marker.exists() && Instant::now() < deadline {
        std::thread::sleep(Duration::from_millis(20));
    }
    let pid: u32 = std::fs::read_to_string(&marker)
        .expect("owner ready marker")
        .parse()
        .unwrap();
    assert!(alive(pid));
    owner.kill().unwrap();
    owner.wait().unwrap();
    let deadline = Instant::now() + Duration::from_secs(5);
    while alive(pid) && Instant::now() < deadline {
        std::thread::sleep(Duration::from_millis(20));
    }
    assert!(!alive(pid), "Sidecar survived its owner's abrupt exit");
    std::fs::remove_file(marker).unwrap();
}
