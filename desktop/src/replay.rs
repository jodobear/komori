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
const RECORDING: &str = "Recording refused. Choose a local folder with an events directory.";
const EVENTS: &str = "Recording refused. Use at most 16 regular event files of up to 64 KiB each.";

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

    fn events(&self) -> Result<Vec<Vec<u8>>, &'static str> {
        let directory = Self::open(&self.path().join("events"))?;
        let mut batch = Vec::new();
        for entry in fs::read_dir(directory.path()).map_err(|_| RECORDING)? {
            if batch.len() == MAX_EVENTS {
                return Err(EVENTS);
            }
            let path = entry.map_err(|_| EVENTS)?.path();
            let bytes = pair::read_local(&path, MANIFEST_LIMIT).map_err(|_| EVENTS)?;
            if bytes.len() > MANIFEST_LIMIT {
                return Err(EVENTS);
            }
            batch.push(bytes);
        }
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

fn reason(failure: Failure) -> String {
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

pub(super) fn run(input: &OsStr, path: &Path) -> Result<(), String> {
    let address = address::decode(input.to_str().ok_or("Address refused. Use UTF-8.")?)
        .map_err(|err| format!("Address refused. {err}"))?;
    println!("Offline replay · one recording · freshness unknown");
    let directory = Directory::open(path)?;
    let events = directory.events()?;
    println!("Recorded events    {}", events.len());
    let views = events.iter().map(Vec::as_slice).collect::<Vec<_>>();
    let target = address.target();
    let manifest = VerifiedManifest::select(target, &views)
        .map_err(|why| format!("Manifest refused. {why} Restore a valid signed recording."))?
        .ok_or("No matching manifest. Check the recording or request a different address.")?;
    let selection = match target {
        ManifestTarget::Named { .. } => "Newest signed match in this recording, lowest ID on ties",
        ManifestTarget::Exact { .. } => "Exact event ID",
    };
    let id = EventId::from_hex(manifest.manifest_id()).map_err(|_| "Invalid event ID.")?;
    let pin = Nip19Event::new(id)
        .to_bech32()
        .map_err(|_| "Cannot encode event pin.")?;
    println!(
        "Verified manifest\nSelection      {selection}\nIdentifier     {}\nPublisher      {}\nManifest ID    {}\nCreated at     {}\nSHA-256        {}\nRequired       {}\nOptional       {}\nPin            {pin}",
        inspect::text(manifest.identifier()),
        manifest.publisher(),
        manifest.manifest_id(),
        manifest.created_at(),
        manifest.hash(),
        inspect::domains(manifest.required()),
        inspect::domains(manifest.optional())
    );
    let deadline = Instant::now() + Duration::from_secs(5);
    let build = artifact::fetch(
        &manifest,
        |hash| directory.artifact(hash),
        || false,
        || Instant::now() >= deadline,
    )
    .map_err(|failure| match failure {
        Failure::Refused(Refusal::Required(_)) => {
            "Verified artifact. Launch refused. Choose a build without required domains.".into()
        }
        _ => format!("Artifact refused. {}", reason(failure)),
    })?;
    println!("Verified build · {} bytes", build.artifact().len());
    Ok(())
}
