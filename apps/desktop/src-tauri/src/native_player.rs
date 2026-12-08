//! An owned local libVLC 3 player. The window thread owns the video surface;
//! blocking decoder and shutdown calls run off the window thread.

use serde::{Deserialize, Serialize};
use std::{
    collections::HashSet,
    ffi::{CStr, CString, c_char, c_void},
    fs::File,
    io::Read,
    os::windows::ffi::OsStrExt,
    path::{Path, PathBuf},
    sync::{Mutex, mpsc},
};
use tauri::WebviewWindow;
use windows_sys::Win32::{
    Foundation::{FreeLibrary, HWND, POINT},
    Graphics::Gdi::{
        CombineRgn, CreateRectRgn, CreateRoundRectRgn, DeleteObject, HRGN, RGN_DIFF, SetWindowRgn,
    },
    System::LibraryLoader::{
        GetProcAddress, LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR, LOAD_LIBRARY_SEARCH_SYSTEM32,
        LoadLibraryExW,
    },
    UI::WindowsAndMessaging::{
        CreateWindowExW, DestroyWindow, GetCursorPos, GetForegroundWindow, HWND_TOP, SW_HIDE,
        SW_SHOWNOACTIVATE, SWP_NOACTIVATE, SetWindowPos, ShowWindow, WS_CHILD, WS_CLIPCHILDREN,
        WS_CLIPSIBLINGS,
    },
};

const UNAVAILABLE: &str = "Native playback unavailable";
const INVALID_SUBTITLE: &str = "Choose a valid local UTF-8 SRT or VTT file under 1 MiB.";
const SUBTITLE_EXTENSIONS: &[&str] = &["srt", "vtt"];
const SUBTITLE_SIZE: u64 = 1024 * 1024;
const MAX_SUBTITLE_FILES: usize = 16;
// libvlc_media_slave_type_subtitle in the VideoLAN 3.0 ABI.
const SUBTITLE_SLAVE: i32 = 0;

#[repr(C)]
struct TrackDescription {
    id: i32,
    name: *const c_char,
    next: *mut TrackDescription,
}

#[derive(Serialize)]
struct SubtitleTrack {
    id: i32,
    name: String,
}

fn subtitle_uri(path: &Path) -> Result<CString, &'static str> {
    if !crate::media::plain_local_path(path)
        || !path.is_file()
        || path.to_str().is_none_or(|value| value[2..].contains(':'))
    {
        return Err(INVALID_SUBTITLE);
    }
    let extension = path
        .extension()
        .and_then(|value| value.to_str())
        .ok_or(INVALID_SUBTITLE)?
        .to_ascii_lowercase();
    if !SUBTITLE_EXTENSIONS.contains(&extension.as_str()) {
        return Err(INVALID_SUBTITLE);
    }
    let mut bytes = Vec::new();
    File::open(path)
        .and_then(|file| file.take(SUBTITLE_SIZE + 1).read_to_end(&mut bytes))
        .map_err(|_| INVALID_SUBTITLE)?;
    if bytes.len() as u64 > SUBTITLE_SIZE {
        return Err(INVALID_SUBTITLE);
    }
    let text = std::str::from_utf8(&bytes).map_err(|_| INVALID_SUBTITLE)?;
    let text = text.trim_start_matches('\u{feff}');
    let has_cue = text.lines().any(|line| {
        line.split_once("-->").is_some_and(|(start, end)| {
            [start.trim(), end.trim_start()].into_iter().all(|time| {
                time.starts_with(|character: char| character.is_ascii_digit()) && time.contains(':')
            })
        })
    });
    if text.contains('\0') || !has_cue || extension == "vtt" && !text.starts_with("WEBVTT") {
        return Err(INVALID_SUBTITLE);
    }
    let url = tauri::Url::from_file_path(path).map_err(|_| INVALID_SUBTITLE)?;
    CString::new(url.as_str()).map_err(|_| INVALID_SUBTITLE)
}
type Ptr = *mut c_void;
type Getter = unsafe extern "C" fn(Ptr) -> i64;
type Release = unsafe extern "C" fn(Ptr);

