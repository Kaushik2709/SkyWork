//! Pixel centers map into a logical viewport excluding letterbox padding.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct CapturePixel(pub u32, pub u32);
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Logical(pub f64, pub f64);
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct DevicePixel(pub i32, pub i32);
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Normalized(f64, f64);

impl Normalized {
    pub fn new(x: f64, y: f64) -> Option<Self> {
        ((0.0..1.0).contains(&x) && (0.0..1.0).contains(&y)).then_some(Self(x, y))
    }
}

#[derive(Clone, Copy)]
pub enum Rotation {
    Zero,
    Clockwise,
    Half,
    Counterclockwise,
}

pub struct Viewport {
    source: (u32, u32),
    origin: Logical,
    size: (f64, f64),
    rotation: Rotation,
}

impl Viewport {
    pub fn fit(
        source: (u32, u32),
        origin: Logical,
        bounds: (u32, u32),
        rotation: Rotation,
    ) -> Option<Self> {
        if source.0 == 0
            || source.1 == 0
            || bounds.0 == 0
            || bounds.1 == 0
            || !origin.0.is_finite()
            || !origin.1.is_finite()
        {
            return None;
        }
        let (w, h) = match rotation {
            Rotation::Zero | Rotation::Half => source,
            _ => (source.1, source.0),
        };
        let scale = (bounds.0 as f64 / w as f64).min(bounds.1 as f64 / h as f64);
        let size = (w as f64 * scale, h as f64 * scale);
        let origin = Logical(
            origin.0 + (bounds.0 as f64 - size.0) / 2.,
            origin.1 + (bounds.1 as f64 - size.1) / 2.,
        );
        Some(Self {
            source,
            origin,
            size,
            rotation,
        })
    }

    pub fn project(&self, Normalized(x, y): Normalized) -> Logical {
        // Rotate the containing pixel, keeping both edges inside the viewport.
        let (w, h) = self.source;
        let x = ((x * w as f64).floor() + 0.5) / w as f64;
        let y = ((y * h as f64).floor() + 0.5) / h as f64;
        let (u, v) = match self.rotation {
            Rotation::Zero => (x, y),
            Rotation::Clockwise => (1. - y, x),
            Rotation::Half => (1. - x, 1. - y),
            Rotation::Counterclockwise => (y, 1. - x),
        };
        Logical(
            self.origin.0 + u * self.size.0,
            self.origin.1 + v * self.size.1,
        )
    }

    pub fn unproject(&self, point: Logical) -> Option<CapturePixel> {
        let Normalized(u, v) = Normalized::new(
            (point.0 - self.origin.0) / self.size.0,
            (point.1 - self.origin.1) / self.size.1,
        )?;
        let (w, h) = self.source;
        let col = |x: f64| (x * w as f64) as u32;
        let row = |y: f64| (y * h as f64) as u32;
        Some(match self.rotation {
            Rotation::Zero => CapturePixel(col(u), row(v)),
            Rotation::Clockwise => CapturePixel(col(v), h - 1 - row(u)),
            Rotation::Half => CapturePixel(w - 1 - col(u), h - 1 - row(v)),
            Rotation::Counterclockwise => CapturePixel(w - 1 - col(v), row(u)),
        })
    }
}

/// Scale relative to the current monitor. Global origins can differ at mixed DPI.
pub fn device(
    point: Logical,
    monitor: Logical,
    origin: DevicePixel,
    scale: f64,
) -> Option<DevicePixel> {
    if !scale.is_finite() || scale <= 0. {
        return None;
    }
    let axis = |v: f64, base: f64, start: i32| {
        let pixel = ((v - base) * scale).floor() + start as f64;
        (i32::MIN as f64..=i32::MAX as f64)
            .contains(&pixel)
            .then_some(pixel as i32)
    };
    Some(DevicePixel(
        axis(point.0, monitor.0, origin.0)?,
        axis(point.1, monitor.1, origin.1)?,
    ))
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn rotated_round_trips_and_padding() {
        for rotation in [
            Rotation::Zero,
            Rotation::Clockwise,
            Rotation::Half,
            Rotation::Counterclockwise,
        ] {
            for origin in [Logical(-1920., -40.), Logical(420., 313.)] {
                let view = Viewport::fit((1920, 1080), origin, (721, 721), rotation).unwrap();
                assert_eq!(view.unproject(origin), None);
                for (x, y) in [(0, 0), (1919, 1079), (1919, 0), (0, 1079), (931, 714)] {
                    let n = Normalized::new((x as f64 + 0.5) / 1920., (y as f64 + 0.5) / 1080.)
                        .unwrap();
                    assert_eq!(view.unproject(view.project(n)), Some(CapturePixel(x, y)));
                }
            }
        }
        assert!(Normalized::new(1., 0.).is_none());
        assert!(Normalized::new(f64::NAN, 0.).is_none());
    }
    #[test]
    fn monitor_relative_scale() {
        for (scale, expected) in [(1., -1840), (1.25, -1820), (1.5, -1800), (2., -1760)] {
            assert_eq!(
                device(
                    Logical(-920., 50.),
                    Logical(-1000., 50.),
                    DevicePixel(-1920, 0),
                    scale
                ),
                Some(DevicePixel(expected, 0))
            );
        }
        assert_eq!(
            device(Logical(0., 0.), Logical(0., 0.), DevicePixel(0, 0), 0.),
            None
        );
    }
}
