//! Deterministic replay. All changes are scoped to this in-memory fixture.
use assistant_session::{Action, Rejection, Session, Target};

#[derive(Default)]
struct Editor {
    bold: bool,
    hint: bool,
}

impl Editor {
    fn apply(&mut self, action: Action) {
        match action {
            Action::PointAtBold => self.hint = true,
            Action::SetBold(value) => self.bold = value,
        }
    }
}

fn main() -> Result<(), Rejection> {
    let target = Target {
        instance: 1,
        geometry_revision: 1,
    };
    let mut editor = Editor::default();
    let mut session = Session::with_clock(target, std::time::Duration::from_secs(5), || {
        std::time::Duration::ZERO
    });
    let superseded = session.observe(target, editor.bold)?;
    let first = session.observe(target, editor.bold)?;
    assert!(first.revision > superseded.revision);
    assert_eq!(
        session.apply(&superseded, target, Action::SetBold(true), |action| editor
            .apply(action)),
        Err(Rejection::StaleObservation)
    );
    assert!(!editor.bold && !editor.hint);
    session.apply(&first, target, Action::PointAtBold, |action| {
        editor.apply(action)
    })?;
    assert!(editor.hint && !editor.bold);
    println!("Guide showed Bold. Text stayed regular.");

    session.grant_control(target)?;
    let frame = session.observe(target, editor.bold)?;
    let proposal = Action::SetBold(!frame.bold);
    session.apply(&frame, target, proposal, |action| editor.apply(action))?;
    let observed = session.observe(target, editor.bold)?;
    assert!(observed.bold);
    println!("Simulated consent granted. A fresh observation confirmed bold text.");

    session.stop();
    let late = session.apply(&observed, target, Action::SetBold(false), |action| {
        editor.apply(action)
    });
    assert_eq!(late, Err(Rejection::Stopped));
    assert!(editor.bold);
    println!("Stop rejected the late edit. Final fixture state is bold.");
    Ok(())
}