// libvlc_media_stats_t in the VideoLAN 3.0 ABI.
#[repr(C)]
#[derive(Default)]
struct MediaStats {
    read_bytes: i32,
    input_bitrate: f32,
    demux_bytes: i32,
    demux_bitrate: f32,
    corrupted: i32,
    discontinuity: i32,
    decoded_video: i32,
    decoded_audio: i32,
    displayed: i32,
    lost_video: i32,
    played_audio: i32,
    lost_audio: i32,
    sent_packets: i32,
    sent_bytes: i32,
    send_bitrate: f32,
}

struct Vlc {
    module: usize,
    new: unsafe extern "C" fn(i32, *const *const c_char) -> Ptr,
    version: unsafe extern "C" fn() -> *const c_char,
    release: Release,
    new_path: unsafe extern "C" fn(Ptr, *const c_char) -> Ptr,
    release_media: Release,
    stats: unsafe extern "C" fn(Ptr, *mut MediaStats) -> bool,
    new_player: unsafe extern "C" fn(Ptr) -> Ptr,
    release_player: Release,
    set_hwnd: unsafe extern "C" fn(Ptr, HWND),
    play: unsafe extern "C" fn(Ptr) -> i32,
    stop: Release,
    pause: unsafe extern "C" fn(Ptr, i32),
    time: Getter,
    duration: Getter,
    state: unsafe extern "C" fn(Ptr) -> i32,
    seekable: unsafe extern "C" fn(Ptr) -> i32,
    seek: unsafe extern "C" fn(Ptr, i64),
    rate: unsafe extern "C" fn(Ptr, f32) -> i32,
    get_rate: unsafe extern "C" fn(Ptr) -> f32,
    volume: unsafe extern "C" fn(Ptr, i32) -> i32,
    mouse: unsafe extern "C" fn(Ptr, u32),
    add_slave: unsafe extern "C" fn(Ptr, i32, *const c_char, bool) -> i32,
    get_spu: unsafe extern "C" fn(Ptr) -> i32,
    set_spu: unsafe extern "C" fn(Ptr, i32) -> i32,
    get_spu_description: unsafe extern "C" fn(Ptr) -> *mut TrackDescription,
    release_tracks: unsafe extern "C" fn(*mut TrackDescription),
    keys: unsafe extern "C" fn(Ptr, u32),
}

struct Module(usize);
impl Drop for Module {
    fn drop(&mut self) {
        unsafe {
            FreeLibrary(self.0 as _);
        }
    }
}

