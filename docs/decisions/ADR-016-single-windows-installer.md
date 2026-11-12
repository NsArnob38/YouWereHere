# ADR-016: One stable Windows installer

2026-10-29. Accepted following the user's request for one EXE instead of separately named previews. Changes distribution under ADR-006/015; directory-mode Python and private supervision remain unchanged.

- Distribute one `dist/MediaMark-Setup.exe` through Tauri NSIS. It installs one current-user MediaMark app/Start-menu shortcut. Future releases update that installation. Internal app/backend/runtime files install together: this is a single-file installer, not a single-process portable application.
- Keep `MediaMark`, `io.mediamark.desktop` and application data-root selection unchanged. Existing history/consent/vault need no migration or inspection. No new autorun, updater service, permissions or collection consent.
- Use current-user mode, one Start-menu folder and app-version downgrade rejection. Skip WebView2 provisioning on this local target, where it is already installed; clean-machine prerequisite provisioning remains open.
- `Package-Desktop.ps1` builds locked sources and stages a hash-verified replacement at the fixed output. Build failure preserves the old installer; `-SkipBuild` only stages an existing build. Stop recommending named portable candidates to users. Existing artifacts, especially running copies, are not deleted. Test-only portable staging refuses a running target.
- Increase app version for future release upgrades; schema-version compatibility remains separately guarded. Versioned intermediate build output is internal, not a new user app.

Validation: locked NSIS build; read-only 7-Zip payload extraction and exact native/backend comparison (allowing only Tauri's fixed NSIS marker patch); bundled Python presence/no user database; relocated frozen backend with Python absent from PATH reading isolated synthetic history and stopping on pipe EOF. No installer execution, registry edits or user data access. Wizard install/repair/uninstall, installed native launch, signing, clean-VM and remote CI remain open.

Primary references: [Windows installers](https://v2.tauri.app/distribute/windows-installer/), [NSIS template](https://github.com/tauri-apps/tauri/blob/dev/crates/tauri-bundler/src/bundle/windows/nsis/installer.nsi), [bundle patching](https://github.com/tauri-apps/tauri/blob/dev/crates/tauri-bundler/src/bundle.rs). Installed CLI schema/generated NSIS script checked for the actual build.
