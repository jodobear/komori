//! Resolve a pointer against one explicitly chosen local recording.
mod artifact;

use crate::{address, inspect, pair};
use artifact::Failure;
use komori::admission::{MANIFEST_LIMIT, ManifestTarget, Refusal, VerifiedManifest};
use nostr::{
    event::EventId,
    nips::nip19::{Nip19Event, ToBech32},
};
use std::{
    ffi::OsStr,
    fs::{self, File},
    os::{fd::AsRawFd, unix::fs::OpenOptionsExt},
    path::{Path, PathBuf},
    time::{Duration, Instant},
};

const MAX_EVENTS: usize = 16;
const REPLAY: &str = "Offline replay · one recording · freshness unknown";
const RECORDING: &str = "Choose a local folder with an events directory.";
const EVENTS: &str = "Use at most 16 regular event files of up to 64 KiB each.";
const LAUNCH: &str = "Choose a build without required domains.";

pub(super) struct Outcome {
    pub report: inspect::Report,
    pub version: Option<Version>,
}

pub(super) struct Version {
    pub pin: String,
    pub event_id: String,
    pub hash: String,
}

// Keep the selected directory open across enumeration and lookup. Resolve
// one leaf at a time without following user-supplied symlinks.
struct Directory(File);

impl Directory {
    fn open(path: &Path) -> Result<Self, &'static str> {
        File::options()
            .read(true)
            .custom_flags(libc::O_DIRECTORY | libc::O_NOFOLLOW)
            .open(path)
            .map(Self)
            .map_err(|_| RECORDING)
    }

    fn path(&self) -> PathBuf {
        PathBuf::from(format!("/proc/self/fd/{}", self.0.as_raw_fd()))
    }

    fn events(&self, cancelled: &impl Fn() -> bool) -> Result<Vec<Vec<u8>>, &'static str> {
        check_cancelled(cancelled)?;
        let directory = Self::open(&self.path().join("events"))?;
        let entries = fs::read_dir(directory.path()).map_err(|_| RECORDING)?;
        let mut batch = Vec::new();
        for entry in entries {
            check_cancelled(cancelled)?;
            if batch.len() == MAX_EVENTS {
                return Err(EVENTS);
            }
            let path = entry.map_err(|_| EVENTS)?.path();
            let bytes = pair::read_local(&path, MANIFEST_LIMIT);
            check_cancelled(cancelled)?;
            let bytes = bytes.map_err(|_| EVENTS)?;
            if bytes.len() > MANIFEST_LIMIT {
                return Err(EVENTS);
            }
            batch.push(bytes);
        }
        check_cancelled(cancelled)?;
        Ok(batch)
    }

    fn artifact(&self, hash: &str) -> Result<(File, u64), Failure> {
        let path = self.path().join(hash);
        let meta = path.symlink_metadata().map_err(|_| Failure::Unavailable)?;
        if meta.is_symlink() {
            return Err(Failure::Redirect);
        }
        if !meta.is_file() {
            return Err(Failure::Denied);
        }
        let file = pair::open_local(&path).map_err(|_| Failure::Unavailable)?;
        let length = file.metadata().map_err(|_| Failure::Unavailable)?.len();
        Ok((file, length))
    }
}

fn check_cancelled(cancelled: &impl Fn() -> bool) -> Result<(), &'static str> {
    if cancelled() {
        Err("Read cancelled. Retry the recording.")
    } else {
        Ok(())
    }
}