impl Vlc {
    fn load(path: &Path) -> Result<Self, &'static str> {
        let wide: Vec<u16> = path.as_os_str().encode_wide().chain([0]).collect();
        // Search only the verified installation directory and Windows system directory.
        let handle = unsafe {
            LoadLibraryExW(
                wide.as_ptr(),
                std::ptr::null_mut(),
                LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_SYSTEM32,
            )
        };
        if handle.is_null() {
            return Err(UNAVAILABLE);
        }
        let guard = Module(handle as usize);
        macro_rules! symbol {
            ($name:literal, $signature:ty) => {{
                let address =
                    unsafe { GetProcAddress(handle, concat!("libvlc_", $name, "\0").as_ptr()) }
                        .ok_or(UNAVAILABLE)?;
                // All signatures above are from the pinned libVLC 3 C API.
                unsafe {
                    std::mem::transmute::<unsafe extern "system" fn() -> isize, $signature>(address)
                }
            }};
        }
        let api = Self {
            module: guard.0,
            new: symbol!(
                "new",
                unsafe extern "C" fn(i32, *const *const c_char) -> Ptr
            ),
            version: symbol!("get_version", unsafe extern "C" fn() -> *const c_char),
            release: symbol!("release", Release),
            new_path: symbol!(
                "media_new_path",
                unsafe extern "C" fn(Ptr, *const c_char) -> Ptr
            ),
            release_media: symbol!("media_release", Release),
            stats: symbol!(
                "media_get_stats",
                unsafe extern "C" fn(Ptr, *mut MediaStats) -> bool
            ),
            new_player: symbol!(
                "media_player_new_from_media",
                unsafe extern "C" fn(Ptr) -> Ptr
            ),
            release_player: symbol!("media_player_release", Release),
            set_hwnd: symbol!("media_player_set_hwnd", unsafe extern "C" fn(Ptr, HWND)),
            play: symbol!("media_player_play", unsafe extern "C" fn(Ptr) -> i32),
            stop: symbol!("media_player_stop", Release),
            pause: symbol!("media_player_set_pause", unsafe extern "C" fn(Ptr, i32)),
            time: symbol!("media_player_get_time", Getter),
            duration: symbol!("media_player_get_length", Getter),
            state: symbol!("media_player_get_state", unsafe extern "C" fn(Ptr) -> i32),
            seekable: symbol!("media_player_is_seekable", unsafe extern "C" fn(Ptr) -> i32),
            seek: symbol!("media_player_set_time", unsafe extern "C" fn(Ptr, i64)),
            rate: symbol!(
                "media_player_set_rate",
                unsafe extern "C" fn(Ptr, f32) -> i32
            ),
            get_rate: symbol!("media_player_get_rate", unsafe extern "C" fn(Ptr) -> f32),
            volume: symbol!("audio_set_volume", unsafe extern "C" fn(Ptr, i32) -> i32),
            mouse: symbol!("video_set_mouse_input", unsafe extern "C" fn(Ptr, u32)),
            add_slave: symbol!(
                "media_player_add_slave",
                unsafe extern "C" fn(Ptr, i32, *const c_char, bool) -> i32
            ),
            get_spu: symbol!("video_get_spu", unsafe extern "C" fn(Ptr) -> i32),
            set_spu: symbol!("video_set_spu", unsafe extern "C" fn(Ptr, i32) -> i32),
            get_spu_description: symbol!(
                "video_get_spu_description",
                unsafe extern "C" fn(Ptr) -> *mut TrackDescription
            ),
            release_tracks: symbol!(
                "track_description_list_release",
                unsafe extern "C" fn(*mut TrackDescription)
            ),
            keys: symbol!("video_set_key_input", unsafe extern "C" fn(Ptr, u32)),
        };
        std::mem::forget(guard);
        let version = unsafe { (api.version)() };
        if version.is_null()
            || !unsafe { CStr::from_ptr(version) }
                .to_bytes()
                .starts_with(b"3.0.")
        {
            return Err(UNAVAILABLE);
        }
        Ok(api)
    }

    fn subtitle_tracks(&self, decoder: Ptr) -> Vec<SubtitleTrack> {
        let mut tracks = Vec::new();
        unsafe {
            let first = (self.get_spu_description)(decoder);
            let mut cursor = first;
            for _ in 0..128 {
                let Some(track) = cursor.as_ref() else { break };
                cursor = track.next;
                if track.id < 0 {
                    continue;
                }
                let name = if track.name.is_null() {
                    String::new()
                } else {
                    let description = CStr::from_ptr(track.name).to_string_lossy();
                    description
                        .rsplit(['/', '\\'])
                        .next()
                        .unwrap_or_default()
                        .chars()
                        .filter(|c| !c.is_control())
                        .take(100)
                        .collect()
                };
                tracks.push(SubtitleTrack {
                    id: track.id,
                    name: if name.is_empty() {
                        format!("Track {}", tracks.len() + 1)
                    } else {
                        name
                    },
                });
            }
            if !first.is_null() {
                (self.release_tracks)(first);
            }
        }
        tracks
    }

    fn add_subtitle(&self, decoder: Ptr, uri: &CStr) -> Result<(), &'static str> {
        if unsafe { (self.add_slave)(decoder, SUBTITLE_SLAVE, uri.as_ptr(), true) } != 0 {
            return Err("The player could not add this subtitle file.");
        }
        Ok(())
    }
}
impl Drop for Vlc {
    fn drop(&mut self) {
        unsafe {
            FreeLibrary(self.module as _);
        }
    }
}

fn runtime(resource_dir: Option<PathBuf>) -> Option<PathBuf> {
    // Development can point at an explicitly selected portable x64 runtime.
    #[cfg(debug_assertions)]
    let override_dir = std::env::var_os("MEDIAMARK_LIBVLC_DIR").map(PathBuf::from);
    #[cfg(not(debug_assertions))]
    let override_dir: Option<PathBuf> = None;
    let bundled = resource_dir.map(|path| path.join("libvlc"));
    let normal =
        std::env::var_os("ProgramFiles").map(|path| PathBuf::from(path).join("VideoLAN/VLC"));
    [override_dir, bundled, normal]
        .into_iter()
        .flatten()
        .find_map(checked_runtime)
}

