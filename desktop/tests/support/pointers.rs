use bech32::{Bech32, Hrp};
use nostr::{event::EventId, key::PublicKey};

pub const PUBLISHER: &str = "dfc115eed56fc7e6ecda002391bcde3ebb47c1adc7cc888b6a0070ca958831b9";
pub const EVENT_ID: &str = "eb0e03ae3dc74b24050b989b0ca88ffb6c88e24e9b3b510aaea6f9a6c13602d1";
pub const KIND: [u8; 4] = 35129u32.to_be_bytes();

pub fn encode(prefix: &str, payload: &[u8]) -> String {
    bech32::encode::<Bech32>(Hrp::parse(prefix).unwrap(), payload).unwrap()
}

pub fn tlv(tag: u8, bytes: &[u8]) -> Vec<u8> {
    let mut field = vec![tag, bytes.len().try_into().unwrap()];
    field.extend_from_slice(bytes);
    field
}

pub fn author(publisher: &str) -> Vec<u8> {
    tlv(2, PublicKey::from_hex(publisher).unwrap().as_bytes())
}

pub fn named(publisher: &str, identifier: &[u8]) -> Vec<u8> {
    [tlv(0, identifier), author(publisher), tlv(3, &KIND)].concat()
}

pub fn exact(event_id: &str) -> Vec<u8> {
    tlv(0, EventId::from_hex(event_id).unwrap().as_bytes())
}
