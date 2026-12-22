//! Offline test probe. Only the pinned SDK judges event validity.
use applecider::{Event, event::VerifiedEvent};

fn main() {
    eprintln!("{}", env!("KOMORI_BINDING"));
    let event: Event = serde_json::from_reader(std::io::stdin()).expect("fixture event");
    match VerifiedEvent::try_from(event) {
        Ok(verified) => println!("{}", verified.as_event().id),
        Err(_) => println!("invalid"),
    }
}
