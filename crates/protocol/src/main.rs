//! Persistent local guide protocol. No pixels, questions or model output text.
use assistant_geometry::{Logical, Normalized, Rotation, Viewport};
use assistant_session::{GuideId, GuideState, Rejection};
use std::io::{self, Read, Write};
use std::time::{Duration, Instant};

const MAGIC: &[u8; 4] = b"DAG2";
const BEGIN: u8 = 1;
const ACCEPT: u8 = 2;
const CANCEL: u8 = 3;
const STOP: u8 = 4;

fn id(data: &[u8]) -> GuideId {
    GuideId {
        session: data[..16].try_into().unwrap(),
        generation: u64::from_be_bytes(data[16..24].try_into().unwrap()),
        revision: u64::from_be_bytes(data[24..32].try_into().unwrap()),
        request: u64::from_be_bytes(data[32..40].try_into().unwrap()),
    }
}

#[derive(Default)]
struct Coordinator {
    state: GuideState,
    dimensions: Option<(u32, u32)>,
}

impl Coordinator {
    fn command(&mut self, kind: u8, payload: &[u8], now: Duration) -> [u8; 17] {
        let mut reply = [0; 17];
        let result = match kind {
            BEGIN => {
                let w = u32::from_be_bytes(payload[40..44].try_into().unwrap());
                let h = u32::from_be_bytes(payload[44..48].try_into().unwrap());
                if w == 0 || h == 0 || w > 4096 || h > 4096 || w * h > 3840 * 2160 {
                    reply[0] = 3;
                    return reply;
                }
                self.state
                    .begin(id(payload), now)
                    .map(|()| self.dimensions = Some((w, h)))
            }
            ACCEPT => {
                let x = f64::from_be_bytes(payload[40..48].try_into().unwrap());
                let y = f64::from_be_bytes(payload[48..56].try_into().unwrap());
                self.state.accept(id(payload), now).map(|()| {
                    if let Some((w, h)) = self.dimensions.take()
                        && let Some(point) = Normalized::new(x, y)
                        && let Some(view) =
                            Viewport::fit((w, h), Logical(0., 0.), (w, h), Rotation::Zero)
                    {
                        let Logical(px, py) = view.project(point);
                        reply[1..9].copy_from_slice(&(px / f64::from(w)).to_be_bytes());
                        reply[9..17].copy_from_slice(&(py / f64::from(h)).to_be_bytes());
                    } else {
                        reply[0] = 3;
                    }
                })
            }
            CANCEL => self
                .state
                .cancel(id(payload))
                .map(|()| self.dimensions = None),
            STOP => {
                self.state.stop();
                self.dimensions = None;
                Ok(())
            }
            _ => unreachable!(),
        };
        if let Err(error) = result {
            reply[0] = match error {
                Rejection::StaleObservation => 1,
                Rejection::Expired | Rejection::ClockRegressed => 2,
                Rejection::Stopped => 4,
                _ => 3,
            };
        }
        reply
    }
}

fn serve(
    mut source: impl Read,
    mut sink: impl Write,
    now: impl Fn() -> Duration,
) -> io::Result<()> {
    let mut coordinator = Coordinator::default();
    loop {
        let mut header = [0; 7];
        // Clean EOF exits. A partially delivered header is an invalid frame.
        if source.read(&mut header[..1])? == 0 {
            return Ok(());
        }
        source.read_exact(&mut header[1..])?;
        let kind = header[4];
        let length = u16::from_be_bytes([header[5], header[6]]) as usize;
        let expected = match kind {
            BEGIN => 48,
            ACCEPT => 56,
            CANCEL => 40,
            STOP => 0,
            _ => usize::MAX,
        };
        if &header[..4] != MAGIC || length != expected {
            return Err(io::ErrorKind::InvalidData.into());
        }
        let mut payload = [0; 56];
        source.read_exact(&mut payload[..length])?;
        sink.write_all(&coordinator.command(kind, &payload[..length], now()))?;
        sink.flush()?;
        if kind == STOP {
            return Ok(());
        }
    }
}

fn main() {
    let start = Instant::now();
    if serve(io::stdin().lock(), io::stdout().lock(), || start.elapsed()).is_err() {
        std::process::exit(2);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn command(kind: u8, payload: &[u8]) -> Vec<u8> {
        let mut out = b"DAG2".to_vec();
        out.push(kind);
        out.extend((payload.len() as u16).to_be_bytes());
        out.extend(payload);
        out
    }
    fn identity(request: u64) -> Vec<u8> {
        let mut out = vec![1; 16];
        for value in [1u64, request, request] {
            out.extend(value.to_be_bytes());
        }
        out
    }
    fn begin(request: u64) -> Vec<u8> {
        let mut data = identity(request);
        data.extend(800u32.to_be_bytes());
        data.extend(600u32.to_be_bytes());
        command(BEGIN, &data)
    }
    fn accept(request: u64, x: f64) -> Vec<u8> {
        let mut data = identity(request);
        data.extend(x.to_be_bytes());
        data.extend(0.25f64.to_be_bytes());
        command(ACCEPT, &data)
    }
    #[test]
    fn multiple_requests_and_cancellation() {
        let input = [
            begin(1),
            begin(2),
            accept(1, 0.5),
            accept(2, 0.5),
            accept(2, 0.5),
            begin(3),
            command(CANCEL, &identity(3)),
            accept(3, 0.5),
            begin(4),
            accept(4, f64::NAN),
            command(STOP, &[]),
        ]
        .concat();
        let mut out = Vec::new();
        serve(input.as_slice(), &mut out, || Duration::ZERO).unwrap();
        assert_eq!(
            out.chunks_exact(17).map(|r| r[0]).collect::<Vec<_>>(),
            [0, 0, 1, 0, 1, 0, 0, 1, 0, 3, 0]
        );
        assert_eq!(
            f64::from_be_bytes(out[52..60].try_into().unwrap()),
            400.5 / 800.
        );
    }
    #[test]
    fn screen_pixel_budget() {
        for (w, h, status) in [
            (3840u32, 2160u32, 0),
            (2160, 3840, 0),
            (4096, 2160, 3),
            (4097, 1, 3),
            (u32::MAX, u32::MAX, 3),
            (0, 1, 3),
        ] {
            let mut payload = identity(1);
            payload.extend(w.to_be_bytes());
            payload.extend(h.to_be_bytes());
            assert_eq!(
                Coordinator::default().command(BEGIN, &payload, Duration::ZERO)[0],
                status
            );
        }
    }

    #[test]
    fn malformed_frames_close_without_hint() {
        let data = begin(1);
        for len in 1..data.len() {
            let mut out = Vec::new();
            assert!(serve(&data[..len], &mut out, || Duration::ZERO).is_err());
            assert!(out.is_empty());
        }
        let mut out = Vec::new();
        assert!(serve(b"DAG2\xff\x00\x00".as_slice(), &mut out, || Duration::ZERO).is_err());
    }
}
