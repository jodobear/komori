//! Resolve a pointer against one explicitly chosen local recording.
mod artifact;
pub(super) mod json;

use crate::{address, inspect, pair};
use artifact::Failure;
use komori::admission::{
    ArtifactAdmission, MANIFEST_LIMIT, ManifestTarget, Refusal, SelectionReason, VerifiedManifest,
};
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

pub(super) struct Outcome(Result<Decoded, address::DecodeError>);

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(super) enum Eligibility {
    Eligible,
    RequiredUnavailable,
}

#[derive(Clone, Copy)]
struct CheckedArtifact {
    bytes: usize,
    eligibility: Eligibility,
}

struct Decoded {
    mode: SelectionMode,
    recording: Result<CompleteRecording, RecordingFailure>,
}

#[derive(Clone, Copy)]
enum SelectionMode {
    Named,
    Exact,
}

impl SelectionMode {
    fn rule(self) -> &'static str {
        match self {
            Self::Named => "Newest signed match in this recording, lowest ID on ties",
            Self::Exact => "Exact event ID",
        }
    }
}

struct CompleteRecording {
    count: usize,
    selection: Result<Selected, SelectionFailure>,
}

#[derive(Clone, Copy)]
enum RecordingFailure {
    Directory,
    Events,
    Cancelled,
}

impl RecordingFailure {
    fn detail(self) -> &'static str {
        match self {
            Self::Directory => RECORDING,
            Self::Events => EVENTS,
            Self::Cancelled => "Read cancelled. Retry the recording.",
        }
    }
}

enum SelectionFailure {
    NoMatch,
    Manifest {
        reason: SelectionReason,
        refusal: Refusal,
    },
    Pin(&'static str),
}

// Keep the selected directory open across enumeration and lookup. Resolve
// one leaf at a time without following user-supplied symlinks.
struct Directory(File);

impl Directory {
    fn open(path: &Path) -> Result<Self, RecordingFailure> {
        File::options()
            .read(true)
            .custom_flags(libc::O_DIRECTORY | libc::O_NOFOLLOW)
            .open(path)
            .map(Self)
            .map_err(|_| RecordingFailure::Directory)
    }

    fn path(&self) -> PathBuf {
        PathBuf::from(format!("/proc/self/fd/{}", self.0.as_raw_fd()))
    }

