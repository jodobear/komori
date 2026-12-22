//! Decode a bare NIP-19 pointer without I/O.

use bech32::{
    Bech32, Checksum,
    primitives::{decode::CheckedHrpstring, iter::ByteIterExt},
};
use komori::admission::ManifestTarget;
use nostr::key::PublicKey;

const MANIFEST_KIND: u32 = 35129;
const ADDRESS_LIMIT: usize = Bech32::CODE_LENGTH;

pub struct Address {
    target: Target,
    // Opaque text in wire order. Display callers only need the count.
    hints: Vec<String>,
}

enum Target {
    Named {
        publisher: String,
        identifier: String,
    },
    Exact {
        event_id: String,
        publisher: Option<String>,
        kind: Option<u32>,
    },
}

impl Address {
    pub fn target(&self) -> ManifestTarget<'_> {
        match &self.target {
            Target::Named {
                publisher,
                identifier,
            } => ManifestTarget::Named {
                publisher,
                identifier,
            },
            Target::Exact {
                event_id,
                publisher,
                ..
            } => ManifestTarget::Exact {
                event_id,
                publisher: publisher.as_deref(),
            },
        }
    }

    pub fn kind(&self) -> Option<u32> {
        match self.target {
            Target::Named { .. } => Some(MANIFEST_KIND),
            Target::Exact { kind, .. } => kind,
        }
    }

    pub fn hint_count(&self) -> usize {
        self.hints.len()
    }
}

#[derive(Debug, PartialEq, Eq)]
pub enum DecodeError {
    TooLong,
    Bech32,
    Padding,
    Prefix,
    Truncated,
    Duplicate(u8),
    Identifier,
    EventId,
    Author,
    Kind,
    UnsupportedKind,
    Hint,
}

impl std::fmt::Display for DecodeError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        let message = match self {
            Self::TooLong => return write!(f, "Address exceeds {ADDRESS_LIMIT} bytes."),
            Self::Bech32 => "Invalid Bech32 encoding or checksum.",
            Self::Padding => "Invalid Bech32 padding.",
            Self::Prefix => "Expected an naddr or nevent address.",
            Self::Truncated => "Truncated address field.",
            Self::Duplicate(tag) => return write!(f, "Duplicate address field {tag}."),
            Self::Identifier => "Expected a nonblank UTF-8 identifier.",
            Self::EventId => "Expected a 32-byte event ID.",
            Self::Author => "Expected a valid 32-byte publisher key.",
            Self::Kind => "Expected a 4-byte kind field.",
            Self::UnsupportedKind => "Expected kind 35129.",
            Self::Hint => "Relay hint is not UTF-8.",
        };
        f.write_str(message)
    }
}

pub fn decode(input: &str) -> Result<Address, DecodeError> {
    use DecodeError::*;

    if input.len() > ADDRESS_LIMIT {
        return Err(TooLong);
    }
    let encoded = CheckedHrpstring::new::<bech32::Bech32>(input).map_err(|_| Bech32)?;
    let hrp = encoded.hrp();
    let named = hrp.as_str().eq_ignore_ascii_case("naddr");
    if !named && !hrp.as_str().eq_ignore_ascii_case("nevent") {
        return Err(Prefix);
    }
    let payload: Vec<_> = encoded.byte_iter().collect();
    // byte_iter drops residual bits. Compare the original words with canonical padding.
    if !payload
        .iter()
        .copied()
        .bytes_to_fes()
        .eq(encoded.fe32_iter())
    {
        return Err(Padding);
    }

    let mut fields = [None; 4];
    let mut hints = Vec::new();
    let mut rest = payload.as_slice();
    while !rest.is_empty() {
        let [tag, len, tail @ ..] = rest else {
            return Err(Truncated);
        };
        let Some((value, remainder)) = tail.split_at_checked(usize::from(*len)) else {
            return Err(Truncated);
        };
        rest = remainder;
        match *tag {
            1 => hints.push(std::str::from_utf8(value).map_err(|_| Hint)?.to_owned()),
            0 | 2 | 3 if fields[usize::from(*tag)].is_some() => return Err(Duplicate(*tag)),
            0 | 2 | 3 => fields[usize::from(*tag)] = Some(value),
            _ => {}
        }
    }
    let [special, _, author, kind] = fields;
    let kind = kind.map(parse_kind).transpose()?;
    let publisher = author.map(parse_author).transpose()?;
    let target = if named {
        kind.ok_or(Kind)?;
        let identifier = special
            .and_then(|value| std::str::from_utf8(value).ok())
            .filter(|value| !value.trim().is_empty())
            .ok_or(Identifier)?;
        Target::Named {
            publisher: publisher.ok_or(Author)?,
            identifier: identifier.to_owned(),
        }
    } else {
        let event_id =
            nostr::event::EventId::from_slice(special.ok_or(EventId)?).map_err(|_| EventId)?;
        Target::Exact {
            event_id: event_id.to_hex(),
            publisher,
            kind,
        }
    };
    Ok(Address { target, hints })
}

fn parse_kind(value: &[u8]) -> Result<u32, DecodeError> {
    let kind = u32::from_be_bytes(value.try_into().map_err(|_| DecodeError::Kind)?);
    if kind != MANIFEST_KIND {
        return Err(DecodeError::UnsupportedKind);
    }
    Ok(kind)
}

fn parse_author(value: &[u8]) -> Result<String, DecodeError> {
    let key = PublicKey::from_slice(value).map_err(|_| DecodeError::Author)?;
    key.xonly().map_err(|_| DecodeError::Author)?;
    Ok(key.to_hex())
}

#[cfg(test)]
#[path = "../tests/support/address_decode.rs"]
mod tests;
