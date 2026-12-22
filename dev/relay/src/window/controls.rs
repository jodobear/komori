//! Native controls for one isolated profile read. No document input.
use super::*;

async fn choose(panel: &gtk::Box, names: &[&str]) -> usize {
    let row = gtk::Box::new(gtk::Orientation::Horizontal, 12);
    let (tx, rx) = oneshot::channel();
    let decision = Rc::new(RefCell::new(Some(tx)));
    for (index, name) in names.iter().enumerate() {
        let button = gtk::Button::with_label(name);
        let decision = decision.clone();
        button.connect_clicked(move |_| {
            if let Some(tx) = decision.borrow_mut().take() {
                tx.send(index).unwrap();
            }
        });
        row.append(&button);
    }
    panel.append(&row);
    // A tree walk during replacement can visit an already removed button.
    // Let GTK finish one layout before the supervisor reads the new row.
    let first = std::cell::Cell::new(true);
    panel.add_tick_callback(move |_, _| {
        if first.take() {
            return glib::ControlFlow::Continue;
        }
        mark("ready");
        glib::ControlFlow::Break
    });
    let choice = rx.await.unwrap();
    panel.remove(&row);
    choice
}

pub(super) fn run() {
    gtk::init().unwrap();
    let panel = gtk::Box::new(gtk::Orientation::Vertical, 12);
    let identity: [gtk::Label; 6] = std::array::from_fn(|_| {
        let label = gtk::Label::new(None);
        label.set_xalign(0.);
        panel.append(&label);
        label
    });
    let status = gtk::Label::new(None);
    panel.append(&status);
    let window = gtk::Window::builder()
        .title("Komori grant trial")
        .default_width(800)
        .default_height(360)
        .child(&panel)
        .build();
    let main = glib::MainLoop::new(None, false);
    let done = main.clone();
    window.present();
    mark("present");
    glib::spawn_future_local(async move {
        input("go").await;
        let host = Rc::new(RefCell::new(Sessions::with_clock(now)));
        let port = open(&host, "disconnect-a");
        let grant = loop {
            let before = now().as_micros();
            let pending = prompt(&host, &port, A, 20);
            let after = now().as_micros();
            {
                let mut owner = host.borrow_mut();
                let (build, scope) = owner.inspect(&pending).unwrap();
                println!("scope {before} {after} {}", scope.until().as_micros());
                let fields = [
                    ("Build", build.identifier()),
                    ("Publisher", build.publisher()),
                    ("Manifest", build.manifest_id()),
                    ("SHA-256", build.hash()),
                    ("Profile", scope.author()),
                    ("Source", scope.source()),
                ];
                for (label, (key, value)) in identity.iter().zip(fields) {
                    label.set_label(&format!("{key} {value}"));
                }
            }
            status.set_label("No grant. Allow a kind-0 read for up to 20 seconds?");
            if choose(&panel, &["Deny", "Allow read"]).await == 1 {
                break host.borrow_mut().approve(pending).unwrap();
            }
            host.borrow_mut().reject(pending).unwrap();
            mark("rejected");
            status.set_label("Read denied. No grant.");
            choose(&panel, &["Ask again"]).await;
        };
        assert_eq!(host.borrow_mut().profile(&grant), Ok(None));
        mark("approved");
        status.set_label("Grant active. Reading profile.");
        let (op, result) = start(&host, &grant, A, Case::Cancel);
        choose(&panel, &["Cancel read"]).await;
        mark("suspend");
        host.borrow_mut().suspend(&port).unwrap();
        assert!(matches!(result.await, Outcome::NoResult));
        assert!(matches!(host.borrow_mut().effect(&op), Err(Error::Revoked)));
        assert_eq!(host.borrow_mut().profile(&grant), Err(Error::Revoked));
        status.set_label("Read cancelled. No grant.");
        choose(&panel, &["Close"]).await;
        host.borrow_mut().stop();
        assert!(host.borrow().is_empty());
        mark("empty");
        done.quit();
    });
    main.run();
    window.destroy();
}