fn checked_runtime(directory: PathBuf) -> Option<PathBuf> {
    if !directory.is_absolute() || !directory.join("plugins").is_dir() {
        return None;
    }
    let dll = directory.join("libvlc.dll");
    for part in dll.ancestors() {
        use std::os::windows::fs::MetadataExt;
        if std::fs::symlink_metadata(part).ok()?.file_attributes() & 0x400 != 0 {
            return None;
        }
    }
    dll.is_file().then_some(dll)
}

fn on_window<T: Send + 'static>(
    window: &WebviewWindow,
    task: impl FnOnce() -> T + Send + 'static,
) -> Result<T, &'static str> {
    let (sender, receiver) = mpsc::sync_channel(1);
    window
        .run_on_main_thread(move || {
            let _ = sender.send(task());
        })
        .map_err(|_| UNAVAILABLE)?;
    receiver
        .recv_timeout(std::time::Duration::from_secs(3))
        .map_err(|_| UNAVAILABLE)
}

struct Surface {
    window: WebviewWindow,
    child: usize,
    fullscreen: bool,
    pointer: Option<(i32, i32)>,
}
impl Surface {
    fn create(window: WebviewWindow) -> Result<Self, &'static str> {
        let parent = window.hwnd().map_err(|_| UNAVAILABLE)?.0 as usize;
        let child = on_window(&window, move || unsafe {
            CreateWindowExW(
                0,
                windows_sys::w!("STATIC"),
                std::ptr::null(),
                WS_CHILD | WS_CLIPCHILDREN | WS_CLIPSIBLINGS,
                0,
                0,
                1,
                1,
                parent as HWND,
                std::ptr::null_mut(),
                std::ptr::null_mut(),
                std::ptr::null(),
            ) as usize
        })?;
        if child == 0 {
            return Err(UNAVAILABLE);
        }
        Ok(Self {
            window,
            child,
            fullscreen: false,
            pointer: None,
        })
    }
}
impl Drop for Surface {
    fn drop(&mut self) {
        if self.fullscreen {
            let _ = self.window.set_fullscreen(false);
        }
        let child = self.child;
        let _ = self.window.run_on_main_thread(move || unsafe {
            DestroyWindow(child as HWND);
        });
    }
}

struct Player {
    id: String,
    decoder: usize,
    instance: usize,
    media: usize,
    surface: Surface,
    api: Vlc,
    subtitle_files: HashSet<CString>,
}
impl Player {
    fn open(id: String, window: WebviewWindow, path: &Path) -> Result<Self, &'static str> {
        use tauri::Manager;
        let api = Vlc::load(&runtime(window.path().resource_dir().ok()).ok_or(UNAVAILABLE)?)?;
        let surface = Surface::create(window)?;
        let source = CString::new(path.to_str().ok_or(UNAVAILABLE)?).map_err(|_| UNAVAILABLE)?;
        let flags = [
            c"--ignore-config".as_ptr(),
            c"--no-metadata-network-access".as_ptr(),
            c"--no-video-title-show".as_ptr(),
            c"--no-sub-autodetect-file".as_ptr(),
            c"--quiet".as_ptr(),
        ];
        unsafe {
            let instance = (api.new)(flags.len() as i32, flags.as_ptr());
            if instance.is_null() {
                return Err(UNAVAILABLE);
            }
            let media = (api.new_path)(instance, source.as_ptr());
            if media.is_null() {
                (api.release)(instance);
                return Err(UNAVAILABLE);
            }
            let decoder = (api.new_player)(media);
            if decoder.is_null() {
                (api.release_media)(media);
                (api.release)(instance);
                return Err(UNAVAILABLE);
            }
            (api.set_hwnd)(decoder, surface.child as HWND);
            (api.mouse)(decoder, 0);
            (api.keys)(decoder, 0);
            Ok(Self {
                id,
                decoder: decoder as usize,
                instance: instance as usize,
                media: media as usize,
                surface,
                api,
                subtitle_files: HashSet::new(),
            })
        }
    }
    fn snapshot(&self) -> Snapshot {
        let decoder = self.decoder as Ptr;
        unsafe {
            let mut statistics = MediaStats::default();
            (self.api.stats)(self.media as Ptr, &mut statistics);
            Snapshot {
                position_ms: (self.api.time)(decoder),
                duration_ms: (self.api.duration)(decoder),
                state: (self.api.state)(decoder),
                rate: (self.api.get_rate)(decoder),
                seekable: (self.api.seekable)(decoder) != 0,
                displayed_frames: statistics.displayed,
                played_audio_buffers: statistics.played_audio,
                subtitle_track: (self.api.get_spu)(decoder),
                subtitle_tracks: self.api.subtitle_tracks(decoder),
            }
        }
    }
}
impl Drop for Player {
    fn drop(&mut self) {
        unsafe {
            (self.api.stop)(self.decoder as Ptr);
            (self.api.release_player)(self.decoder as Ptr);
            (self.api.release_media)(self.media as Ptr);
            (self.api.release)(self.instance as Ptr);
        }
    }
}

