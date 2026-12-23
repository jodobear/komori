//! The browser extension and GTK share a log file across processes.
use std::{fmt, io::Write};

pub(crate) fn record(output: &mut impl Write, message: fmt::Arguments<'_>) {
    // Formatting directly into stderr can split one row across several
    // writes. Another process can insert a complete observation between them.
    let mut row = message.to_string();
    row.push('\n');
    let written = output.write(row.as_bytes()).expect("write observation");
    assert_eq!(written, row.len(), "incomplete observation");
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn prompt_and_newline_share_one_write() {
        #[derive(Default)]
        struct Writes(Vec<Vec<u8>>);
        impl Write for Writes {
            fn write(&mut self, bytes: &[u8]) -> std::io::Result<usize> {
                self.0.push(bytes.to_vec());
                Ok(bytes.len())
            }

            fn flush(&mut self) -> std::io::Result<()> {
                Ok(())
            }
        }
        let generation = std::hint::black_box(4);
        let mut output = Writes::default();
        record(
            &mut output,
            format_args!("KREPLACE prompt live {generation}"),
        );
        assert_eq!(output.0, [b"KREPLACE prompt live 4\n"]);
    }
}
