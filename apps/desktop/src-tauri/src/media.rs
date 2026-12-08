//! Explicit picker and backend-validated per-file asset scope. No directory grants.
use serde::{Deserialize, Serialize};
use std::os::windows::fs::MetadataExt;
use std::path::PathBuf;
use std::time::Duration;
use tauri::Manager;

const EXTENSIONS: &[&str] = &[
    "mp4", "m4v", "webm", "mkv", "mov", "avi", "mp3", "m4a", "wav", "ogg", "flac",
];

#[derive(Serialize, Default)]
pub struct FolderSelection {
    files: Vec<String>,
    skipped: usize,
    truncated: bool,
}

pub(crate) fn plain_local_path(path: &std::path::Path) -> bool {
    let Some(value) = path.to_str() else {
        return false;
    };
    let bytes = value.as_bytes();
    if bytes.len() < 3 || !bytes[0].is_ascii_alphabetic() || &bytes[1..3] != b":\\" {
        return false;
    }
    let drive: Vec<u16> = value[..3].encode_utf16().chain(Some(0)).collect();
    // Refuse mapped network drives before walking them, not only during import.
    if unsafe { windows_sys::Win32::Storage::FileSystem::GetDriveTypeW(drive.as_ptr()) } == 4 {
        return false;
    }
    path.ancestors().all(|part| {
        std::fs::symlink_metadata(part).is_ok_and(|meta| meta.file_attributes() & 0x400 == 0)
    })
}

fn collect_folder(root: &std::path::Path) -> Result<FolderSelection, &'static str> {
    if !plain_local_path(root) || !root.is_dir() {
        return Err("Choose a regular local folder");
    }
    let mut result = FolderSelection::default();
    let mut stack = vec![(root.to_path_buf(), 0)];
    let mut visited = 0;
    while let Some((directory, depth)) = stack.pop() {
        let Ok(children) = std::fs::read_dir(&directory) else {
            result.skipped += 1;
            continue;
        };
        for child in children {
            visited += 1;
            if visited > 20000 || result.files.len() >= 1000 {
                result.truncated = true;
                return Ok(result);
            }
            let Ok(child) = child else {
                result.skipped += 1;
                continue;
            };
            let path = child.path();
            let Ok(metadata) = std::fs::symlink_metadata(&path) else {
                result.skipped += 1;
                continue;
            };
            if metadata.file_attributes() & 0x400 != 0 {
                result.skipped += 1;
                continue;
            }
            if metadata.is_dir() {
                if depth < 24 {
                    stack.push((path, depth + 1));
                } else {
                    result.skipped += 1;
                }
            } else if metadata.is_file()
                && path
                    .extension()
                    .and_then(|s| s.to_str())
                    .is_some_and(|s| EXTENSIONS.contains(&s.to_ascii_lowercase().as_str()))
            {
                if let Some(value) = path.to_str() {
                    result.files.push(value.to_owned());
                } else {
                    result.skipped += 1;
                }
            }
        }
    }
    Ok(result)
}

#[tauri::command]
pub async fn select_media_folder(
    window: tauri::WebviewWindow,
) -> Result<FolderSelection, &'static str> {
    tauri::async_runtime::spawn_blocking(move || {
        let Some(folder) = rfd::FileDialog::new()
            .set_parent(&window)
            .set_title("Add a media folder (includes subfolders)")
            .pick_folder()
        else {
            return Ok(FolderSelection::default());
        };
        collect_folder(&folder)
    })
    .await
    .map_err(|_| "Folder picker unavailable")?
}

#[tauri::command]
pub async fn select_media_files(window: tauri::WebviewWindow) -> Result<Vec<String>, &'static str> {
    tauri::async_runtime::spawn_blocking(move || {
        let files = rfd::FileDialog::new()
            .set_parent(&window)
            .set_title("Add movies or episodes")
            .add_filter("Local media", EXTENSIONS)
            .pick_files()
            .unwrap_or_default();
        if files.len() > 50 {
            return Err("Select at most 50 files at a time");
        }
        files
            .into_iter()
            .map(|path| {
                path.to_str()
                    .map(str::to_owned)
                    .ok_or("Unsupported file path")
            })
            .collect()
    })
    .await
    .map_err(|_| "File picker unavailable")?
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct MediaFile {
    file_path: PathBuf,
}

pub fn selected_path(
    connection: &crate::supervisor::ApiConnection,
    asset: &str,
) -> Result<PathBuf, &'static str> {
    resolve_path(connection, asset, "file")
}

pub fn original_path(
    connection: &crate::supervisor::ApiConnection,
    asset: &str,
) -> Result<PathBuf, &'static str> {
    resolve_path(connection, asset, "original")
}

fn resolve_path(
    connection: &crate::supervisor::ApiConnection,
    asset: &str,
    endpoint: &'static str,
) -> Result<PathBuf, &'static str> {
    if asset.len() != 36 || !asset.bytes().all(|b| b.is_ascii_hexdigit() || b == b'-') {
        return Err("Invalid media identity");
    }
    let port = connection
        .base_url
        .strip_prefix("http://127.0.0.1:")
        .and_then(|value| value.parse::<u16>().ok())
        .filter(|port| *port != 0)
        .ok_or("Local service unavailable")?;
    let agent: ureq::Agent = ureq::Agent::config_builder()
        .timeout_global(Some(Duration::from_secs(5)))
        .max_redirects(0)
        .proxy(None)
        .build()
        .into();
    let value: MediaFile = agent
        .get(format!(
            "http://127.0.0.1:{port}/api/v1/local-media/{asset}/{endpoint}"
        ))
        .header("Authorization", format!("Bearer {}", connection.token))
        .call()
        .map_err(|_| "Media file unavailable")?
        .body_mut()
        .with_config()
        .limit(64 * 1024)
        .read_json()
        .map_err(|_| "Media file unavailable")?;
    let path = value.file_path;
    if !path.is_absolute()
        || !path.is_file()
        || !path
            .extension()
            .and_then(|s| s.to_str())
            .is_some_and(|value| EXTENSIONS.contains(&value.to_ascii_lowercase().as_str()))
    {
        return Err("Media file unavailable");
    }
    Ok(path)
}

