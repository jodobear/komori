//! Linux lab only. Own one GTK probe and its orphaned helpers inside the trial.

use std::io::{self, Write};
use std::os::unix::process::ExitStatusExt;
use std::process::{Command, ExitStatus, Stdio};
use std::sync::mpsc;
use std::thread;
use std::time::{Duration, Instant};

const PR_SET_CHILD_SUBREAPER: i32 = 36;
const ECHILD: i32 = 10;

unsafe extern "C" {
    fn prctl(option: i32, ...) -> i32;
    fn waitpid(pid: i32, status: *mut i32, options: i32) -> i32;
}

fn helpers(before_preview: bool) -> io::Result<Vec<[i32; 2]>> {
    let mut reaped: Vec<[i32; 2]> = Vec::new();
    loop {
        let mut raw = 0;
        // SAFETY: raw is writable. The probe has already been waited on.
        let pid = unsafe { waitpid(-1, &mut raw, 0) };
        if pid == -1 {
            let err = io::Error::last_os_error();
            if err.kind() == io::ErrorKind::Interrupted {
                continue;
            }
            if err.raw_os_error() == Some(ECHILD) {
                if reaped.is_empty() != before_preview {
                    return Err(io::Error::other(
                        "unexpected helper count for shutdown phase",
                    ));
                }
                return Ok(reaped);
            }
            return Err(err);
        }
        if reaped.iter().any(|row| row[0] == pid) {
            return Err(io::Error::other("duplicate helper"));
        }
        let status = ExitStatus::from_raw(raw);
        let code = status
            .code()
            .or_else(|| status.signal().map(|s| -s))
            .ok_or_else(|| io::Error::other("helper still live"))?;
        reaped.push([pid, code]);
    }
}

fn command() -> io::Result<String> {
    let mut line = String::new();
    io::stdin().read_line(&mut line)?;
    Ok(line)
}

fn main() -> io::Result<()> {
    // SAFETY: Linux takes an unsigned long switch and no pointers for this option.
    if unsafe { prctl(PR_SET_CHILD_SUBREAPER, 1_usize, 0_usize, 0_usize, 0_usize) } != 0 {
        return Err(io::Error::last_os_error());
    }
    let demo = std::path::Path::new("/lab/demo").is_file();
    let mut client = if demo {
        Command::new("/lab/demo")
    } else {
        let mut python = Command::new("/usr/bin/python3");
        python.args(["-IB", "/lab/probe.py"]);
        python
    };
    let workspace = matches!(
        std::env::var("CASE").as_deref(),
        Ok("author-workspace" | "author-replacement" | "author-replacement-close")
    );
    if workspace {
        client.env("WAYLAND_DEBUG", "client");
    }
    let mut probe = client
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .spawn()?;
    println!("client {}", probe.id());
    let mut output = probe.stdout.take().expect("piped probe output");
    let copy = thread::spawn(move || io::copy(&mut output, &mut io::stdout()));
    let mut input = probe.stdin.take().expect("piped probe input");
    if command()? != "go\n" {
        return Err(io::Error::other("expected go"));
    }
    writeln!(input, "go")?;
    if demo && !workspace {
        let interrupted = matches!(
            std::env::var("CASE").as_deref(),
            Ok("author-death" | "author-suspend")
        );
        let retry = std::env::var("CASE").as_deref() == Ok("author-retry");
        for expected in ["reload"]
            .into_iter()
            .chain(retry.then_some("retry"))
            .chain([if interrupted { "hold" } else { "retire" }])
        {
            if command()? != format!("{expected}\n") {
                return Err(io::Error::other("unexpected demo command"));
            }
            writeln!(input, "{expected}")?;
        }
    }
    if std::env::var("CASE").as_deref() == Ok("bind-overdue") {
        if command()? != "armed\n" {
            return Err(io::Error::other("missing diagnostic work"));
        }
        // Lab clock only. The renderer cannot advance its own callbacks.
        let deadline = Instant::now() + Duration::from_millis(500);
        thread::sleep(deadline.saturating_duration_since(Instant::now()));
        println!("overdue");
    }
    let shutdown = command()?;
    let before_preview = shutdown == "stop-empty\n";
    let quit = match shutdown.as_str() {
        "stop\n" => true,
        "stop-empty\n" if workspace => true,
        "loss\n" => false,
        "deadline\n" => {
            let deadline = Instant::now() + Duration::from_millis(500);
            thread::sleep(deadline.saturating_duration_since(Instant::now()));
            println!("expired");
            true
        }
        _ => return Err(io::Error::other("expected shutdown action")),
    };
    let deadline = Instant::now() + Duration::from_secs(5);
    if quit {
        writeln!(input, "quit")?;
    }

    let finish = move || {
        if quit {
            if command()? != "again\n" {
                return Err(io::Error::other("expected again"));
            }
            writeln!(input, "quit")?;
        }
        let status = probe.wait()?;
        let reaped = helpers(before_preview)?;
        copy.join().expect("probe output thread")?;
        if !status.success() {
            return Err(io::Error::other(format!("probe {status}")));
        }
        Ok(reaped)
    };
    // Waiting for "again", probe exit and ECHILD share the first stop's deadline.
    let (send, done) = mpsc::channel();
    thread::spawn(move || {
        let _ = send.send(finish());
    });
    let reaped = done
        .recv_timeout(deadline.saturating_duration_since(Instant::now()))
        .map_err(io::Error::other)??;
    if Instant::now() >= deadline {
        return Err(io::Error::other("late shutdown"));
    }
    println!("reaped {reaped:?}");
    Ok(())
}
