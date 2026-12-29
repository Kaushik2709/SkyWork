"""Window-bound AT-SPI activation when desktop coordinates are unavailable."""

from time import monotonic

from application_map import snapshot
from desktop_targets import inspect_foreground
from semantic import control_match, query

CLICK_ROLES = {"button", "push button", "toggle button", "push button menu", "switch",
               "menu item", "check menu item", "radio menu item", "page tab"}
CLICK_ACTIONS = {"click", "press", "activate"}
STATE_EVIDENCE = {"checked", "expanded", "selected", "pressed"}


def candidate(mapped, description):
    words, roles = query(description)
    matches = [control for control in mapped.controls
               if control_match(control.name, control.role, words, roles & CLICK_ROLES, False)]
    if len(matches) > 1:
        raise RuntimeError("Several controls match in this window · add the exact label and role")
    if not matches:
        return None
    control, = matches
    if not control.object_path or "sensitive" not in control.states:
        raise RuntimeError("The matching control is unavailable")
    return control


def _action(window, control, callback):
    def inspect(live, root, atspi):
        if live.identity != window.identity or live.protected:
            return None
        deadline = monotonic() + .5
        node = root
        for index in control.path:
            if monotonic() >= deadline or index >= node.get_child_count():
                return None
            node = node.get_child_at_index(index)
            if node is None:
                return None
        node.clear_cache()
        states = node.get_state_set()
        flags = atspi.StateType
        if (node.path != control.object_path or node.get_role_name() != control.role
                or node.get_name() != control.name
                or not all(states.contains(state) for state in (flags.SHOWING, flags.VISIBLE, flags.SENSITIVE))
                or states.contains(flags.DEFUNCT)
                or any(states.contains(getattr(flags, state.upper())) != (state in control.states)
                       for state in STATE_EVIDENCE)):
            return None
        action = node.get_action_iface()
        if action is None:
            return None
        count = action.get_n_actions()
        if not 0 < count <= 16:
            return None
        matches = [index for index in range(count)
                   if action.get_action_name(index).casefold() in CLICK_ACTIONS]
        if len(matches) != 1:
            return None
        root.clear_cache()
        if root.get_state_set().contains(flags.ACTIVE):
            return callback(action, matches[0])
        return None

    return inspect_foreground(inspect)


def available(window, control):
    return bool(_action(window, control, lambda *_: True))


def activate(window, control, check):
    def dispatch(action, index):
        check()
        return action.do_action(index)

    if _action(window, control, dispatch) is not True:
        raise RuntimeError("AT-SPI did not confirm activation · check the target before trying again")


def verified(window, control):
    mapped = snapshot(window)
    if mapped is None:
        return False
    states = control.states & STATE_EVIDENCE
    return any(live.object_path == control.object_path and live.role == control.role
               and live.name == control.name and live.states & STATE_EVIDENCE != states
               for live in mapped.controls)
