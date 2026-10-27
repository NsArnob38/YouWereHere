#![cfg(windows)]

mod job;
pub mod supervisor;

use serde::Serialize;
use std::path::PathBuf;
use std::sync::{Arc, Mutex};
use supervisor::{ApiConnection, OwnedSidecar, SHUTDOWN_TIMEOUT, STARTUP_TIMEOUT};
#[cfg(not(debug_assertions))]
use tauri::Manager;

#[derive(Clone, Serialize)]
pub struct SidecarStatus {
    phase: &'static str,
    error_code: Option<&'static str>,
}

struct Lifecycle {
    child: Option<OwnedSidecar>,
    status: SidecarStatus,
    shutting_down: bool,
    started: bool,
}

#[derive(Clone)]
struct SidecarState(Arc<Mutex<Lifecycle>>);

impl SidecarState {
    fn new() -> Self {
        Self(Arc::new(Mutex::new(Lifecycle {
            child: None,
            status: SidecarStatus {
                phase: "starting",
                error_code: None,
            },
            shutting_down: false,
            started: false,
        })))
    }

    fn start(&self, path: PathBuf, origin: String) {
        {
            let mut inner = self.0.lock().unwrap_or_else(|poison| poison.into_inner());
            if inner.started || inner.shutting_down {
                return;
            }
            inner.started = true;
        }
        let state = self.clone();
        std::thread::spawn(move || {
            // Startup waits outside the state lock, keeping status queries responsive.
            let result = OwnedSidecar::start_with_origin(&path, STARTUP_TIMEOUT, &origin);
            let mut inner = state.0.lock().unwrap_or_else(|poison| poison.into_inner());
            if inner.shutting_down {
                drop(result); // OwnedSidecar gracefully stops if exit raced startup.
                return;
            }
            match result {
                Ok(child) => {
                    inner.child = Some(child);
                    inner.status = SidecarStatus {
                        phase: "ready",
                        error_code: None,
                    };
                }
                Err(error) => {
                    inner.status = SidecarStatus {
                        phase: "failed",
                        error_code: Some(error.code()),
                    }
                }
            }
        });
    }

    fn status(&self) -> SidecarStatus {
        let mut inner = self.0.lock().unwrap_or_else(|poison| poison.into_inner());
        if inner
            .child
            .as_mut()
            .is_some_and(|child| !child.is_running())
        {
            inner.status = SidecarStatus {
                phase: "failed",
                error_code: Some("sidecar_exited"),
            };
        }
        inner.status.clone()
    }

    fn shutdown(&self) {
        let child = {
            let mut inner = self.0.lock().unwrap_or_else(|poison| poison.into_inner());
            inner.shutting_down = true;
            inner.status = SidecarStatus {
                phase: "stopped",
                error_code: None,
            };
            inner.child.take()
        };
        if let Some(mut child) = child {
            child.stop(SHUTDOWN_TIMEOUT);
        }
    }
}

#[tauri::command]
fn sidecar_status(state: tauri::State<'_, SidecarState>) -> SidecarStatus {
    state.status()
}

#[tauri::command]
fn api_bootstrap(state: tauri::State<'_, SidecarState>) -> Result<ApiConnection, &'static str> {
    let mut inner = state.0.lock().unwrap_or_else(|poison| poison.into_inner());
    if inner.shutting_down || inner.status.phase != "ready" {
        return Err("service_unavailable");
    }
    if let Some(child) = inner.child.as_mut()
        && child.is_running()
    {
        return Ok(child.connection());
    }
    Err("service_unavailable")
}

pub fn run() {
    let state = SidecarState::new();
    let exit_state = state.clone();
    let app = tauri::Builder::default()
        .manage(state.clone())
        .invoke_handler(tauri::generate_handler![sidecar_status, api_bootstrap])
        .on_page_load(move |webview, payload| {
            if webview.label() != "main"
                || payload.event() != tauri::webview::PageLoadEvent::Finished
            {
                return;
            }
            #[cfg(debug_assertions)]
            let path = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
                .join("binaries/mediamark-sidecar-x86_64-pc-windows-msvc.exe");
            #[cfg(not(debug_assertions))]
            let path = match webview.path().resource_dir() {
                Ok(path) => path.join("mediamark-sidecar.exe"),
                Err(_) => {
                    let mut inner = state.0.lock().unwrap_or_else(|poison| poison.into_inner());
                    inner.status = SidecarStatus {
                        phase: "failed",
                        error_code: Some("resource_unavailable"),
                    };
                    return;
                }
            };
            let origin = payload.url().origin().ascii_serialization();
            state.start(path, origin);
        })
        .build(tauri::generate_context!())
        .expect("MediaMark desktop initialization failed");
    app.run(move |_handle, event| {
        if matches!(
            event,
            tauri::RunEvent::ExitRequested { .. } | tauri::RunEvent::Exit
        ) {
            exit_state.shutdown();
        }
    });
}
