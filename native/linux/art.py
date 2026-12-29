"""Original Cairo artwork in logical pixels. The pointer hotspot is (20, 20)."""
import io
import math
import cairo


def png(surface):
    stream = io.BytesIO()
    surface.write_to_png(stream)
    return stream.getvalue()


def orb(phase, active, size=48):
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    c = cairo.Context(surface)
    c.scale(size / 48, size / 48)
    c.translate(24, 24)
    pulse = math.sin(phase)
    radius = 16.6 + pulse * .65
    halo = cairo.RadialGradient(0, 0, 12, 0, 0, 24)
    halo.add_color_stop_rgba(0, .25, .88, 1, .6 if active else .35)
    halo.add_color_stop_rgba(1, .3, .5, 1, 0)
    c.set_source(halo)
    c.paint()
    c.arc(0, 0, radius, 0, math.tau)
    c.clip()
    base = cairo.RadialGradient(-7, -10, 0, 1, 2, 22)
    base.add_color_stop_rgb(0, .63, 1, .96)
    base.add_color_stop_rgb(.43, .17, .68, .98)
    base.add_color_stop_rgb(.77, .25, .19, .78)
    base.add_color_stop_rgb(1, .76, .45, 1)
    c.set_source(base)
    c.paint()
    c.rotate(phase * .5)
    for i in range(4):
        c.rotate(math.pi / 2)
        a = 6 + 3 * math.sin(phase + i)
        c.move_to(-17, -3)
        c.curve_to(-11, -20, a, 10, 16, -9)
        c.curve_to(8, 12, -10, -3, -17, 10)
        gradient = cairo.LinearGradient(-8, -10, 9, 8)
        gradient.add_color_stop_rgba(0, .78, 1, 1, .88)
        gradient.add_color_stop_rgba(1, .31, .52, 1, .06)
        c.set_source(gradient)
        c.fill()
    c.arc(0, 0, radius - .55, 0, math.tau)
    c.set_source_rgba(.8, .98, 1, .66)
    c.set_line_width(1.1)
    c.stroke()
    return png(surface)


def cursor():
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 64, 64)
    c = cairo.Context(surface)
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    c.arc(20, 20, 14, 0, math.tau)
    c.set_source_rgba(.16, .88, 1, .15)
    c.fill_preserve()
    c.set_line_width(4.5)
    c.set_source_rgb(.025, .07, .15)
    c.stroke_preserve()
    c.set_line_width(2)
    c.set_source_rgb(.41, .95, 1)
    c.stroke()
    c.move_to(20, 20)
    c.line_to(51, 33)
    c.line_to(37, 37)
    c.line_to(33, 51)
    c.close_path()
    for width, color in [(6, (.06, .08, .2)), (3, (.97, 1, 1))]:
        c.set_line_width(width)
        c.set_source_rgb(*color)
        c.stroke_preserve()
    fill = cairo.LinearGradient(20, 20, 39, 43)
    fill.add_color_stop_rgb(0, .12, .92, .94)
    fill.add_color_stop_rgb(1, .43, .25, 1)
    c.set_source(fill)
    c.fill()
    # A contrasting pin marks the exact hotspot, even on bright or busy controls.
    c.arc(20, 20, 3.5, 0, math.tau)
    c.set_source_rgb(.04, .09, .17)
    c.fill()
    c.arc(20, 20, 1.6, 0, math.tau)
    c.set_source_rgb(1, 1, 1)
    c.fill()
    return png(surface)


def focus_brackets():
    """Frame the target without painting over the central 96 by 48 verification area."""
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 128, 80)
    context = cairo.Context(surface)
    context.set_line_cap(cairo.LINE_CAP_ROUND)
    for x, y in ((6, 6), (122, 6), (6, 74), (122, 74)):
        context.move_to(x + (16 if x < 64 else -16), y)
        context.line_to(x, y)
        context.line_to(x, y + (16 if y < 40 else -16))
    context.set_line_width(6)
    context.set_source_rgba(.04, .08, .18, .9)
    context.stroke_preserve()
    context.set_line_width(3)
    context.set_source_rgb(.4, .98, .89)
    context.stroke()
    return png(surface)
