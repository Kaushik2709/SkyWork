// Private compositor for exactly two disposable GTK surfaces on a single seat.
// It has no listening socket, host input device, desktop capture or XWayland.
#define _POSIX_C_SOURCE 200809L
#define WLR_USE_UNSTABLE
#include <linux/input-event-codes.h>
#include <string.h>
#include <time.h>
#include <wlr/backend/headless.h>
#include <wlr/render/pixman.h>
#include <wlr/types/wlr_compositor.h>
#include <wlr/types/wlr_data_device.h>
#include <wlr/types/wlr_output.h>
#include <wlr/types/wlr_seat.h>
#include <wlr/types/wlr_subcompositor.h>
#include <wlr/types/wlr_xdg_shell.h>

enum { WIDTH = 360, HEIGHT = 380 };

// Values are shared with the Python dispatch adapter.
enum pointer_event {
    MOVE, LEFT_DOWN, LEFT_UP, SCROLL_UP, SCROLL_DOWN,
    RIGHT_DOWN, RIGHT_UP, MIDDLE_DOWN, MIDDLE_UP,
    SCROLL_LEFT, SCROLL_RIGHT, DRAG_MOTION,
};
struct view {
    struct wlr_xdg_toplevel *top;
    struct wl_listener commit, destroy, unmap;
};
static struct {
    struct wl_display *display;
    struct wlr_renderer *renderer;
    struct wlr_seat *seat;
    struct wl_listener new_top, popup;
    struct view views[2];
    unsigned count;
    uint32_t held;
    bool retired, listeners_added;
} server;

static void retire(struct wl_listener *listener, void *data) {
    (void)listener;
    (void)data;
    server.retired = true;
}

static void destroyed(struct wl_listener *listener, void *data) {
    struct view *view = wl_container_of(listener, view, destroy);
    retire(listener, data);
    wl_list_remove(&view->destroy.link);
    wl_list_remove(&view->commit.link);
    wl_list_remove(&view->unmap.link);
    view->top = NULL;
}

static void committed(struct wl_listener *listener, void *data) {
    (void)data;
    struct view *view = wl_container_of(listener, view, commit);
    if (view->top->base->initial_commit) {
        wlr_xdg_toplevel_set_size(view->top, WIDTH, HEIGHT);
        wlr_xdg_toplevel_set_activated(view->top, view == server.views);
    }
}

static void new_toplevel(struct wl_listener *listener, void *data) {
    if (server.count == 2) {
        retire(listener, data);
        return;
    }
    struct view *view = &server.views[server.count++];
    view->top = data;
    struct wlr_surface *surface = view->top->base->surface;
    view->commit.notify = committed;
    view->destroy.notify = destroyed;
    view->unmap.notify = retire;
    wl_signal_add(&surface->events.commit, &view->commit);
    wl_signal_add(&surface->events.unmap, &view->unmap);
    wl_signal_add(&view->top->events.destroy, &view->destroy);
}

bool workspace_open(int fd) {
    if (server.display) return false;
    server.display = wl_display_create();
    if (!server.display) return false;
    struct wl_event_loop *loop = wl_display_get_event_loop(server.display);
    struct wlr_backend *backend = wlr_headless_backend_create(loop);
    server.renderer = wlr_pixman_renderer_create();
    if (!backend || !server.renderer ||
        !wlr_renderer_init_wl_display(server.renderer, server.display)) return false;
    if (!wlr_compositor_create(server.display, 5, server.renderer) ||
        !wlr_subcompositor_create(server.display) ||
        !wlr_data_device_manager_create(server.display)) return false;
    server.seat = wlr_seat_create(server.display, "fixture");
    struct wlr_xdg_shell *shell = wlr_xdg_shell_create(server.display, 3);
    if (!server.seat || !shell) return false;
    wlr_seat_set_capabilities(server.seat, WL_SEAT_CAPABILITY_POINTER);
    server.new_top.notify = new_toplevel;
    server.popup.notify = retire;
    wl_signal_add(&shell->events.new_toplevel, &server.new_top);
    wl_signal_add(&shell->events.new_popup, &server.popup);
    server.listeners_added = true;
    struct wlr_output *output = wlr_headless_add_output(backend, WIDTH * 2, HEIGHT);
    if (!output || !wlr_backend_start(backend)) return false;
    wlr_output_create_global(output, server.display);
    return wl_client_create(server.display, fd) != NULL;
}