#[derive(Serialize)]
pub struct Snapshot {
    position_ms: i64,
    duration_ms: i64,
    state: i32,
    rate: f32,
    seekable: bool,
    displayed_frames: i32,
    played_audio_buffers: i32,
    subtitle_track: i32,
    subtitle_tracks: Vec<SubtitleTrack>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Cutout {
    left: i32,
    top: i32,
    right: i32,
    bottom: i32,
    corner_radius: i32,
}

impl Cutout {
    fn create_region(&self) -> HRGN {
        unsafe {
            if self.corner_radius == 0 {
                return CreateRectRgn(self.left, self.top, self.right, self.bottom);
            }
            let diameter = 2 * self.corner_radius;
            // Match the half-open bounds of CreateRectRgn. GDI omits the last
            // row and column of the rounded region without this adjustment.
            CreateRoundRectRgn(
                self.left,
                self.top,
                self.right + 1,
                self.bottom + 1,
                diameter,
                diameter,
            )
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use windows_sys::Win32::Graphics::Gdi::PtInRegion;

    struct TemporaryDirectory(PathBuf);

    impl TemporaryDirectory {
        fn create() -> Self {
            let mut nonce = [0; 8];
            getrandom::fill(&mut nonce).unwrap();
            let path = std::env::temp_dir().join(format!(
                "mediamark-subtitles-{:x}",
                u64::from_ne_bytes(nonce)
            ));
            std::fs::create_dir(&path).unwrap();
            Self(path)
        }
    }

    impl Drop for TemporaryDirectory {
        fn drop(&mut self) {
            let _ = std::fs::remove_dir_all(&self.0);
        }
    }

    #[test]
    fn subtitle_validation_requires_bounded_local_text() {
        let directory = TemporaryDirectory::create();
        let path = directory.0.join("Fixture & # \u{e9}.srt");
        std::fs::write(
            &path,
            b"1\n00:00:00,100 --> 00:00:03,000\nSynthetic subtitle\n",
        )
        .unwrap();
        let uri = subtitle_uri(&path).unwrap();
        assert!(
            uri.to_str()
                .unwrap()
                .ends_with("Fixture%20&%20%23%20%C3%A9.srt")
        );
        let invalid = directory.0.join("invalid.srt");
        std::fs::write(&invalid, b"Invalid content").unwrap();
        assert_eq!(subtitle_uri(&invalid), Err(INVALID_SUBTITLE));
        std::fs::write(&invalid, vec![b'x'; SUBTITLE_SIZE as usize + 1]).unwrap();
        assert_eq!(subtitle_uri(&invalid), Err(INVALID_SUBTITLE));
        assert_eq!(
            subtitle_uri(Path::new(r"\\server\share\subtitle.srt")),
            Err(INVALID_SUBTITLE)
        );
    }

    #[test]
    #[ignore = "requires the staged x64 libVLC runtime"]
    fn native_subtitles_load_and_switch_without_restarting_video() {
        use std::{
            io::Write,
            thread::sleep,
            time::{Duration, Instant},
        };

        let library = Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("binaries")
            .join("libvlc")
            .join("libvlc.dll");
        let api = Vlc::load(&library).expect("stage the bundled VideoLAN runtime first");
        let directory = TemporaryDirectory::create();
        let media_path = directory.0.join("fixture.y4m");
        let mut video = File::create(&media_path).unwrap();
        video
            .write_all(b"YUV4MPEG2 W64 H48 F10:1 Ip A1:1 C420jpeg\n")
            .unwrap();
        for _ in 0..150 {
            video.write_all(b"FRAME\n").unwrap();
            video.write_all(&[128; 64 * 48 * 3 / 2]).unwrap();
        }
        drop(video);
        let srt = directory.0.join("Fixture & # \u{e9}.srt");
        let vtt = directory.0.join("Second track.vtt");
        std::fs::write(
            &srt,
            b"1\n00:00:00,100 --> 00:00:14,000\nSynthetic first track\n",
        )
        .unwrap();
        std::fs::write(
            &vtt,
            b"WEBVTT\n\n00:00:00.100 --> 00:00:14.000\nSynthetic second track\n",
        )
        .unwrap();

        struct Playback<'a> {
            api: &'a Vlc,
            instance: Ptr,
            media: Ptr,
            decoder: Ptr,
        }
        impl Drop for Playback<'_> {
            fn drop(&mut self) {
                unsafe {
                    (self.api.stop)(self.decoder);
                    (self.api.release_player)(self.decoder);
                    (self.api.release_media)(self.media);
                    (self.api.release)(self.instance);
                }
            }
        }
        let flags = [
            c"--ignore-config".as_ptr(),
            c"--no-sub-autodetect-file".as_ptr(),
            c"--no-metadata-network-access".as_ptr(),
            c"--vout=dummy".as_ptr(),
            c"--aout=dummy".as_ptr(),
        ];
        let path = CString::new(media_path.to_str().unwrap()).unwrap();
        unsafe {
            let instance = (api.new)(flags.len() as i32, flags.as_ptr());
            assert!(!instance.is_null());
            let media = (api.new_path)(instance, path.as_ptr());
            assert!(!media.is_null());
            let decoder = (api.new_player)(media);
            assert!(!decoder.is_null());
            let _playback = Playback {
                api: &api,
                instance,
                media,
                decoder,
            };
            let wait_for = |condition: &dyn Fn() -> bool| {
                let timeout = Instant::now() + Duration::from_secs(3);
                while !condition() {
                    assert!(
                        Instant::now() < timeout,
                        "libVLC did not reach the expected subtitle or playback state"
                    );
                    sleep(Duration::from_millis(30));
                }
            };
            api.add_subtitle(decoder, &subtitle_uri(&srt).unwrap())
                .unwrap();
            assert_eq!((api.play)(decoder), 0);
            wait_for(&|| (api.state)(decoder) == 3 && (api.get_spu)(decoder) >= 0);
            let first = (api.get_spu)(decoder);
            assert_eq!(api.subtitle_tracks(decoder).len(), 1);
            (api.pause)(decoder, 1);
            wait_for(&|| (api.state)(decoder) == 4);

            api.add_subtitle(decoder, &subtitle_uri(&vtt).unwrap())
                .unwrap();
            wait_for(&|| (api.get_spu)(decoder) >= 0 && (api.get_spu)(decoder) != first);
            assert_eq!(api.subtitle_tracks(decoder).len(), 2);
            assert_eq!((api.state)(decoder), 4);
            assert_eq!((api.set_spu)(decoder, -1), 0);
            wait_for(&|| (api.get_spu)(decoder) == -1);
            assert_eq!((api.set_spu)(decoder, first), 0);
            wait_for(&|| (api.get_spu)(decoder) == first);
        }
    }

