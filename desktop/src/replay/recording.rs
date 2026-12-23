//! Select signed metadata and read its artifact from the same local directory.
use super::artifact;
use crate::pair;
use artifact::Failure;
use komori::admission::{
    ArtifactAdmission, MANIFEST_LIMIT, ManifestTarget, Refusal, SelectionReason, VerifiedManifest,
};
use std::{
    fs::{self, File},
    os::{fd::AsRawFd, unix::fs::OpenOptionsExt},
    path::{Path, PathBuf},
    time::{Duration, Instant},
};

const MAX_EVENTS: usize = 16;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) enum RecordingFailure {
    Directory,
    Events,
    Cancelled,
}

pub(crate) struct Recording {
    pub count: usize,
    pub winner: Option<Winner>,
}

pub(crate) struct Winner {
    pub reason: SelectionReason,
    pub manifest: Result<SelectedManifest, Refusal>,
}

pub(crate) struct SelectedManifest {
    manifest: VerifiedManifest,
    directory: Directory,
}

impl Recording {
    /// Verify and rank the bounded batch without opening any artifact.
    pub fn select(
        target: ManifestTarget<'_>,
        path: &Path,
        cancelled: &impl Fn() -> bool,
    ) -> Result<Self, RecordingFailure> {
        check_cancelled(cancelled)?;
        let directory = Directory::open(path)?;
        let events = directory.events(cancelled)?;
        let views = events.iter().map(Vec::as_slice).collect::<Vec<_>>();
        let winner = VerifiedManifest::select_with_reason(target, &views)
            .map_err(|_| RecordingFailure::Events)?
            .map(|winner| Winner {
                reason: winner.reason,
                manifest: winner.manifest.map(|manifest| SelectedManifest {
                    manifest,
                    directory,
                }),
            });
        Ok(Self {
            count: events.len(),
            winner,
        })
    }
}

impl SelectedManifest {
    pub fn manifest(&self) -> &VerifiedManifest {
        &self.manifest
    }

    /// Read the selected hash from the original opened directory.
    pub(super) fn fetch(&self, cancelled: impl Fn() -> bool) -> Result<ArtifactAdmission, Failure> {
        let deadline = Instant::now() + Duration::from_secs(5);
        artifact::fetch(
            &self.manifest,
            |hash| self.directory.artifact(hash),
            cancelled,
            || Instant::now() >= deadline,
        )
    }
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

#[cfg(test)]
mod tests {
    use super::*;
    use std::os::unix::fs::symlink;

    const HASH: &str = "a714daf7e639bc250b95c83983bfe84d37692a3a170a36a29905a679cc94bcf8";
    const HTML: &[u8] = include_bytes!("../../../dev/admission/index.html");
    const PUBLISHER: &str = "119a01fa4dd61fb80c949b393442f3e8503ea907ac2aca683d9a22fd1fb1685a";
    const OLDER: &str = "3e802cd2181adc7dd025f13311bb3e7e0ca8020abe56f90505c043721e5ca4da";
    const NEWER: &str = "b2075fafbb7c0b95d712a99e7e7e59fd73603d1030b66d2fb6673ad47fe90f5a";

    struct Scratch(PathBuf);

    impl Drop for Scratch {
        fn drop(&mut self) {
            fs::remove_dir_all(&self.0).unwrap();
        }
    }

    #[test]
    fn exact_selection_keeps_open_directory_and_never_falls_back() {
        let root = std::env::temp_dir().join(format!("komori-recording-{}", std::process::id()));
        fs::create_dir(&root).unwrap();
        let scratch = Scratch(root);
        let path = scratch.0.join("selected");
        let events = path.join("events");
        fs::create_dir_all(&events).unwrap();
        let older = events.join("older");
        let newer = events.join("newer");
        fs::write(
            &older,
            include_bytes!("../../../dev/admission/replay/older.json"),
        )
        .unwrap();
        fs::write(path.join(HASH), HTML).unwrap();

        let named = ManifestTarget::Named {
            publisher: PUBLISHER,
            identifier: "replay-test",
        };
        let select = |target| Recording::select(target, &path, &|| false).unwrap().winner;
        let first = select(named).unwrap().manifest.unwrap();
        assert_eq!(first.manifest().manifest_id(), OLDER);

        fs::write(
            &newer,
            include_bytes!("../../../dev/admission/replay/newer.json"),
        )
        .unwrap();
        let latest = select(named).unwrap();
        assert_eq!(latest.reason, SelectionReason::NewestTimestamp);
        assert_eq!(latest.manifest.unwrap().manifest().manifest_id(), NEWER);

        let exact = ManifestTarget::Exact {
            event_id: OLDER,
            publisher: Some(PUBLISHER),
        };
        let pinned = select(exact).unwrap().manifest.unwrap();
        assert_eq!(pinned.manifest().manifest_id(), OLDER);
        assert!(
            select(ManifestTarget::Exact {
                event_id: OLDER,
                publisher: Some("9dccc293d56c8d53c992895de13565b32d72ddfd5d70d600a75b68cd6ef45d7c"),
            })
            .is_none()
        );
        let held = path.join("held");
        fs::rename(&older, &held).unwrap();
        assert!(select(exact).is_none());
        fs::rename(&held, &older).unwrap();
        let retry = select(exact).unwrap().manifest.unwrap();
        assert_eq!(retry.manifest().manifest_id(), OLDER);

        // Replacing the pathname cannot redirect an already selected read.
        let moved = scratch.0.join("moved");
        fs::rename(&path, &moved).unwrap();
        fs::create_dir(&path).unwrap();
        fs::write(path.join(HASH), b"different artifact").unwrap();
        let ArtifactAdmission::Eligible(build) = retry.fetch(|| false).unwrap() else {
            panic!("original directory must still supply eligible bytes");
        };
        assert_eq!(build.manifest_id(), OLDER);
        assert_eq!(build.artifact(), HTML);

        let artifact = moved.join(HASH);
        fs::rename(&artifact, moved.join("original")).unwrap();
        symlink("original", artifact).unwrap();
        assert_eq!(retry.fetch(|| false).err(), Some(Failure::Redirect));
    }
}
