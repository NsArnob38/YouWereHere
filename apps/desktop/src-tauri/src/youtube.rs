use std::ptr::null;
use tauri::WebviewWindow;
use windows_sys::Win32::UI::{Shell::ShellExecuteW, WindowsAndMessaging::SW_SHOWNORMAL};

fn bookmark_url(video_id: &str, position_ms: u64) -> Result<String, &'static str> {
    if video_id.len() != 11
        || !video_id
            .bytes()
            .all(|byte| byte.is_ascii_alphanumeric() || matches!(byte, b'_' | b'-'))
        || position_ms > 9_007_199_254_740_991
    {
        return Err("invalid_youtube_bookmark");
    }
    Ok(format!(
        "https://www.youtube.com/watch?v={video_id}&t={}s",
        position_ms / 1000
    ))
}

#[tauri::command]
pub fn open_youtube_bookmark(
    window: WebviewWindow,
    video_id: String,
    position_ms: u64,
) -> Result<(), &'static str> {
    if window.label() != "main" {
        return Err("window_denied");
    }
    open_default(&bookmark_url(&video_id, position_ms)?)
}

fn open_default(link: &str) -> Result<(), &'static str> {
    let url: Vec<u16> = link.encode_utf16().chain([0]).collect();
    let result = unsafe {
        ShellExecuteW(
            std::ptr::null_mut(),
            windows_sys::w!("open"),
            url.as_ptr(),
            null(),
            null(),
            SW_SHOWNORMAL,
        )
    };
    if result as isize <= 32 {
        return Err("youtube_browser_unavailable");
    }
    Ok(())
}

fn episode_url(host: &str, path: &str, position_ms: u64) -> Result<String, &'static str> {
    if !(1..=43_200_000).contains(&position_ms)
        || host.len() > 253
        || !host.contains('.')
        || !host
            .rsplit('.')
            .next()
            .is_some_and(|suffix| suffix.starts_with(|c: char| c.is_ascii_alphabetic()))
        || host.split('.').any(|part| {
            part.is_empty()
                || part.len() > 63
                || part.starts_with('-')
                || part.ends_with('-')
                || !part.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'-')
        })
        || !(2..=1024).contains(&path.len())
        || !path.starts_with('/')
        || path.starts_with("//")
        || path.split('/').any(|part| matches!(part, "." | ".."))
        || !path
            .bytes()
            .all(|c| c.is_ascii_alphanumeric() || b"/._~-".contains(&c))
    {
        return Err("invalid_episode_bookmark");
    }
    Ok(format!("https://{host}{path}#mediamark={position_ms}"))
}

#[tauri::command]
pub fn open_episode_bookmark(
    window: WebviewWindow,
    host: String,
    path: String,
    position_ms: u64,
    brave: bool,
) -> Result<(), &'static str> {
    if window.label() != "main" {
        return Err("window_denied");
    }
    let link = episode_url(&host, &path, position_ms)?;
    if !brave {
        return open_default(&link);
    }
    let browser = ["ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"]
        .into_iter()
        .filter_map(std::env::var_os)
        .map(|base| {
            std::path::PathBuf::from(base).join("BraveSoftware/Brave-Browser/Application/brave.exe")
        })
        .find(|path| path.is_file())
        .ok_or("brave_unavailable")?;
    std::process::Command::new(browser)
        .arg(link)
        .spawn()
        .map(|_| ())
        .map_err(|_| "brave_unavailable")
}

#[cfg(test)]
mod tests {
    use super::bookmark_url;

    #[test]
    fn main_window_has_scoped_bookmark_permissions() {
        let capabilities: serde_json::Value =
            serde_json::from_str(include_str!("../gen/schemas/capabilities.json")).unwrap();
        let manifests: serde_json::Value =
            serde_json::from_str(include_str!("../gen/schemas/acl-manifests.json")).unwrap();
        let main = &capabilities["main-status"];
        assert_eq!(main["windows"], serde_json::json!(["main"]));
        assert_eq!(main["local"], true);
        assert!(main["remote"].is_null());
        for (permission, command) in [
            ("allow-episode-bookmark", "open_episode_bookmark"),
            ("allow-youtube-bookmark", "open_youtube_bookmark"),
        ] {
            let grants = main["permissions"].as_array().unwrap();
            assert!(grants.iter().any(|grant| grant == permission));
            let commands = &manifests["__app-acl__"]["permissions"][permission]["commands"];
            assert_eq!(commands["allow"], serde_json::json!([command]));
            assert_eq!(commands["deny"], serde_json::json!([]));
        }
    }

    #[test]
    fn opens_only_bounded_https_episode_pages() {
        assert_eq!(
            super::episode_url("shows.example", "/episode-8/", 754000),
            Ok("https://shows.example/episode-8/#mediamark=754000".into())
        );
        for path in ["//other.example", "/../x", "/x?token", "/x#y", "/x%20y"] {
            assert!(super::episode_url("shows.example", path, 1000).is_err());
        }
        assert!(super::episode_url("host@other.example", "/x", 1000).is_err());
        assert!(super::episode_url("shows.example", "/x", 43_200_001).is_err());
    }

    #[test]
    fn opens_the_saved_whole_second_on_youtube() {
        assert_eq!(
            bookmark_url("Fixture_-01", 198_765),
            Ok("https://www.youtube.com/watch?v=Fixture_-01&t=198s".into())
        );
        assert!(bookmark_url("Fixture_-01", 0).unwrap().ends_with("&t=0s"));
    }

    #[test]
    fn rejects_non_ids_and_unsupported_positions() {
        for id in ["short", "Fixture&-01", "Fixture?x=1", "Fixture00012"] {
            assert!(bookmark_url(id, 0).is_err());
        }
        assert!(bookmark_url("Fixture_-01", u64::MAX).is_err());
    }
}