    #[test]
    fn rounded_dock_cutout_preserves_video_in_each_corner() {
        let dock = Cutout {
            left: 50,
            top: 30,
            right: 750,
            bottom: 170,
            corner_radius: 19, // A 15 CSS-pixel radius at 125% scaling.
        };
        let region = dock.create_region();
        assert!(!region.is_null());
        let includes = |x, y| unsafe { PtInRegion(region, x, y) != 0 };
        let corners = [(50, 30), (749, 30), (50, 169), (749, 169)].map(|(x, y)| includes(x, y));
        let edges = [(400, 30), (400, 169), (50, 100), (749, 100)].map(|(x, y)| includes(x, y));
        let center = includes(400, 100);
        unsafe { DeleteObject(region) };
        assert_eq!(corners, [false; 4]);
        assert_eq!(edges, [true; 4]);
        assert!(center);
    }
}

#[derive(Deserialize)]
#[serde(tag = "kind", rename_all = "snake_case", deny_unknown_fields)]
pub enum Action {
    Open {
        asset: String,
    },
    Bounds {
        x: i32,
        y: i32,
        width: i32,
        height: i32,
        clip_top: i32,
        clip_bottom: i32,
        cutout: Option<Cutout>,
    },
    Play,
    Pause,
    Snapshot,
    AddSubtitle,
    SelectSubtitle {
        track: i32,
    },
    Close,
    Seek {
        position_ms: i64,
    },
    Rate {
        rate: f32,
    },
    Volume {
        volume: i32,
    },
    Fullscreen {
        enabled: bool,
    },
}

#[derive(Default)]
pub struct NativePlayerState(Mutex<Option<Player>>);

#[tauri::command]
pub async fn native_player_available(app: tauri::AppHandle) -> bool {
    use tauri::Manager;
    let root = app.path().resource_dir().ok();
    tauri::async_runtime::spawn_blocking(move || {
        runtime(root).is_some_and(|path| Vlc::load(&path).is_ok())
    })
    .await
    .unwrap_or(false)
}

#[tauri::command]
pub async fn native_pointer_activity(
    window: WebviewWindow,
    app: tauri::AppHandle,
    id: String,
) -> bool {
    use tauri::Manager;
    if window.label() != "main" {
        return false;
    }
    tauri::async_runtime::spawn_blocking(move || {
        let state = app.state::<NativePlayerState>();
        let Ok(mut locked) = state.0.try_lock() else {
            return false;
        };
        let Some(player) = locked
            .as_mut()
            .filter(|player| player.id == id && player.surface.fullscreen)
        else {
            return false;
        };
        let Ok(parent) = window.hwnd() else {
            return false;
        };
        let mut point = POINT::default();
        if unsafe {
            !std::ptr::eq(GetForegroundWindow(), parent.0) || GetCursorPos(&mut point) == 0
        } {
            player.surface.pointer = None;
            return false;
        }
        let current = (point.x, point.y);
        let previous = player.surface.pointer.replace(current);
        previous.is_some_and(|old| old != current)
    })
    .await
    .unwrap_or(false)
}

#[tauri::command]
pub async fn native_player(
    window: WebviewWindow,
    app: tauri::AppHandle,
    id: String,
    action: Action,
) -> Result<Option<Snapshot>, &'static str> {
    use tauri::Manager;
    if window.label() != "main"
        || id.len() != 36
        || !id.bytes().all(|b| b.is_ascii_hexdigit() || b == b'-')
    {
        return Err(UNAVAILABLE);
    }
    tauri::async_runtime::spawn_blocking(move || {
        let state = app.state::<NativePlayerState>();
        let subtitle = if matches!(action, Action::AddSubtitle) {
            {
                let locked = state.0.lock().map_err(|_| UNAVAILABLE)?;
                let player = locked
                    .as_ref()
                    .filter(|player| player.id == id)
                    .ok_or(UNAVAILABLE)?;
                if player.subtitle_files.len() >= MAX_SUBTITLE_FILES {
                    return Err("This player already has 16 added subtitle files.");
                }
            }
            let Some(path) = rfd::FileDialog::new()
                .set_parent(&window)
                .set_title("Add subtitles")
                .add_filter("Subtitle files", SUBTITLE_EXTENSIONS)
                .pick_file()
            else {
                return Ok(None);
            };
            Some(subtitle_uri(&path)?)
        } else {
            None
        };
        let mut locked = state.0.lock().map_err(|_| UNAVAILABLE)?;
        if let Action::Open { asset } = action {
            if locked.is_some() {
                return Err("A native player is already open");
            }
            let connection = crate::api_bootstrap(app.state::<crate::SidecarState>())?;
            let path = crate::media::original_path(&connection, &asset)?;
            *locked = Some(Player::open(id, window, &path)?);
            return Ok(None);
        }
        if matches!(action, Action::Close) {
            if locked.as_ref().is_some_and(|player| player.id == id) {
                locked.take();
            }
            return Ok(None);
        }
        let player = locked
            .as_mut()
            .filter(|player| player.id == id)
            .ok_or(UNAVAILABLE)?;
        let decoder = player.decoder as Ptr;
        match action {
            Action::Bounds {
                x,
                y,
                width,
                height,
                clip_top,
                clip_bottom,
                cutout,
            } => {
                if width < 0
                    || height < 0
                    || width > 16384
                    || height > 16384
                    || !(-16384..=16384).contains(&x)
                    || !(-16384..=16384).contains(&y)
                    || !(0..=height).contains(&clip_top)
                    || !(clip_top..=height).contains(&clip_bottom)
                    || cutout.as_ref().is_some_and(|area| {
                        !(0..=width).contains(&area.left)
                            || !(area.left..=width).contains(&area.right)
                            || !(0..=height).contains(&area.top)
                            || !(area.top..=height).contains(&area.bottom)
                            || !(0..=(area.right - area.left).min(area.bottom - area.top) / 2)
                                .contains(&area.corner_radius)
                    })
                {
                    return Err(UNAVAILABLE);
                }
                let child = player.surface.child;
                on_window(&window, move || unsafe {
                    let hwnd = child as HWND;
                    if width == 0 || clip_top == clip_bottom {
                        ShowWindow(hwnd, SW_HIDE);
                        return;
                    }
                    let region = CreateRectRgn(0, clip_top, width, clip_bottom);
                    if let Some(area) = cutout.filter(|_| !region.is_null()) {
                        let dock = area.create_region();
                        if !dock.is_null() {
                            CombineRgn(region, region, dock, RGN_DIFF);
                            DeleteObject(dock);
                        }
                    }
                    if !region.is_null() && SetWindowRgn(hwnd, region, 1) == 0 {
                        DeleteObject(region);
                    }
                    SetWindowPos(hwnd, HWND_TOP, x, y, width, height, SWP_NOACTIVATE);
                    ShowWindow(hwnd, SW_SHOWNOACTIVATE);
                })?;
                return Ok(None);
            }
            Action::Snapshot => {}
            Action::AddSubtitle => {
                let uri = subtitle.ok_or(INVALID_SUBTITLE)?;
                if player.subtitle_files.contains(&uri) {
                    return Err(
                        "This subtitle file is already added. Choose it from Subtitle track.",
                    );
                }
                if player.subtitle_files.len() >= MAX_SUBTITLE_FILES {
                    return Err("This player already has 16 added subtitle files.");
                }
                player.api.add_subtitle(decoder, &uri)?;
                player.subtitle_files.insert(uri);
            }
            Action::SelectSubtitle { track } => {
                if track != -1
                    && !player
                        .api
                        .subtitle_tracks(decoder)
                        .iter()
                        .any(|item| item.id == track)
                    || unsafe { (player.api.set_spu)(decoder, track) } != 0
                {
                    return Err("The player could not switch subtitle tracks.");
                }
            }
            Action::Play => {
                if unsafe { (player.api.play)(decoder) } != 0 {
                    return Err(UNAVAILABLE);
                }
            }
            Action::Pause => unsafe {
                (player.api.pause)(decoder, 1);
            },
            Action::Seek { position_ms } => {
                let snapshot = player.snapshot();
                if !snapshot.seekable || !(0..=snapshot.duration_ms).contains(&position_ms) {
                    return Err(UNAVAILABLE);
                }
                unsafe {
                    (player.api.seek)(decoder, position_ms);
                }
            }
            Action::Rate { rate } => {
                if ![0.5, 0.75, 1.0, 1.25, 1.5, 2.0].contains(&rate)
                    || unsafe { (player.api.rate)(decoder, rate) } != 0
                {
                    return Err(UNAVAILABLE);
                }
            }
            Action::Volume { volume } => {
                if !(0..=100).contains(&volume)
                    || unsafe { (player.api.volume)(decoder, volume) } != 0
                {
                    return Err(UNAVAILABLE);
                }
            }
            Action::Fullscreen { enabled } => {
                player
                    .surface
                    .window
                    .set_fullscreen(enabled)
                    .map_err(|_| UNAVAILABLE)?;
                player.surface.fullscreen = enabled;
                player.surface.pointer = None;
                return Ok(None);
            }
            Action::Open { .. } | Action::Close => unreachable!(),
        }
        Ok(Some(player.snapshot()))
    })
    .await
    .map_err(|_| UNAVAILABLE)?
}
