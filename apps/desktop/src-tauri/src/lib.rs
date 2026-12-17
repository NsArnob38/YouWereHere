#![cfg(windows)]

mod job;
mod media;
mod native_player;
pub mod supervisor;
mod youtube;

use serde::Serialize;
use std::path::PathBuf;
use std::sync::{Arc, Mutex};
use supervisor::{ApiConnection, OwnedSidecar, SHUTDOWN_TIMEOUT, STARTUP_TIMEOUT};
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
    launch: Option<(PathBuf, String, PathBuf)>,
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
            launch: None,
        })))
    }

    fn start(&self, path: PathBuf, origin: String, data_dir: PathBuf) {
        {
            let mut inner = self.0.lock().unwrap_or_else(|poison| poison.into_inner());
            if inner.started || inner.shutting_down {
                return;
            }
            inner.started = true;
            inner.launch = Some((path.clone(), origin.clone(), data_dir.clone()));
        }
        let state = self.clone();
        std::thread::spawn(move || {
            // Startup waits outside the state lock, keeping status queries responsive.
            let result =
                OwnedSidecar::start_with_origin(&path, STARTUP_TIMEOUT, &origin, &data_dir);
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

    fn retry(&self) -> Result<(), &'static str> {
        let (old, launch) = {
            let mut inner = self.0.lock().unwrap_or_else(|poison| poison.into_inner());
            if inner.shutting_down || inner.status.phase == "starting" {
                return Err("service_unavailable");
            }
            let launch = inner.launch.clone().ok_or("service_unavailable")?;
            inner.status = SidecarStatus {
                phase: "starting",
                error_code: None,
            };
            (inner.child.take(), launch)
        };
        if let Some(mut child) = old {
            child.stop(SHUTDOWN_TIMEOUT);
        }
        {
            let mut inner = self.0.lock().unwrap_or_else(|poison| poison.into_inner());
            if inner.shutting_down {
                return Err("service_unavailable");
            }
            inner.started = false;
        }
        self.start(launch.0, launch.1, launch.2);
        Ok(())
    }
}

#[tauri::command]
async fn restart_sidecar(state: tauri::State<'_, SidecarState>) -> Result<(), &'static str> {
    let owned = state.inner().clone();
    tauri::async_runtime::spawn_blocking(move || owned.retry())
        .await
        .map_err(|_| "service_unavailable")?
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
        .plugin(tauri_plugin_single_instance::init(
            |app, _arguments, _directory| {
                if let Some(window) = app.get_webview_window("main") {
                    let _ = window.unminimize();
                    let _ = window.show();
                    let _ = window.set_focus();
                }
            },
        ))
        .manage(state.clone())
        .manage(native_player::NativePlayerState::default())
        .invoke_handler(tauri::generate_handler![
            sidecar_status,
            api_bootstrap,
            restart_sidecar,
            media::select_media_files,
            media::select_media_folder,
            media::prepare_media_file,
            native_player::native_player_available,
            native_player::native_pointer_activity,
            native_player::native_player,
            youtube::open_youtube_bookmark,
            youtube::open_episode_bookmark
        ])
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
            // An explicit non-secret root override keeps tests away from the user's database.
            let data_dir = match std::env::var_os("MEDIAMARK_DATA_DIR") {
                Some(path) => PathBuf::from(path),
                None => match webview.path().app_local_data_dir() {
                    Ok(path) => path,
                    Err(_) => {
                        let mut inner = state.0.lock().unwrap_or_else(|poison| poison.into_inner());
                        inner.status = SidecarStatus {
                            phase: "failed",
                            error_code: Some("storage_unavailable"),
                        };
                        return;
                    }
                },
            };
            state.start(path, origin, data_dir);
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
