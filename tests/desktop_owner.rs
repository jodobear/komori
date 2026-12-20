//! Actual private-pipe regression tests, independent of external checker.
use serde_json::Value;
use std::fs::{File, OpenOptions};
use std::io::{Read, Write};
use std::os::fd::AsRawFd;
use std::os::unix::fs::OpenOptionsExt;
use std::process::{Child, Command, Stdio};
use std::time::{Duration, Instant};
struct Process {
    child: Child,
    output: File,
    bytes: Vec<u8>,
}
impl Process {
    fn new() -> Self {
        let child = Command::new(env!("CARGO_BIN_EXE_desktop-owner"))
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .spawn()
            .unwrap();
        let fd = child.stdout.as_ref().unwrap().as_raw_fd();
        let output = OpenOptions::new()
            .read(true)
            .custom_flags(0x800)
            .open(format!("/proc/self/fd/{fd}"))
            .unwrap();
        let mut p = Self {
            child,
            output,
            bytes: vec![],
        };
        let ready = p.row(Duration::from_secs(1));
        assert_eq!(ready["event"], "ready");
        assert_eq!(ready["active"], 0);
        p
    }
    fn write(&mut self, bytes: &[u8]) {
        self.child.stdin.as_mut().unwrap().write_all(bytes).unwrap();
    }
    fn row(&mut self, timeout: Duration) -> Value {
        let until = Instant::now() + timeout;
        loop {
            assert!(Instant::now() < until, "record deadline");
            if let Some(i) = self.bytes.iter().position(|b| *b == b'\n') {
                return serde_json::from_slice(&self.bytes.drain(..=i).collect::<Vec<_>>())
                    .unwrap();
            }
            let mut bytes = [0; 4096];
            match self.output.read(&mut bytes) {
                Ok(0) => panic!("unexpected output EOF"),
                Ok(n) => {
                    self.bytes.extend_from_slice(&bytes[..n]);
                    assert!(self.bytes.len() <= 16 * 1024);
                }
                Err(e) if e.kind() == std::io::ErrorKind::WouldBlock => {
                    std::thread::sleep(Duration::from_millis(2))
                }
                Err(e) => panic!("{e}"),
            }
        }
    }
    fn call(&mut self, bytes: &[u8]) -> Value {
        self.write(bytes);
        self.row(Duration::from_secs(1))
    }
    fn admit(&mut self) -> Value {
        assert_eq!(self.call(b"approve A\n")["active"], 0);
        let v = self.call(b"reconnect A\n");
        assert_eq!(v["admitted"], 1);
        assert_eq!(v["panels"]["A"]["snapshot"]["pending_read"], true);
        v
    }
    fn exit(&mut self, code: i32) {
        let until = Instant::now() + Duration::from_secs(1);
        loop {
            assert!(Instant::now() < until, "exit deadline");
            if let Some(status) = self.child.try_wait().unwrap() {
                assert_eq!(status.code(), Some(code));
                break;
            }
            std::thread::sleep(Duration::from_millis(2));
        }
        let mut rest = Vec::new();
        self.child
            .stderr
            .take()
            .unwrap()
            .read_to_end(&mut rest)
            .unwrap();
        assert!(rest.is_empty());
        let mut extra = [0; 1];
        assert_eq!(self.output.read(&mut extra).unwrap(), 0);
        assert!(self.bytes.is_empty());
    }
}
impl Drop for Process {
    fn drop(&mut self) {
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}
#[test]
fn malformed_active_input_clears_authority_and_exits_two() {
    for bad in [
        b"next A\r\n".as_slice(),
        b"next A\0\n",
        b"\xff\n",
        b" next A\n",
        b"next  A\n",
        b"next A \n",
        b"wat\n",
        b"approve C\n",
        b"approve A author\n",
    ] {
        let mut p = Process::new();
        p.admit();
        p.call(b"approve B\n");
        p.call(b"reconnect B\n");
        let final_row = p.call(bad);
        assert_eq!(final_row["event"], "stopped");
        assert_eq!(final_row["error"], "InvalidCommand");
        assert_eq!(final_row["active"], 0);
        assert_eq!(final_row["panels"]["B"]["snapshot"], Value::Null);
        assert_eq!(final_row["panels"]["A"]["snapshot"], Value::Null);
        assert_eq!(final_row["panels"]["A"]["approved"], false);
        p.exit(2);
    }
}
#[test]
fn eof_truncation_oversize_and_queue_pressure_stop_active_owner() {
    for (bytes, error, eof) in [
        (b"approve A".as_slice(), "TruncatedCommand", true),
        (b"".as_slice(), "InputEof", true),
        (&[b'x'; 33], "CommandTooLong", false),
    ] {
        let mut p = Process::new();
        p.admit();
        p.write(bytes);
        if eof {
            p.child.stdin.take();
        }
        let row = p.row(Duration::from_secs(1));
        assert_eq!(row["error"], error);
        assert_eq!(row["active"], 0);
        p.exit(2);
    }
    let mut p = Process::new();
    p.admit();
    let row = p.call(&b"next A\n".repeat(17));
    assert_eq!(row["error"], "QueueFull");
    assert_eq!(row["active"], 0);
    p.exit(2);
}
#[test]
fn partial_input_cannot_prevent_real_populated_timeout() {
    let mut p = Process::new();
    let admitted = p.admit();
    let populated = p.call(b"next A\n");
    assert_eq!(populated["panels"]["A"]["snapshot"]["revision"], 1);
    let start = Instant::now();
    p.write(b"appro");
    let timeout = p.row(Duration::from_secs(6));
    assert!(start.elapsed() >= Duration::from_millis(4900));
    assert_eq!(timeout["event"], "timeout");
    let delta = timeout["elapsed_ms"].as_u64().unwrap() - admitted["elapsed_ms"].as_u64().unwrap();
    assert!((5000..=6000).contains(&delta));
    let before = &populated["panels"]["A"]["snapshot"];
    let after = &timeout["panels"]["A"]["snapshot"];
    for key in ["cache", "results", "current", "revision"] {
        assert_eq!(before[key], after[key]);
    }
    assert_eq!(after["terminal"], "Timeout");
    assert_eq!(after["pending_read"], false);
    p.child.stdin.take();
    assert_eq!(p.row(Duration::from_secs(1))["error"], "TruncatedCommand");
    p.exit(2);
}
#[test]
fn active_quit_and_broken_output_have_bounded_exit() {
    let mut p = Process::new();
    p.admit();
    p.call(b"approve B\n");
    p.call(b"reconnect B\n");
    let row = p.call(b"quit\n");
    assert_eq!(row["stopped"], true);
    assert_eq!(row["active"], 0);
    p.exit(0);
    let mut p = Process::new();
    p.admit();
    p.child.stdout.take();
    drop(std::mem::replace(
        &mut p.output,
        File::open("/dev/null").unwrap(),
    ));
    p.child
        .stdin
        .as_mut()
        .unwrap()
        .write_all(b"next A\n")
        .unwrap();
    let until = Instant::now() + Duration::from_secs(1);
    loop {
        assert!(Instant::now() < until);
        if let Some(s) = p.child.try_wait().unwrap() {
            assert!(!s.success());
            break;
        }
        std::thread::sleep(Duration::from_millis(2));
    }
    // Restore a harmless file so Drop still owns a complete value.
    p.output = File::open("/dev/null").unwrap();
}

#[test]
fn silent_pipe_expires_without_another_command() {
    let mut p = Process::new();
    let admission = p.admit();
    let row = p.row(Duration::from_secs(6));
    assert_eq!(row["event"], "timeout");
    assert_eq!(row["panels"]["A"]["phase"], "timed_out");
    let delta = row["elapsed_ms"].as_u64().unwrap() - admission["elapsed_ms"].as_u64().unwrap();
    assert!((5000..=6000).contains(&delta));
    assert_eq!(p.call(b"quit\n")["active"], 0);
    p.exit(0);
}
#[test]
fn blocked_output_stops_without_blocking_on_full_pipe() {
    let mut p = Process::new();
    p.admit();
    p.call(b"next A\n");
    let fd = p.child.stdin.as_ref().unwrap().as_raw_fd();
    let mut writer = OpenOptions::new()
        .write(true)
        .custom_flags(0x800)
        .open(format!("/proc/self/fd/{fd}"))
        .unwrap();
    let until = Instant::now() + Duration::from_secs(1);
    loop {
        assert!(Instant::now() < until, "blocked output exit deadline");
        if let Some(status) = p.child.try_wait().unwrap() {
            assert!(!status.success());
            let mut error = String::new();
            p.child
                .stderr
                .take()
                .unwrap()
                .read_to_string(&mut error)
                .unwrap();
            assert!(error.contains("OutputBlocked"), "{error}");
            break;
        }
        match writer.write(b"reconnect A\n") {
            Ok(12) => {}
            Ok(n) => panic!("partial tiny command: {n}"),
            Err(e)
                if matches!(
                    e.kind(),
                    std::io::ErrorKind::WouldBlock | std::io::ErrorKind::BrokenPipe
                ) => {}
            Err(e) => panic!("{e}"),
        }
        std::thread::sleep(Duration::from_millis(4));
    }
}

#[test]
fn finite_approval_expires_without_read_timeout_and_restart_is_empty() {
    let f: Value =
        serde_json::from_str(include_str!("../dev/headless/signed-fixtures.json")).unwrap();
    for active in [false, true] {
        let mut p = Process::new();
        p.call(b"approve B\n");
        p.call(b"reconnect B\n");
        p.call(b"next B\n");
        let approved = p.call(b"approve-expiring A\n");
        assert_eq!(approved["panels"]["A"]["phase"], "approved");
        if active {
            p.call(b"reconnect A\n");
            p.call(b"next A\n");
            p.call(b"next A\n");
        }
        if !active {
            p.write(b"recon");
        }
        let expired = p.row(Duration::from_secs(2));
        assert_eq!(expired["event"], "expired");
        assert_eq!(expired["ack"], Value::Null);
        let delta =
            expired["elapsed_ms"].as_u64().unwrap() - approved["elapsed_ms"].as_u64().unwrap();
        assert!((1000..=2000).contains(&delta));
        assert_eq!(
            expired["panels"]["A"],
            serde_json::json!({"phase":"expired","approved":false,"incarnation":null,"snapshot":null})
        );
        let b_expected = serde_json::json!({"results":[f["HIGH_42"]["id"]],"cache":[[f["HIGH_42"],["wss://r2.example/"]]],"current":f["HIGH_42"]["id"],"revision":1,"diagnostics":[],"source":"wss://r2.example/","caller":"B","pending_read":true,"queued_callbacks":0,"terminal":null});
        assert_eq!(expired["panels"]["B"]["snapshot"], b_expected);
        let refused = if active {
            p.call(b"reconnect A\n")
        } else {
            p.call(b"nect A\n")
        };
        assert_eq!(refused["error"], "Revoked");
        p.call(b"approve A\n");
        let fresh = p.call(b"reconnect A\n");
        let empty = serde_json::json!({"results":[],"cache":[],"current":null,"revision":0,"diagnostics":[],"source":"wss://r1.example/","caller":"A","pending_read":true,"queued_callbacks":0,"terminal":null});
        assert_eq!(fresh["panels"]["A"]["snapshot"], empty);
        let renewed = p.call(b"next A\n");
        assert_eq!(
            renewed["panels"]["A"]["snapshot"]["current"],
            f["OLD_41"]["id"]
        );
        assert_eq!(renewed["panels"]["B"]["snapshot"], b_expected);
        p.call(b"quit\n");
        p.exit(0);
        let mut restarted = Process::new();
        let refused = restarted.call(b"reconnect A\n");
        assert_eq!(refused["error"], "Revoked");
        assert_eq!(refused["admitted"], 0);
        for slot in ["A", "B"] {
            assert_eq!(
                refused["panels"][slot],
                serde_json::json!({"phase":"waiting","approved":false,"incarnation":null,"snapshot":null})
            );
        }
        restarted.call(b"approve A\n");
        let admitted = restarted.call(b"reconnect A\n");
        assert_eq!(admitted["panels"]["A"]["snapshot"], empty);
        restarted.call(b"quit\n");
        restarted.exit(0);
    }
}