enum Rejection {
    Recording(&'static str),
    NoMatch,
    Manifest(Refusal),
    Pin(&'static str),
    Artifact(Failure),
}

impl Rejection {
    fn message(self) -> (&'static str, String) {
        match self {
            Self::Recording(detail) => ("Recording refused", detail.into()),
            Self::NoMatch => (
                "No matching manifest",
                "Check the recording or request a different address.".into(),
            ),
            Self::Manifest(reason) => (
                "Manifest refused",
                format!("{reason} Restore a valid signed recording."),
            ),
            Self::Pin(reason) => ("Manifest refused", reason.into()),
            Self::Artifact(Failure::Refused(Refusal::Required(_))) => {
                ("Launch refused", format!("Verified artifact. {LAUNCH}"))
            }
            Self::Artifact(failure) => ("Artifact refused", artifact_reason(failure)),
        }
    }
}

fn artifact_reason(failure: Failure) -> String {
    match failure {
        Failure::Denied | Failure::Redirect => {
            "Use a regular file at the signed hash. Links and devices are refused.".into()
        }
        Failure::Unavailable => "Add the original file under the signed hash and retry.".into(),
        Failure::Truncated | Failure::Excess => {
            "File length changed. Restore the original bytes and retry.".into()
        }
        Failure::Timeout => "Read timed out. Retry from a local copy.".into(),
        Failure::Cancelled => "Read cancelled. Retry the same pin.".into(),
        Failure::Refused(reason) => reason.to_string(),
    }
}

struct Selected {
    manifest: VerifiedManifest,
    version: Version,
}

impl Selected {
    fn identity(&self, selection: &str) -> String {
        format!(
            "Verified manifest\nSelection      {selection}\nIdentifier     {}\nPublisher      {}\nManifest ID    {}\nCreated at     {}\nSHA-256        {}",
            inspect::text(self.manifest.identifier()),
            self.manifest.publisher(),
            self.version.event_id,
            self.manifest.created_at(),
            self.version.hash,
        )
    }

    fn domains(&self) -> String {
        format!(
            "Required       {}\nOptional       {}",
            inspect::domains(self.manifest.required()),
            inspect::domains(self.manifest.optional()),
        )
    }

    fn pin(&self) -> String {
        format!("Pin            {}", self.version.pin)
    }
}

#[derive(Default)]
struct RecordingReport {
    count: Option<usize>,
    selected: Option<Selected>,
}

impl RecordingReport {
    fn verify(
        &mut self,
        target: ManifestTarget<'_>,
        path: &Path,
        cancelled: impl Fn() -> bool,
    ) -> Result<usize, Rejection> {
        check_cancelled(&cancelled).map_err(Rejection::Recording)?;
        let directory = Directory::open(path).map_err(Rejection::Recording)?;
        let events = directory.events(&cancelled).map_err(Rejection::Recording)?;
        self.count = Some(events.len());
        let views = events.iter().map(Vec::as_slice).collect::<Vec<_>>();
        let manifest = VerifiedManifest::select(target, &views)
            .map_err(Rejection::Manifest)?
            .ok_or(Rejection::NoMatch)?;
        let id = EventId::from_hex(manifest.manifest_id())
            .map_err(|_| Rejection::Pin("Invalid event ID."))?;
        let pin = Nip19Event::new(id)
            .to_bech32()
            .map_err(|_| Rejection::Pin("Cannot encode event pin."))?;
        let version = Version {
            pin,
            event_id: manifest.manifest_id().into(),
            hash: manifest.hash().into(),
        };
        let selected = self.selected.insert(Selected { manifest, version });

        let deadline = Instant::now() + Duration::from_secs(5);
        let build = artifact::fetch(
            &selected.manifest,
            |hash| directory.artifact(hash),
            cancelled,
            || Instant::now() >= deadline,
        )
        .map_err(Rejection::Artifact)?;
        Ok(build.artifact().len())
    }

    fn outcome(self, target: ManifestTarget<'_>, result: Result<usize, Rejection>) -> Outcome {
        let mut identity = vec![REPLAY.into()];
        if let Some(count) = self.count {
            identity.push(format!("Recorded events    {count}"));
        }
        let (domains, version) = if let Some(selected) = self.selected {
            identity.push(selected.identity(selection_rule(target)));
            identity.push(selected.pin());
            (selected.domains(), Some(selected.version))
        } else {
            identity.push(format!("Selection      {}", selection_rule(target)));
            (String::new(), None)
        };
        let verified = result.is_ok();
        let title = match result {
            Ok(bytes) => {
                identity.push(format!("Verified artifact · {bytes} bytes"));
                "Verified build"
            }
            Err(refusal) => {
                let (title, reason) = refusal.message();
                identity.push(reason);
                title
            }
        };
        Outcome {
            report: inspect::Report {
                title,
                identity: identity.join("\n"),
                domains,
                verified,
            },
            version,
        }
    }
}

fn selection_rule(target: ManifestTarget<'_>) -> &'static str {
    match target {
        ManifestTarget::Named { .. } => "Newest signed match in this recording, lowest ID on ties",
        ManifestTarget::Exact { .. } => "Exact event ID",
    }
}

/// Inspect one local recording. A verified manifest yields a pin even when
/// its artifact cannot be admitted. Check cancellation around local reads.
pub(super) fn resolve(input: &str, path: &Path, cancelled: impl Fn() -> bool) -> Outcome {
    let address = match address::decode(input) {
        Ok(address) => address,
        Err(reason) => {
            return Outcome {
                report: inspect::Report {
                    title: "Address refused",
                    identity: format!("{reason} Copy the original bare naddr or nevent."),
                    domains: String::new(),
                    verified: false,
                },
                version: None,
            };
        }
    };
    let target = address.target();
    let mut recording = RecordingReport::default();
    let result = recording.verify(target, path, cancelled);
    recording.outcome(target, result)
}

pub(super) fn run(input: &OsStr, path: &Path) -> Result<(), String> {
    let address = address::decode(input.to_str().ok_or("Address refused. Use UTF-8.")?)
        .map_err(|err| format!("Address refused. {err}"))?;
    println!("{REPLAY}");
    let target = address.target();
    let mut recording = RecordingReport::default();
    let result = recording.verify(target, path, || false);
    if let Some(count) = recording.count {
        println!("Recorded events    {count}");
    }
    if let Some(selected) = recording.selected {
        println!(
            "{}\n{}\n{}",
            selected.identity(selection_rule(target)),
            selected.domains(),
            selected.pin(),
        );
    }
    match result {
        Ok(bytes) => {
            println!("Verified build · {bytes} bytes");
            Ok(())
        }
        Err(Rejection::Artifact(Failure::Refused(Refusal::Required(_)))) => {
            Err(format!("Verified artifact. Launch refused. {LAUNCH}"))
        }
        Err(Rejection::Pin(reason)) => Err(reason.into()),
        Err(refusal) => {
            let (title, reason) = refusal.message();
            Err(format!("{title}. {reason}"))
        }
    }
}