static struct wlr_surface *mapped(unsigned index) {
    if (server.retired || index >= server.count) return NULL;
    struct wlr_surface *s = server.views[index].top->base->surface;
    if (!s->mapped || s->current.width != WIDTH || s->current.height != HEIGHT ||
        s->current.scale != 1 || s->current.transform != WL_OUTPUT_TRANSFORM_NORMAL ||
        s->current.viewport.has_src || s->current.viewport.has_dst) return NULL;
    return s;
}

int workspace_pump(void) {
    if (wl_event_loop_dispatch(wl_display_get_event_loop(server.display), 0) < 0 ||
        server.retired) return -1;
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    for (unsigned i = 0; i < server.count; i++) {
        struct wlr_surface *s = server.views[i].top->base->surface;
        if (s->mapped) wlr_surface_send_frame_done(s, &now);
    }
    wl_display_flush_clients(server.display);
    return mapped(0) && mapped(1);
}

bool workspace_copy(unsigned index, unsigned char *dest) {
    struct wlr_surface *s = mapped(index);
    if (!s) return false;
    struct wlr_texture *tex = wlr_surface_get_texture(s);
    if (!tex || !wlr_texture_is_pixman(tex)) return false;
    pixman_image_t *image = wlr_pixman_texture_get_image(tex);
    if (!image || pixman_image_get_width(image) != WIDTH ||
        pixman_image_get_height(image) != HEIGHT ||
        (pixman_image_get_format(image) != PIXMAN_a8r8g8b8 &&
         pixman_image_get_format(image) != PIXMAN_x8r8g8b8)) return false;
    const unsigned char *src = (unsigned char *)pixman_image_get_data(image);
    for (int y = 0; y < HEIGHT; y++)
        memcpy(dest + y * WIDTH * 4, src + y * pixman_image_get_stride(image), WIDTH * 4);
    return true;
}

bool workspace_copy_rgba(unsigned index, unsigned char *dest) {
    struct wlr_surface *s = mapped(index);
    if (!s) return false;
    struct wlr_texture *tex = wlr_surface_get_texture(s);
    if (!tex || !wlr_texture_is_pixman(tex)) return false;
    pixman_image_t *image = wlr_pixman_texture_get_image(tex);
    if (!image || pixman_image_get_width(image) != WIDTH ||
        pixman_image_get_height(image) != HEIGHT ||
        (pixman_image_get_format(image) != PIXMAN_a8r8g8b8 &&
         pixman_image_get_format(image) != PIXMAN_x8r8g8b8)) return false;
    const unsigned char *src = (unsigned char *)pixman_image_get_data(image);
    int stride = pixman_image_get_stride(image);
    for (int y = 0; y < HEIGHT; y++) {
        const unsigned char *row = src + y * stride;
        unsigned char *out = dest + y * WIDTH * 4;
        for (int x = 0; x < WIDTH; x++) {
            out[x * 4 + 0] = row[x * 4 + 2];
            out[x * 4 + 1] = row[x * 4 + 1];
            out[x * 4 + 2] = row[x * 4 + 0];
            out[x * 4 + 3] = 255;
        }
    }
    return true;
}

bool workspace_is_held(void) {
    return server.held;
}

bool workspace_is_retired(void) {
    return server.retired;
}

static uint32_t timestamp(void) {
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    return now.tv_sec * 1000u + now.tv_nsec / 1000000u;
}

