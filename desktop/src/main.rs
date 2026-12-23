//! Inspect a local pair, decode an address or replay a signed recording.
#![forbid(unsafe_code)]

mod address;
mod choose;
mod inspect;
mod pair;
#[cfg(test)]
#[path = "../tests/support/pointers.rs"]
mod pointers;
mod replay;
mod window;
use inspect::Pair;
use std::process::ExitCode;

const HELP: &str = "Komori offline signed-build inspector

Usage: komori
       komori MANIFEST HTML
       komori --inspect MANIFEST HTML
       komori --inspect-address ADDRESS
       komori --replay ADDRESS DIRECTORY [--json]
       komori --recording DIRECTORY
       komori --help

Run without arguments to open GTK. Paste a bare naddr or nevent to inspect
its requested identity offline. Press Ctrl+Shift+O to choose a recording
folder, then Ctrl+Enter to resolve. Supply two paths to open a signed JSON
manifest and its exact HTML in GTK. Use ./ for names starting with a dash.
--inspect prints a report without a display. No mode executes HTML, grants
permissions or contacts relays.

--inspect-address decodes a bare naddr or nevent up to 1023 bytes.
It reports requested identity and relay hint count. It opens no input files
or display, contacts no relays, and verifies no event. On refusal, copy the
bare address again without a URL prefix or surrounding whitespace.

--replay checks one local recording. Put up to 16 original event files in
DIRECTORY/events and store each original HTML file under its signed SHA-256
in DIRECTORY, without an extension. Replay never follows a relay hint.
Append --json for a single versioned JSON result. Read manifest.pin to
repeat the exact event with komori --replay PIN DIRECTORY --json.
Try that pin against another recording to recheck a damaged artifact.
A pin alone does not verify HTML or allow launch. An invalid_description
means the signed winner lacks a nonblank description. Check action for
recovery guidance.
Exit codes for --replay: 0 verified, 1 refused or missing, 2 usage error.

--recording DIRECTORY opens GTK with a local replay source. Paste an
address and press Ctrl+Enter to resolve. Ctrl+P pins the event. Ctrl+R
refreshes the original address. Resolve or Refresh starts the first read.

Build inputs must be local regular files, not final symlinks or devices.
Limits: manifest 64 KiB; HTML 4 MiB; UTF-8 HTML.
Verification checks the event signature and the exact signed HTML hash.
Changed bytes: select the original matching pair. Do not edit or re-sign it.
Required domains unavailable: select a build without those requirements.
Optional requests may verify; no domains are available in this inspector.
Refusal may hide declarations. Missing output does not mean no requests.
Text reports show escaped, bounded previews of identifiers and domains.

Exit codes for --inspect: 0 verified; 1 refused or unreadable; 2 usage error.
Exit codes for --inspect-address: 0 decoded; 1 refused; 2 usage error.
--help and -h print this help and exit 0 without opening GTK or input files.";

fn output(line: impl std::fmt::Display, code: ExitCode) -> ExitCode {
    use std::io::{self, Write};
    match writeln!(io::stdout().lock(), "{line}") {
        Ok(()) => code,
        Err(_) => ExitCode::FAILURE,
    }
}

fn main() -> ExitCode {
    let args: Vec<_> = std::env::args_os().skip(1).collect();
    match args.as_slice() {
        [flag] if flag == "--help" || flag == "-h" => output(HELP, ExitCode::SUCCESS),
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
        [flag, input] if flag == "--inspect-address" => {
            let result = input
                .to_str()
                .ok_or_else(|| "Expected a UTF-8 address.".to_owned())
                .and_then(|input| inspect::address_report(input).map_err(|err| err.to_string()));
            match result {
                Ok(report) => {
                    println!("{report}");
                    ExitCode::SUCCESS
                }
                Err(reason) => {
                    eprintln!("Address refused. {reason} Copy the original bare naddr or nevent.");
                    ExitCode::FAILURE
                }
            }
        }
        [flag, input, directory, format] if flag == "--replay" && format == "--json" => {
            replay::json::run(input, directory.as_ref())
        }
        [flag, input, directory] if flag == "--replay" => {
            let result = replay::run(input, directory.as_ref());
            if let Err(message) = &result {
                println!("{message}");
            }
            println!("{}", inspect::POLICY);
            if result.is_ok() {
                ExitCode::SUCCESS
            } else {
                ExitCode::FAILURE
            }
        }
        [flag, directory] if flag == "--recording" => {
            window::run(window::Start::Recording(directory.into()))
        }
        [] => window::run(window::Start::Blank),
        [manifest, html] if !manifest.as_encoded_bytes().starts_with(b"-") => {
            window::run(window::Start::Pair(Pair::new(manifest, html)))
        }
        _ => {
            eprintln!(
                "Usage: komori | komori [--inspect] MANIFEST HTML | komori --inspect-address ADDRESS | komori --replay ADDRESS DIRECTORY [--json] | komori --recording DIRECTORY | komori --help"
            );
            ExitCode::from(2)
        }
    }
}