    fn events(&self, cancelled: &impl Fn() -> bool) -> Result<Vec<Vec<u8>>, RecordingFailure> {
        check_cancelled(cancelled)?;
        let directory = Self::open(&self.path().join("events"))?;
        let entries = fs::read_dir(directory.path()).map_err(|_| RecordingFailure::Directory)?;
        let mut batch = Vec::new();
        for entry in entries {
            check_cancelled(cancelled)?;
            if batch.len() == MAX_EVENTS {
                return Err(RecordingFailure::Events);
            }
            let path = entry.map_err(|_| RecordingFailure::Events)?.path();
            let bytes = pair::read_local(&path, MANIFEST_LIMIT);
            check_cancelled(cancelled)?;
            let bytes = bytes.map_err(|_| RecordingFailure::Events)?;
            if bytes.len() > MANIFEST_LIMIT {
                return Err(RecordingFailure::Events);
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

fn check_cancelled(cancelled: &impl Fn() -> bool) -> Result<(), RecordingFailure> {
    if cancelled() {
        Err(RecordingFailure::Cancelled)
    } else {
        Ok(())
    }
}

impl SelectionFailure {
    fn message(&self) -> (&'static str, String) {
        match self {
            Self::NoMatch => (
                "No matching manifest",
                "Check the recording or request a different address.".into(),
            ),
            Self::Manifest { refusal, .. } => (
                "Manifest refused",
                format!("{refusal} Restore a valid signed recording."),
            ),
            Self::Pin(reason) => ("Manifest refused", (*reason).into()),
        }
    }
}

fn artifact_reason(failure: &Failure) -> String {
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

pub(super) struct Selected {
    pub manifest: VerifiedManifest,
    pub pin: String,
    reason: SelectionReason,
    artifact: Result<CheckedArtifact, Failure>,
}

impl Selected {
    pub fn eligibility(&self) -> Option<Eligibility> {
        self.artifact
            .as_ref()
            .ok()
            .map(|checked| checked.eligibility)
    }

    fn identity(&self, selection: &str) -> String {
        format!(
            "Verified manifest\nSelection      {selection}\nIdentifier     {}\nPublisher      {}\nManifest ID    {}\nCreated at     {}\nSHA-256        {}",
            inspect::text(self.manifest.identifier()),
            self.manifest.publisher(),
            self.manifest.manifest_id(),
            self.manifest.created_at(),
            self.manifest.hash(),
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
        format!("Pin            {}", self.pin)
    }
}

fn reason_label(reason: SelectionReason) -> &'static str {
    match reason {
        SelectionReason::Exact => "Matched the exact signed event ID",
        SelectionReason::OnlyMatch => "Only matching signed event",
        SelectionReason::NewestTimestamp => "Newest matching signed timestamp",
        SelectionReason::LowestIdAtNewestTimestamp => "Lowest signed event ID at newest timestamp",
    }
}

impl CompleteRecording {
    fn read(
        target: ManifestTarget<'_>,
        path: &Path,
        cancelled: impl Fn() -> bool,
    ) -> Result<Self, RecordingFailure> {
        check_cancelled(&cancelled)?;
        let directory = Directory::open(path)?;
        let events = directory.events(&cancelled)?;
        let views = events.iter().map(Vec::as_slice).collect::<Vec<_>>();
        let winner = VerifiedManifest::select_with_reason(target, &views)
            .map_err(|_| RecordingFailure::Events)?;
        let selection = match winner {
            None => Err(SelectionFailure::NoMatch),
            Some(winner) => match winner.manifest {
                Ok(manifest) => select_artifact(&directory, manifest, winner.reason, cancelled),
                Err(refusal) => Err(SelectionFailure::Manifest {
                    reason: winner.reason,
                    refusal,
                }),
            },
        };
        Ok(Self {
            count: events.len(),
            selection,
        })
    }
}

fn select_artifact(
    directory: &Directory,
    manifest: VerifiedManifest,
    reason: SelectionReason,
    cancelled: impl Fn() -> bool,
) -> Result<Selected, SelectionFailure> {
    let id = EventId::from_hex(manifest.manifest_id())
        .map_err(|_| SelectionFailure::Pin("Invalid event ID."))?;
    let pin = Nip19Event::new(id)
        .to_bech32()
        .map_err(|_| SelectionFailure::Pin("Cannot encode event pin."))?;
    let deadline = Instant::now() + Duration::from_secs(5);
    let artifact = artifact::fetch(
        &manifest,
        |hash| directory.artifact(hash),
        cancelled,
        || Instant::now() >= deadline,
    )
    .map(|admission| match admission {
        ArtifactAdmission::Eligible(build) => CheckedArtifact {
            bytes: build.artifact().len(),
            eligibility: Eligibility::Eligible,
        },
        ArtifactAdmission::RequiredUnavailable { bytes, .. } => CheckedArtifact {
            bytes,
            eligibility: Eligibility::RequiredUnavailable,
        },
    });
    Ok(Selected {
        manifest,
        pin,
        reason,
        artifact,
    })
}

impl Outcome {
    pub fn selected(&self) -> Option<&Selected> {
        self.0
            .as_ref()
            .ok()?
            .recording
            .as_ref()
            .ok()?
            .selection
            .as_ref()
            .ok()
    }

    pub fn report(&self) -> (inspect::Report, String) {
        let decoded = match &self.0 {
            Ok(decoded) => decoded,
            Err(reason) => {
                return (
                    inspect::Report {
                        title: "Address refused",
                        identity: String::new(),
                        domains: String::new(),
                        verified: false,
                    },
                    format!("{reason} Copy the original bare naddr or nevent."),
                );
            }
        };
        let mut identity = vec![REPLAY.into()];
        let mut domains = String::new();
        let mut recovery = String::new();
        let mut verified = false;
        let title = match &decoded.recording {
            Err(reason) => {
                identity.push(format!("Selection      {}", decoded.mode.rule()));
                recovery = reason.detail().into();
                "Recording refused"
            }
            Ok(recording) => {
                identity.push(format!("Recorded events    {}", recording.count));
                match &recording.selection {
                    Err(failure) => {
                        let selection = match failure {
                            SelectionFailure::Manifest { reason, .. } => reason_label(*reason),
                            _ => decoded.mode.rule(),
                        };
                        identity.push(format!("Selection      {selection}"));
                        let (title, detail) = failure.message();
                        recovery = detail;
                        title
                    }
                    Ok(selected) => {
                        identity.push(selected.identity(reason_label(selected.reason)));
                        identity.push(selected.pin());
                        domains = selected.domains();
                        match &selected.artifact {
                            Err(failure) => {
                                recovery = artifact_reason(failure);
                                "Artifact refused"
                            }
                            Ok(checked) => {
                                identity
                                    .push(format!("Verified artifact · {} bytes", checked.bytes));
                                match checked.eligibility {
                                    Eligibility::Eligible => {
                                        verified = true;
                                        "Verified build"
                                    }
                                    Eligibility::RequiredUnavailable => {
                                        recovery = LAUNCH.into();
                                        "Launch refused"
                                    }
                                }
                            }
                        }
                    }
                }
            }
        };
        (
            inspect::Report {
                title,
                identity: identity.join("\n"),
                domains,
                verified,
            },
            recovery,
        )
    }
}

/// Inspect one local recording. A verified manifest yields a pin even when
/// its artifact cannot be admitted. Check cancellation around local reads.
pub(super) fn resolve(input: &str, path: &Path, cancelled: impl Fn() -> bool) -> Outcome {
    Outcome(address::decode(input).map(|address| replay(&address, path, cancelled)))
}

fn replay(address: &address::Address, path: &Path, cancelled: impl Fn() -> bool) -> Decoded {
    let target = address.target();
    let mode = match target {
        ManifestTarget::Named { .. } => SelectionMode::Named,
        ManifestTarget::Exact { .. } => SelectionMode::Exact,
    };
    Decoded {
        mode,
        recording: CompleteRecording::read(target, path, cancelled),
    }
}

pub(super) fn run(input: &OsStr, path: &Path) -> Result<(), String> {
    let address = address::decode(input.to_str().ok_or("Address refused. Use UTF-8.")?)
        .map_err(|err| format!("Address refused. {err}"))?;
    println!("{REPLAY}");
    let decoded = replay(&address, path, || false);
    let recording = decoded
        .recording
        .map_err(|reason| format!("Recording refused. {}", reason.detail()))?;
    println!("Recorded events    {}", recording.count);
    let selected = recording.selection.map_err(|failure| match failure {
        SelectionFailure::Pin(reason) => reason.into(),
        _ => {
            if let SelectionFailure::Manifest { reason, .. } = &failure {
                println!("Reason         {}", reason_label(*reason));
            }
            let (title, reason) = failure.message();
            format!("{title}. {reason}")
        }
    })?;
    println!(
        "{}\nReason         {}\n{}\n{}",
        selected.identity(decoded.mode.rule()),
        reason_label(selected.reason),
        selected.domains(),
        selected.pin(),
    );
    match selected.artifact {
        Ok(CheckedArtifact {
            bytes,
            eligibility: Eligibility::Eligible,
        }) => {
            println!("Verified build · {bytes} bytes");
            Ok(())
        }
        Ok(_) => Err(format!("Verified artifact. Launch refused. {LAUNCH}")),
        Err(failure) => Err(format!("Artifact refused. {}", artifact_reason(&failure))),
    }
}
