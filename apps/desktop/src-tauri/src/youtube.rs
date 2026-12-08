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
    let url: Vec<u16> = bookmark_url(&video_id, position_ms)?
        .encode_utf16()
        .chain([0])
        .collect();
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

#[cfg(test)]
mod tests {
    use super::bookmark_url;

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
