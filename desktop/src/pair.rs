//! Bound file reads shared by the inspector and isolated author window.
use komori::admission::{ARTIFACT_LIMIT, Build, MANIFEST_LIMIT, Refusal};
use std::{
    fs::File,
    io::{self, Read},
    os::unix::fs::OpenOptionsExt,
    path::{Path, PathBuf},
};

#[derive(Clone)]
pub struct Pair {
    manifest: PathBuf,
    html: PathBuf,
}

// Relm4 messages may be traced. Never include selected paths.
impl std::fmt::Debug for Pair {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str("Pair(..)")
    }
}

#[derive(Debug)]
pub enum Failure {
    Unreadable(&'static str),
    Refused(Refusal),
}

impl Pair {
    pub fn new(manifest: impl Into<PathBuf>, html: impl Into<PathBuf>) -> Self {
        Self {
            manifest: manifest.into(),
            html: html.into(),
        }
    }

    pub fn verify(&self) -> Result<Build, Failure> {
        let manifest = read_local(&self.manifest, MANIFEST_LIMIT)
            .map_err(|_| Failure::Unreadable("manifest"))?;
        let html =
            read_local(&self.html, ARTIFACT_LIMIT).map_err(|_| Failure::Unreadable("HTML file"))?;
        Build::verify(&manifest, &html).map_err(Failure::Refused)
    }
}

pub(crate) fn open_local(path: &Path) -> io::Result<File> {
    if !path.symlink_metadata()?.is_file() {
        return Err(io::ErrorKind::InvalidInput.into());
    }
    // Avoid blocking if a FIFO is swapped in between metadata and open.
    let file = File::options()
        .read(true)
        .custom_flags(libc::O_NONBLOCK | libc::O_NOFOLLOW | libc::O_NOCTTY)
        .open(path)?;
    if !file.metadata()?.is_file() {
        return Err(io::ErrorKind::InvalidInput.into());
    }
    Ok(file)
}

pub(crate) fn read_local(path: &Path, limit: usize) -> io::Result<Vec<u8>> {
    let file = open_local(path)?;
    let mut bytes = Vec::new();
    file.take(limit as u64 + 1).read_to_end(&mut bytes)?;
    Ok(bytes)
}
