//! Deliberately faulty subprocesses, compiled only with the test-fixtures feature.
use mediamark_shell::supervisor::{OwnedSidecar, STARTUP_TIMEOUT};
use serde_json::{Value, json};
use std::io::{BufRead, Write};
use std::time::Duration;

fn main() {
    let args: Vec<String> = std::env::args().collect();
    if args[1] == "crash-owner" {
        let child = OwnedSidecar::start(std::path::Path::new(&args[2]), STARTUP_TIMEOUT).unwrap();
        std::fs::write(&args[3], child.id().to_string()).unwrap();
        std::thread::sleep(Duration::from_secs(60));
        drop(child);
        return;
    }
    let mut input = std::io::stdin().lock();
    let mut frame = String::new();
    input.read_line(&mut frame).unwrap();
    let bootstrap: Value = serde_json::from_str(&frame).unwrap();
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
                "protocol_version": if args[1] == "legacy" { 1 } else { 2 }, "type": "ready", "nonce": nonce,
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
