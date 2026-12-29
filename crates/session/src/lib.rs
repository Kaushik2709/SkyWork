//! Process-local coordinator for a simulated editor. No device access.
use std::sync::Arc;
use std::time::{Duration, Instant};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Mode {
    Guide,
    Control,
    Paused,
    Stopped,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Action {
    PointAtBold,
    SetBold(bool),
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Rejection {
    Stopped,
    Paused,
    StaleObservation,
    RequiresControl,
    TargetChanged,
    Expired,
    ClockRegressed,
    RevisionExhausted,
}

/// Locally observed identity. Even a reused window must receive a new instance ID.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Target {
    pub instance: u64,
    pub geometry_revision: u64,
}

/// Only the coordinator retains the ticket. The scripted provider sees editor state.
#[derive(Clone, Debug)]
pub struct Observation {
    ticket: Arc<()>,
    pub bold: bool,
    pub revision: u64,
    pub generation: u64,
}

struct Pending {
    ticket: Arc<()>,
    issued: Duration,
}

pub struct Session {
    target: Target,
    mode: Mode,
    pending: Option<Pending>,
    revision: u64,
    generation: u64,
    microphone: bool,
    now: Box<dyn Fn() -> Duration + Send + Sync>,
    max_age: Duration,
}

impl Session {
    /// Construct after a local user selects a target and grants observation.
    pub fn guide(target: Target) -> Self {
        let start = Instant::now();
        Self::with_clock(target, Duration::from_secs(60), move || start.elapsed())
    }

    pub fn with_clock(
        target: Target,
        max_age: Duration,
        now: impl Fn() -> Duration + Send + Sync + 'static,
    ) -> Self {
        Self {
            revision: 0,
            generation: 1,
            microphone: false,
            now: Box::new(now),
            max_age,
            target,
            mode: Mode::Guide,
            pending: None,
        }
    }

    pub fn mode(&self) -> Mode {
        self.mode
    }

    fn check_target(&mut self, current: Target) -> Result<(), Rejection> {
        match self.mode {
            Mode::Stopped => return Err(Rejection::Stopped),
            Mode::Paused => return Err(Rejection::Paused),
            _ => {}
        }
        if current != self.target {
            self.interrupt();
            return Err(Rejection::TargetChanged);
        }
        Ok(())
    }

    fn invalidate(&mut self) -> Result<(), Rejection> {
        self.pending = None;
        self.generation = self
            .generation
            .checked_add(1)
            .ok_or(Rejection::RevisionExhausted)?;
        Ok(())
    }

    pub fn microphone_granted(&self) -> bool {
        self.microphone
    }

    /// Simulated local consent only. Grants never authorize a physical device.
    pub fn set_microphone(&mut self, current: Target, enabled: bool) -> Result<(), Rejection> {
        self.check_target(current)?;
        self.invalidate()?;
        self.microphone = enabled;
        Ok(())
    }

    pub fn revoke_control(&mut self) -> Result<(), Rejection> {
        self.check_target(self.target)?;
        self.mode = Mode::Guide;
        self.invalidate()
    }

    /// Local consent invalidates any work requested before the mode change.
    pub fn grant_control(&mut self, current: Target) -> Result<(), Rejection> {
        self.check_target(current)?;
        self.invalidate()?;
        self.mode = Mode::Control;
        Ok(())
    }

    /// Each observation supersedes the previous proposal, including across corrections.
    pub fn observe(&mut self, current: Target, bold: bool) -> Result<Observation, Rejection> {
        self.check_target(current)?;
        let ticket = Arc::new(());
        self.pending = None;
        self.revision = self
            .revision
            .checked_add(1)
            .ok_or(Rejection::RevisionExhausted)?;
        self.pending = Some(Pending {
            ticket: ticket.clone(),
            issued: (self.now)(),
        });
        Ok(Observation {
            ticket,
            bold,
            revision: self.revision,
            generation: self.generation,
        })
    }

    /// Run the simulated effect immediately under the same mutable session borrow.
    /// The caller supplies the target measured at dispatch, independently of the proposal.
    pub fn apply(
        &mut self,
        observation: &Observation,
        current: Target,
        action: Action,
        effect: impl FnOnce(Action),
    ) -> Result<(), Rejection> {
        self.check_target(self.target)?;
        let pending = self.pending.as_ref().ok_or(Rejection::StaleObservation)?;
        if observation.generation != self.generation
            || observation.revision != self.revision
            || !Arc::ptr_eq(&pending.ticket, &observation.ticket)
        {
            return Err(Rejection::StaleObservation);
        }
        let issued = pending.issued;
        self.check_target(current)?;
        self.pending = None;
        let Some(age) = (self.now)().checked_sub(issued) else {
            self.interrupt();
            return Err(Rejection::ClockRegressed);
        };
        if age >= self.max_age {
            return Err(Rejection::Expired);
        }
        if matches!(action, Action::SetBold(_)) && self.mode != Mode::Control {
            return Err(Rejection::RequiresControl);
        }
        effect(action);
        Ok(())
    }

    pub fn interrupt(&mut self) {
        self.microphone = false;
        if self.mode != Mode::Stopped {
            let _ = self.invalidate();
            self.mode = Mode::Paused;
        }
    }

    pub fn stop(&mut self) {
        self.microphone = false;
        let _ = self.invalidate();
        self.mode = Mode::Stopped;
    }
}

/// Identity minted by the local capture shell for each new observation.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct GuideId {
    pub session: [u8; 16],
    pub generation: u64,
    pub revision: u64,
    pub request: u64,
}

