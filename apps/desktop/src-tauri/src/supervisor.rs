//! Private, bounded lifecycle protocol. Never logs bootstrap frames or credentials.
use crate::job::ProcessJob;
use serde::{Deserialize, Serialize};
use serde_json::json;
use std::io::{BufRead, BufReader, Read, Write};
use std::os::windows::process::CommandExt;
use std::path::Path;
use std::process::{Child, Command, Stdio};
use std::sync::mpsc;
use std::thread;
use std::time::{Duration, Instant};

pub const STARTUP_TIMEOUT: Duration = Duration::from_secs(15);
pub const SHUTDOWN_TIMEOUT: Duration = Duration::from_secs(5);
const MAX_FRAME: u64 = 4096;
const CREATE_NO_WINDOW: u32 = 0x08000000;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum LifecycleError {
    RandomUnavailable,
    OwnershipFailed,
    SpawnFailed,
    BootstrapFailed,
    ReadinessTimeout,
    InvalidReadiness,
    ChildExited,
    UnsupportedOrigin,
    StorageInUse,
    StorageUnavailable,
}

impl LifecycleError {
    pub fn code(self) -> &'static str {
        match self {
            Self::RandomUnavailable => "random_unavailable",
            Self::OwnershipFailed => "ownership_failed",
            Self::SpawnFailed => "spawn_failed",
            Self::BootstrapFailed => "bootstrap_failed",
            Self::ReadinessTimeout => "readiness_timeout",
            Self::InvalidReadiness => "invalid_readiness",
            Self::ChildExited => "sidecar_exited",
            Self::UnsupportedOrigin => "unsupported_origin",
            Self::StorageInUse => "storage_in_use",
            Self::StorageUnavailable => "storage_unavailable",
        }
    }
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Ready {
    protocol_version: u32,
    #[serde(rename = "type")]
    kind: String,
    nonce: String,
    process_id: u32,
    frozen: bool,
    port: u16,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Failed {
    protocol_version: u32,
    #[serde(rename = "type")]
    kind: String,
    nonce: String,
    process_id: u32,
    frozen: bool,
    error_code: String,
}

#[derive(Clone, Serialize)]
pub struct ApiConnection {
    pub base_url: String,
    pub token: String,
}

pub struct OwnedSidecar {
    child: Child,
    // Owning this non-inherited handle also cleans up on abrupt owner termination.
    _job: ProcessJob,
    nonce: String,
    stopped: bool,
    connection: ApiConnection,
}

#[derive(Debug, PartialEq, Eq)]
pub enum StopOutcome {
    Graceful,
    Forced,
    AlreadyExited,
}

fn random_hex() -> Result<String, LifecycleError> {
    let mut bytes = [0u8; 32];
    getrandom::fill(&mut bytes).map_err(|_| LifecycleError::RandomUnavailable)?;
    Ok(bytes.iter().map(|value| format!("{value:02x}")).collect())
}

impl OwnedSidecar {
    pub fn start(path: &Path, timeout: Duration, data_dir: &Path) -> Result<Self, LifecycleError> {
        Self::start_with_origin(path, timeout, "http://tauri.localhost", data_dir)
    }

    pub fn start_with_origin(
        path: &Path,
        timeout: Duration,
        origin: &str,
        data_dir: &Path,
    ) -> Result<Self, LifecycleError> {
        Self::spawn(Command::new(path), timeout, origin, data_dir)
    }

    #[cfg(feature = "test-fixtures")]
    pub fn start_test_command(command: Command, timeout: Duration) -> Result<Self, LifecycleError> {
        Self::spawn(
            command,
            timeout,
            "http://tauri.localhost",
            &std::env::temp_dir(),
        )
    }

    fn spawn(
        mut command: Command,
        timeout: Duration,
        origin: &str,
        data_dir: &Path,
    ) -> Result<Self, LifecycleError> {
        if !matches!(origin, "http://tauri.localhost" | "http://127.0.0.1:1420") {
            return Err(LifecycleError::UnsupportedOrigin);
        }
        if !data_dir.is_absolute() || data_dir.to_str().is_none() {
            return Err(LifecycleError::StorageUnavailable);
        }
        let token = random_hex()?;
        let nonce = random_hex()?;
        let job = ProcessJob::new().map_err(|_| LifecycleError::OwnershipFailed)?;
        let mut child = command
            .creation_flags(CREATE_NO_WINDOW)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::null())
            .spawn()
            .map_err(|_| LifecycleError::SpawnFailed)?;
        if job.assign(&child).is_err() {
            let _ = child.kill();
            let _ = child.wait();
            return Err(LifecycleError::OwnershipFailed);
        }
        let stdout = child.stdout.take().ok_or(LifecycleError::BootstrapFailed)?;
        let mut owned = Self {
            child,
            _job: job,
            nonce,
            stopped: false,
            connection: ApiConnection {
                base_url: String::new(),
                token: token.clone(),
            },
        };
        let frame = json!({
            "protocol_version": 3, "type": "bootstrap", "token": token, "nonce": owned.nonce,
            "origin": origin, "data_dir": data_dir.to_str(),
        })
        .to_string();
        if frame.len() + 1 > MAX_FRAME as usize {
            owned.force_stop();
            return Err(LifecycleError::BootstrapFailed);
        }
        let write_result = owned
            .child
            .stdin
            .as_mut()
            .ok_or(LifecycleError::BootstrapFailed)
            .and_then(|stdin| {
                writeln!(stdin, "{frame}")
                    .and_then(|_| stdin.flush())
                    .map_err(|_| LifecycleError::BootstrapFailed)
            });
        if write_result.is_err() {
            owned.force_stop();
            return Err(LifecycleError::BootstrapFailed);
        }
        let (sender, receiver) = mpsc::sync_channel(1);
        let reader = thread::spawn(move || {
            let mut line = String::new();
            let result = BufReader::new(stdout)
                .take(MAX_FRAME + 1)
                .read_line(&mut line);
            let _ = sender.send(result.map(|_| line));
        });
        let readiness = receiver.recv_timeout(timeout);
        let outcome = match readiness {
            Ok(Ok(line)) if line.len() <= MAX_FRAME as usize && line.ends_with('\n') => {
                serde_json::from_str::<Ready>(&line)
                    .ok()
                    .filter(|ready| {
                        ready.protocol_version == 3
                            && ready.kind == "ready"
                            && ready.nonce == owned.nonce
                            && ready.process_id == owned.child.id()
                            && ready.frozen
                            && ready.port > 0
                    })
                    .map(|ready| ready.port)
                    .ok_or_else(|| {
                        let failure = serde_json::from_str::<Failed>(&line).ok().filter(|failed| {
                            failed.protocol_version == 3
                                && failed.kind == "failed"
                                && failed.nonce == owned.nonce
                                && failed.process_id == owned.child.id()
                                && failed.frozen
                        });
                        match failure.map(|failed| failed.error_code).as_deref() {
                            Some("storage_in_use") => LifecycleError::StorageInUse,
                            Some("storage_unavailable") => LifecycleError::StorageUnavailable,
                            _ => LifecycleError::InvalidReadiness,
                        }
                    })
            }
            Err(mpsc::RecvTimeoutError::Timeout) => Err(LifecycleError::ReadinessTimeout),
            _ => Err(LifecycleError::InvalidReadiness),
        };
        let port = match outcome {
            Ok(port) => port,
            Err(error) => {
                owned.force_stop();
                let _ = reader.join();
                return Err(error);
            }
        };
        owned.connection.base_url = format!("http://127.0.0.1:{port}");
        let _ = reader.join();
        if !owned.is_running() {
            return Err(LifecycleError::ChildExited);
        }
        Ok(owned)
    }

    pub fn id(&self) -> u32 {
        self.child.id()
    }

    pub fn connection(&self) -> ApiConnection {
        self.connection.clone()
    }

    pub fn is_running(&mut self) -> bool {
        matches!(self.child.try_wait(), Ok(None))
    }

    pub fn stop(&mut self, timeout: Duration) -> StopOutcome {
        if self.stopped || !self.is_running() {
            self.stopped = true;
            return StopOutcome::AlreadyExited;
        }
        if let Some(mut stdin) = self.child.stdin.take() {
            let _ = writeln!(
                stdin,
                "{}",
                json!({
                    "protocol_version": 3, "type": "shutdown", "nonce": self.nonce,
                })
            );
            let _ = stdin.flush();
        }
        let deadline = Instant::now() + timeout;
        while Instant::now() < deadline {
            if !self.is_running() {
                self.stopped = true;
                return StopOutcome::Graceful;
            }
            thread::sleep(Duration::from_millis(10));
        }
        self.force_stop();
        StopOutcome::Forced
    }

    fn force_stop(&mut self) {
        self._job.terminate();
        let _ = self.child.kill();
        let _ = self.child.wait();
        self.stopped = true;
    }
}

impl Drop for OwnedSidecar {
    fn drop(&mut self) {
        self.stop(SHUTDOWN_TIMEOUT);
    }
}
