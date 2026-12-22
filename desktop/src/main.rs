//! Inspect a local signed pair without giving any authority to its contents.
#![forbid(unsafe_code)]

mod choose;
mod inspect;
mod pair;
mod window;
use inspect::Pair;
use std::process::ExitCode;

const HELP: &str = "Komori offline signed-build inspector

Usage: komori
       komori MANIFEST HTML
       komori --inspect MANIFEST HTML
       komori --help

No arguments opens GTK. Two paths opens GTK with a signed JSON manifest
and its exact HTML artifact. --inspect prints a report without a display.
Neither mode executes HTML, grants permissions or contacts relays.

Inputs must be local regular files, not final symlinks or devices.
Limits: manifest 64 KiB; HTML 4 MiB; UTF-8 HTML.
Verification checks the event signature and the exact signed HTML hash.
Changed bytes: select the original matching pair. Do not edit or re-sign it.
Required domains unavailable: select a build without those requirements.
Optional requests may verify; no domains are available in this inspector.
Refusal may hide declarations. Missing output does not mean no requests.
Identifiers and domain lists are escaped, bounded previews.

Exit codes for --inspect: 0 verified; 1 refused or unreadable; 2 usage error.
--help and -h print this help and exit 0 without opening GTK or input files.";

fn main() -> ExitCode {
    let args: Vec<_> = std::env::args_os().skip(1).collect();
    match args.as_slice() {
        [flag] if flag == "--help" || flag == "-h" => {
            println!("{HELP}");
            ExitCode::SUCCESS
        }
        [flag, manifest, html] if flag == "--inspect" => {
            let report = Pair::new(manifest, html).inspect();
            println!(
                "{}\n{}\n{}\n{}",
                report.title,
                report.identity,
                report.domains,
                inspect::POLICY
            );
            if report.verified {
                ExitCode::SUCCESS
            } else {
                ExitCode::FAILURE
            }
        }
        [] => window::run(None),
        [manifest, html] if manifest != "--inspect" => window::run(Some(Pair::new(manifest, html))),
        _ => {
            eprintln!("Usage: komori | komori [--inspect] MANIFEST HTML");
            ExitCode::from(2)
        }
    }
}
