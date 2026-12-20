//! Inspect a local signed pair without giving any authority to its contents.
#![forbid(unsafe_code)]

mod inspect;
mod window;
use inspect::Pair;
use std::process::ExitCode;

fn main() -> ExitCode {
    let args: Vec<_> = std::env::args_os().skip(1).collect();
    match args.as_slice() {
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
        [manifest, html] if manifest != "--inspect" => window::run(Pair::new(manifest, html)),
        _ => {
            eprintln!("Usage: koodu [--inspect] MANIFEST HTML");
            ExitCode::from(2)
        }
    }
}
