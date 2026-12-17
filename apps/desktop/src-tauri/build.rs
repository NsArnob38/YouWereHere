fn main() {
    tauri_build::try_build(tauri_build::Attributes::new().app_manifest(
        tauri_build::AppManifest::new().commands(&[
            "sidecar_status",
            "api_bootstrap",
            "restart_sidecar",
            "select_media_files",
            "select_media_folder",
            "prepare_media_file",
            "native_player_available",
            "native_pointer_activity",
            "native_player",
            "open_youtube_bookmark",
            "open_episode_bookmark",
        ]),
    ))
    .expect("MediaMark capability generation failed");
}