#[tauri::command]
pub async fn prepare_media_file(
    app: tauri::AppHandle,
    state: tauri::State<'_, crate::SidecarState>,
    asset: String,
) -> Result<String, &'static str> {
    let connection = crate::api_bootstrap(state)?;
    let path = tauri::async_runtime::spawn_blocking(move || selected_path(&connection, &asset))
        .await
        .map_err(|_| "Media file unavailable")??;
    app.asset_protocol_scope()
        .allow_file(&path)
        .map_err(|_| "Media file unavailable")?;
    path.to_str()
        .map(str::to_owned)
        .ok_or("Unsupported file path")
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::{Read, Write};
    use std::net::TcpListener;

    fn folder_fixture() -> PathBuf {
        let path = std::env::temp_dir().join(format!(
            "mm-folder-{}-{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        ));
        std::fs::create_dir(&path).unwrap();
        path
    }

    #[test]
    fn selected_folder_recurses_and_filters_without_granting_directory_playback() {
        let root = folder_fixture();
        let nested = root.join("Season 1");
        std::fs::create_dir(&nested).unwrap();
        std::fs::write(nested.join("Synthetic S01E02.MKV"), b"synthetic").unwrap();
        std::fs::write(root.join("Synthetic.mp4"), b"synthetic").unwrap();
        std::fs::write(root.join("ignore.txt"), b"synthetic").unwrap();
        let found = collect_folder(&root).unwrap();
        assert_eq!(found.files.len(), 2);
        assert_eq!(found.skipped, 0);
        assert!(!found.truncated);
        assert!(
            found
                .files
                .iter()
                .all(|value| value.ends_with(".MKV") || value.ends_with(".mp4"))
        );
        // Fixed synthetic temp root created above; never a user-selected directory.
        std::fs::remove_dir_all(root).unwrap();
        assert!(!plain_local_path(std::path::Path::new(r"\\server\private")));
        assert!(!plain_local_path(std::path::Path::new("relative")));
    }

    #[test]
    fn folder_walk_reports_bounded_truncation_and_depth() {
        let root = folder_fixture();
        for index in 0..1001 {
            std::fs::write(root.join(format!("{index}.mkv")), b"").unwrap();
        }
        let found = collect_folder(&root).unwrap();
        assert_eq!(found.files.len(), 1000);
        assert!(found.truncated);
        std::fs::remove_dir_all(&root).unwrap();
        std::fs::create_dir(&root).unwrap();
        let mut nested = root.clone();
        for _ in 0..26 {
            nested.push("d");
            std::fs::create_dir(&nested).unwrap();
        }
        std::fs::write(nested.join("hidden.mkv"), b"").unwrap();
        let found = collect_folder(&root).unwrap();
        assert!(found.files.is_empty());
        assert!(found.skipped > 0);
        std::fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn native_player_refuses_untrusted_destination_and_arbitrary_path_arguments() {
        let connection = crate::supervisor::ApiConnection {
            base_url: "https://example.invalid".into(),
            token: "a".repeat(64),
        };
        assert!(selected_path(&connection, "00000000-0000-4000-8000-000000000000").is_err());
        assert!(selected_path(&connection, "C:/arbitrary/private.mp4").is_err());
    }

    #[test]
    fn native_player_resolves_only_an_authenticated_backend_asset() {
        let directory = std::env::temp_dir().join(format!(
            "mediamark-media-{}-{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        ));
        std::fs::create_dir(&directory).unwrap();
        let path = directory.join("synthetic.wav");
        std::fs::write(&path, b"synthetic, never decoded").unwrap();
        let listener = TcpListener::bind("127.0.0.1:0").unwrap();
        let port = listener.local_addr().unwrap().port();
        let body = serde_json::to_vec(&serde_json::json!({"file_path": path})).unwrap();
        let server = std::thread::spawn(move || {
            let (mut socket, _) = listener.accept().unwrap();
            socket
                .set_read_timeout(Some(Duration::from_secs(5)))
                .unwrap();
            let mut input = Vec::new();
            while !input.ends_with(b"\r\n\r\n") {
                let mut byte = [0];
                socket.read_exact(&mut byte).unwrap();
                input.push(byte[0]);
                assert!(input.len() < 8192);
            }
            let request = String::from_utf8(input).unwrap();
            assert!(
                request
                    .to_ascii_lowercase()
                    .contains(&format!("authorization: bearer {}", "a".repeat(64)))
            );
            assert!(
                request.starts_with(
                    "GET /api/v1/local-media/00000000-0000-4000-8000-000000000000/file "
                )
            );
            write!(socket, "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n", body.len()).unwrap();
            socket.write_all(&body).unwrap();
        });
        let result = selected_path(
            &crate::supervisor::ApiConnection {
                base_url: format!("http://127.0.0.1:{port}"),
                token: "a".repeat(64),
            },
            "00000000-0000-4000-8000-000000000000",
        );
        server.join().unwrap();
        std::fs::remove_file(&path).unwrap();
        std::fs::remove_dir(&directory).unwrap();
        assert_eq!(result.unwrap(), path);
    }
}
