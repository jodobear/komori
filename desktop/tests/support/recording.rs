//! A disposable recording shared by CLI and window tests.
use std::{
    fs,
    path::{Path, PathBuf},
};

pub const HASH: &str = "a714daf7e639bc250b95c83983bfe84d37692a3a170a36a29905a679cc94bcf8";
pub const OTHER: &str = "ef297d9a85650f31d0d55fe8fcf388f4d2ffc7658d2a8713d4e0e0c922a2cdcd";
pub const HTML: &[u8] = include_bytes!("../../../dev/admission/index.html");

pub struct Recording(pub PathBuf);
impl Drop for Recording {
    fn drop(&mut self) {
        fs::remove_dir_all(&self.0).unwrap();
    }
}

impl Recording {
    pub fn new(label: &str) -> Self {
        let dir =
            std::env::temp_dir().join(format!("komori-replay-{}-{label}", std::process::id()));
        fs::create_dir(&dir).unwrap();
        let recording = Self(dir);
        fs::create_dir(recording.0.join("events")).unwrap();
        recording.add("valid");
        fs::write(recording.0.join(HASH), HTML).unwrap();
        recording
    }

    pub fn add(&self, name: &str) {
        let source = Path::new(env!("CARGO_MANIFEST_DIR")).join("../dev/admission");
        fs::copy(
            source.join(format!("{name}.json")),
            self.0.join("events").join(name),
        )
        .unwrap();
    }
}