impl GuideId {
    pub fn valid(self) -> bool {
        self.session != [0; 16]
            && [self.generation, self.revision, self.request]
                .into_iter()
                .all(|id| id > 0 && id < (1 << 63))
    }
}

/// A persistent guide-only session. Time and capture authority come from local adapters.
#[derive(Default)]
pub struct GuideState {
    last: Option<GuideId>,
    pending: Option<(GuideId, Duration)>,
    stopped: bool,
}

impl GuideState {
    pub fn begin(&mut self, id: GuideId, now: Duration) -> Result<(), Rejection> {
        if self.stopped {
            return Err(Rejection::Stopped);
        }
        if !id.valid()
            || self.last.is_some_and(|last| {
                id.session != last.session
                    || id.generation < last.generation
                    || id.revision < last.revision
                    || id.request <= last.request
            })
        {
            return Err(Rejection::StaleObservation);
        }
        self.last = Some(id);
        self.pending = Some((id, now));
        Ok(())
    }

    pub fn accept(&mut self, id: GuideId, now: Duration) -> Result<(), Rejection> {
        if self.stopped {
            return Err(Rejection::Stopped);
        }
        let (current, issued) = self.pending.ok_or(Rejection::StaleObservation)?;
        if current != id {
            return Err(Rejection::StaleObservation);
        }
        self.pending = None;
        if now.checked_sub(issued).ok_or(Rejection::ClockRegressed)? >= Duration::from_secs(60) {
            return Err(Rejection::Expired);
        }
        Ok(())
    }

    pub fn cancel(&mut self, id: GuideId) -> Result<(), Rejection> {
        if self.stopped {
            return Err(Rejection::Stopped);
        }
        if self.pending.is_some_and(|(current, _)| current == id) {
            self.pending = None;
            return Ok(());
        }
        Err(Rejection::StaleObservation)
    }

