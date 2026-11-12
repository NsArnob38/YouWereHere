//! Deliberately faulty subprocesses, compiled only with the test-fixtures feature.
use mediamark_shell::supervisor::{OwnedSidecar, STARTUP_TIMEOUT};
use serde_json::{Value, json};
use std::io::{BufRead, Write};
use std::os::windows::process::CommandExt;
use std::time::Duration;

fn main() {
    let args: Vec<String> = std::env::args().collect();
    if args[1] == "sleep-external" {
        std::thread::sleep(Duration::from_secs(60));
        return;
    }
    if args[1] == "crash-owner" {
        let child = OwnedSidecar::start(
            std::path::Path::new(&args[2]),
            STARTUP_TIMEOUT,
            std::path::Path::new(&args[4]),
        )
        .unwrap();
        std::fs::write(&args[3], child.id().to_string()).unwrap();
        std::thread::sleep(Duration::from_secs(60));
        drop(child);
        return;
    }
    let mut input = std::io::stdin().lock();
    let mut frame = String::new();
    input.read_line(&mut frame).unwrap();
    let bootstrap: Value = serde_json::from_str(&frame).unwrap();
    if args[1] == "spawn-external" {
        let mut external = std::process::Command::new(std::env::current_exe().unwrap())
            .arg("sleep-external")
            .creation_flags(0x01000000 | 0x08000000)
            .stdin(std::process::Stdio::null())
            .stdout(std::process::Stdio::null())
            .stderr(std::process::Stdio::null())
            .spawn()
            .unwrap();
        std::fs::write(&args[2], external.id().to_string()).unwrap();
        // The test parent terminates its known escaped PID; reap while this
        // fixture remains alive without making the player owned by the job.
        std::thread::spawn(move || {
            let _ = external.wait();
        });
    }
    let nonce = if args[1] == "wrong-nonce" {
        json!("wrong")
    } else {
        bootstrap["nonce"].clone()
    };
    if args[1] == "hang" {
        std::thread::sleep(Duration::from_secs(60));
        return;
    }
    if args[1] == "oversize" {
        println!("{}", "x".repeat(4097));
    } else {
        println!(
            "{}",
            json!({
                "protocol_version": if args[1] == "legacy" { 2 } else { 3 }, "type": "ready", "nonce": nonce,
                "process_id": std::process::id(), "frozen": true, "port": if args[1] == "wrong-port" { 0 } else { 12345 },
            })
        );
    }
    std::io::stdout().flush().unwrap();
    if args[1] == "ignore-shutdown" {
        std::thread::sleep(Duration::from_secs(60));
    } else {
        let _ = input.read_line(&mut String::new());
    }
}