// Only the first tile can receive input. Unmapped/replaced surfaces cannot
// inherit a grant. The topmost tile and child hit test are checked per event.
bool workspace_dispatch(int event, int x, int y, int second_x) {
    struct wlr_surface *s = mapped(0);
    struct wlr_seat *seat = server.seat;
    if (!s || !mapped(1) || x < 0 || x >= WIDTH || y < 0 || y >= HEIGHT ||
        (x >= second_x && x < second_x + WIDTH) || wlr_seat_pointer_has_grab(seat))
        return false;
    double sx, sy;
    if (wlr_surface_surface_at(s, x, y, &sx, &sy) != s || sx != x || sy != y)
        return false;
    if (event == MOVE || event == DRAG_MOTION) {
        if (event == MOVE && !server.held)
            wlr_seat_pointer_notify_enter(seat, s, x, y);
        else if (event != DRAG_MOTION || server.held != BTN_LEFT ||
                 seat->pointer_state.focused_surface != s)
            return false;
        wlr_seat_pointer_notify_motion(seat, timestamp(), x, y);
    } else {
        if (seat->pointer_state.focused_surface != s ||
            seat->pointer_state.sx != x || seat->pointer_state.sy != y) return false;
        uint32_t button = 0;
        bool press = event == LEFT_DOWN || event == RIGHT_DOWN || event == MIDDLE_DOWN;
        switch (event) {
        case LEFT_DOWN: case LEFT_UP: button = BTN_LEFT; break;
        case RIGHT_DOWN: case RIGHT_UP: button = BTN_RIGHT; break;
        case MIDDLE_DOWN: case MIDDLE_UP: button = BTN_MIDDLE; break;
        }
        if (button) {
            if ((press && server.held) || (!press && server.held != button))
                return false;
            if (!wlr_seat_pointer_notify_button(seat, timestamp(), button,
                press ? WL_POINTER_BUTTON_STATE_PRESSED : WL_POINTER_BUTTON_STATE_RELEASED))
                return false;
            server.held = press ? button : 0;
        } else if ((event == SCROLL_UP || event == SCROLL_DOWN ||
                    event == SCROLL_LEFT || event == SCROLL_RIGHT) && !server.held) {
            bool horizontal = event == SCROLL_LEFT || event == SCROLL_RIGHT;
            int sign = (event == SCROLL_UP || event == SCROLL_LEFT) ? -1 : 1;
            wlr_seat_pointer_notify_axis(seat, timestamp(),
                horizontal ? WL_POINTER_AXIS_HORIZONTAL_SCROLL : WL_POINTER_AXIS_VERTICAL_SCROLL,
                sign * 10, sign * 120, WL_POINTER_AXIS_SOURCE_WHEEL,
                WL_POINTER_AXIS_RELATIVE_DIRECTION_IDENTICAL);
        } else return false;
    }
    wlr_seat_pointer_notify_frame(seat);
    wl_display_flush_clients(server.display);
    return true;
}

void workspace_cancel(void) {
    if (!server.seat) return;
    // Drop focus first so cleanup never turns a cancelled press into a click.
    wlr_seat_pointer_clear_focus(server.seat);
    if (server.held) {
        wlr_seat_pointer_notify_button(server.seat, timestamp(), server.held,
                                       WL_POINTER_BUTTON_STATE_RELEASED);
        server.held = 0;
        server.retired = true;
    }
    wl_display_flush_clients(server.display);
}

void workspace_close(void) {
    if (!server.display) return;
    workspace_cancel();
    wl_display_destroy_clients(server.display);
    if (server.listeners_added) {
        wl_list_remove(&server.new_top.link);
        wl_list_remove(&server.popup.link);
        server.listeners_added = false;
    }
    wl_display_destroy(server.display);
    if (server.renderer) wlr_renderer_destroy(server.renderer);
    memset(&server, 0, sizeof(server));
}