    pub fn stop(&mut self) {
        self.pending = None;
        self.stopped = true;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const EDITOR: Target = Target {
        instance: 1,
        geometry_revision: 1,
    };

    fn reject(_: Action) {
        panic!("rejected action reached the fixture");
    }

    #[test]
    fn guide_only_and_fresh_consent() {
        let mut session = Session::guide(EDITOR);
        let first = session.observe(EDITOR, false).unwrap();
        assert_eq!(
            session.apply(&first, EDITOR, Action::SetBold(true), reject),
            Err(Rejection::RequiresControl)
        );
        let second = session.observe(EDITOR, false).unwrap();
        session.grant_control(EDITOR).unwrap();
        assert_eq!(
            session.apply(&second, EDITOR, Action::SetBold(true), reject),
            Err(Rejection::StaleObservation)
        );
    }

    #[test]
    fn correction_and_duplicate_delivery() {
        let mut session = Session::guide(EDITOR);
        let old = session.observe(EDITOR, false).unwrap();
        let fresh = session.observe(EDITOR, false).unwrap();
        assert_eq!(
            session.apply(&old, EDITOR, Action::PointAtBold, reject),
            Err(Rejection::StaleObservation)
        );
        let mut count = 0;
        session
            .apply(&fresh, EDITOR, Action::PointAtBold, |_| count += 1)
            .unwrap();
        assert_eq!(count, 1);
        assert_eq!(
            session.apply(&fresh, EDITOR, Action::PointAtBold, reject),
            Err(Rejection::StaleObservation)
        );
    }

    #[test]
    fn focus_or_geometry_change_disarms_control() {
        for changed in [
            Target {
                instance: 2,
                ..EDITOR
            },
            Target {
                geometry_revision: 2,
                ..EDITOR
            },
        ] {
            let mut session = Session::guide(EDITOR);
            session.grant_control(EDITOR).unwrap();
            let frame = session.observe(EDITOR, false).unwrap();
            assert_eq!(
                session.apply(&frame, changed, Action::SetBold(true), reject),
                Err(Rejection::TargetChanged)
            );
            assert_eq!(session.grant_control(EDITOR), Err(Rejection::Paused));
        }
    }

    #[test]
    fn stopped_session_and_cross_session_replay() {
        let mut session = Session::guide(EDITOR);
        let old = session.observe(EDITOR, false).unwrap();
        session.stop();
        session.interrupt();
        session.stop();
        assert_eq!(session.grant_control(EDITOR), Err(Rejection::Stopped));
        assert_eq!(
            session.apply(&old, EDITOR, Action::PointAtBold, reject),
            Err(Rejection::Stopped)
        );
        let mut fresh = Session::guide(EDITOR);
        fresh.observe(EDITOR, false).unwrap();
        assert_eq!(
            fresh.apply(&old, EDITOR, Action::PointAtBold, reject),
            Err(Rejection::StaleObservation)
        );
    }

    #[test]
    fn simulated_clock_and_independent_consent() {
        use std::sync::atomic::{AtomicU64, Ordering};
        let clock = Arc::new(AtomicU64::new(20));
        let reader = clock.clone();
        let mut session = Session::with_clock(EDITOR, Duration::from_millis(10), move || {
            Duration::from_millis(reader.load(Ordering::Relaxed))
        });
        session.set_microphone(EDITOR, true).unwrap();
        assert_eq!(session.mode(), Mode::Guide);
        session.grant_control(EDITOR).unwrap();
        let stale = session.observe(EDITOR, false).unwrap();
        session.revoke_control().unwrap();
        assert!(session.microphone_granted());
        let current = session.observe(EDITOR, false).unwrap();
        assert!(current.generation > stale.generation);
        assert!(current.revision > stale.revision);
        let old_target = Target {
            instance: 7,
            ..EDITOR
        };
        assert_eq!(
            session.apply(&stale, old_target, Action::PointAtBold, reject),
            Err(Rejection::StaleObservation)
        );
        clock.store(30, Ordering::Relaxed);
        assert_eq!(
            session.apply(&current, EDITOR, Action::PointAtBold, reject),
            Err(Rejection::Expired)
        );
        let latest = session.observe(EDITOR, false).unwrap();
        clock.store(29, Ordering::Relaxed);
        assert_eq!(
            session.apply(&latest, EDITOR, Action::PointAtBold, reject),
            Err(Rejection::ClockRegressed)
        );
        assert!(!session.microphone_granted());
        assert_eq!(session.mode(), Mode::Paused);
    }

    #[test]
    fn guide_revision_cancel_and_expiry() {
        let mut state = GuideState::default();
        let first = GuideId {
            session: [1; 16],
            generation: 1,
            revision: 1,
            request: 1,
        };
        let second = GuideId {
            revision: 2,
            request: 2,
            ..first
        };
        let at = |seconds| Duration::from_secs(seconds);
        assert_eq!(state.begin(first, at(0)), Ok(()));
        assert_eq!(state.begin(second, at(1)), Ok(()));
        assert_eq!(state.accept(first, at(2)), Err(Rejection::StaleObservation));
        assert_eq!(state.cancel(first), Err(Rejection::StaleObservation));
        assert_eq!(state.begin(first, at(2)), Err(Rejection::StaleObservation));
        assert_eq!(state.accept(second, at(2)), Ok(()));
        assert_eq!(
            state.accept(second, at(2)),
            Err(Rejection::StaleObservation)
        );
        let third = GuideId {
            request: 3,
            ..second
        };
        state.begin(third, at(3)).unwrap();
        assert_eq!(state.accept(third, at(63)), Err(Rejection::Expired));
        let fourth = GuideId {
            request: 4,
            ..third
        };
        state.begin(fourth, at(64)).unwrap();
        state.cancel(fourth).unwrap();
        assert_eq!(
            state.accept(fourth, at(65)),
            Err(Rejection::StaleObservation)
        );
        state.stop();
        assert_eq!(
            state.begin(
                GuideId {
                    request: 5,
                    ..fourth
                },
                at(66)
            ),
            Err(Rejection::Stopped)
        );
    }
}
