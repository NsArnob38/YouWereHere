fn main() {
    tauri_build::try_build(tauri_build::Attributes::new().app_manifest(
        tauri_build::AppManifest::new().commands(&["sidecar_status", "api_bootstrap"]),
    ))
    .expect("MediaMark capability generation failed");
}
