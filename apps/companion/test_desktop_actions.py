import unittest

from desktop_actions import (
    KEY_A, KEY_LEFTCTRL, KEY_LEFTSHIFT, KEY_T, encode_text, parse_shortcut, plan,
)


class DesktopActionsTests(unittest.TestCase):
    def test_single_click_and_variants(self):
        self.assertEqual(plan("click the search field")[0].kind, "click")
        self.assertEqual(plan("click the search field")[0].target, "search field")
        self.assertEqual(plan("double-click README.md")[0].kind, "double_click")
        self.assertEqual(plan("right-click the folder")[0].kind, "right_click")
        self.assertEqual(plan("middle click the link")[0].kind, "middle_click")
        self.assertEqual(plan("hover over the info icon")[0].kind, "hover")
        self.assertEqual(plan("press the Settings button")[0].kind, "click")
        self.assertEqual(plan("press the Settings button")[0].target, "Settings button")
        self.assertEqual(plan("click on the search field")[0].target, "search field")

    def test_chained_chrome_workflow(self):
        steps = plan("click the search field and type hello world and press enter")
        self.assertEqual(len(steps), 3)
        self.assertEqual((steps[0].kind, steps[0].target), ("click", "search field"))
        self.assertEqual((steps[1].kind, steps[1].text), ("type", "hello world"))
        self.assertEqual((steps[2].kind, steps[2].shortcut), ("key", "enter"))

    def test_search_field_typo_only_changes_the_target(self):
        steps = plan("click on the search filed and type chatgpt")
        self.assertEqual([(s.kind, s.target, s.text) for s in steps],
                         [("click", "search field", ""), ("type", "", "chatgpt")])
        self.assertEqual(plan("type search filed")[0].text, "search filed")

    def test_type_preserves_and_inside_text(self):
        steps = plan("type cats and dogs")
        self.assertEqual(len(steps), 1)
        self.assertEqual((steps[0].kind, steps[0].text), ("type", "cats and dogs"))
        self.assertEqual(plan("type Hello, world!")[0].text, "Hello, world!")
        steps = plan('type "hello, press enter" and press tab')
        self.assertEqual([(step.kind, step.text, step.shortcut) for step in steps],
                         [("type", "hello, press enter", ""), ("key", "", "tab")])

    def test_unsupported_clauses_do_not_become_click_targets_or_literal_text(self):
        for request in [
            "Open Brave, go to https://en.wikipedia.org, wait for the page to load, "
            "search the page for Wayland using Ctrl+F, and press Enter",
            "Launch Brave and show me the current page title",
            "Open Brave and visit https://example.com",
            "Click Save and then tell me whether the status changed",
            "Click Bluetooth if it is off",
            "Search for invoices, then wait for it to finish",
        ]:
            with self.subTest(request=request):
                self.assertIsNone(plan(request, strict=True))
        steps = plan("Click Search, type Wayland, and press Enter", strict=True)
        self.assertEqual([step.kind for step in steps], ["click", "type", "key"])

    def test_shortcuts_and_aliases(self):
        self.assertEqual(plan("open a new tab")[0].shortcut, "ctrl+t")
        self.assertEqual(plan("new tab")[0].shortcut, "ctrl+t")
        self.assertEqual(plan("copy")[0].shortcut, "ctrl+c")
        self.assertEqual(plan("paste")[0].shortcut, "ctrl+v")
        self.assertEqual(plan("press ctrl+shift+n")[0].shortcut, "ctrl+shift+n")
        mods, key = parse_shortcut("ctrl+shift+t")
        self.assertEqual((mods, key), ([KEY_LEFTCTRL, KEY_LEFTSHIFT], KEY_T))
        with self.assertRaises(ValueError):
            parse_shortcut("ctrl+alt+delete")
        self.assertIsNone(plan("press ctrl+alt+delete"))

    def test_scroll_and_drag(self):
        sc = plan("scroll down a little in the list")[0]
        self.assertEqual((sc.kind, sc.direction, sc.steps, sc.target), ("scroll", "down", 2, "list"))
        dr = plan("drag card A to Done column")[0]
        self.assertEqual((dr.kind, dr.target, dr.target2), ("drag", "card A", "Done column"))

    def test_sensitive_actions_flagged(self):
        self.assertTrue(plan("click Delete account")[0].sensitive)
        self.assertTrue(plan("click the password field")[0].sensitive)
        self.assertTrue(plan("type sudo rm -rf /")[0].sensitive)
        self.assertFalse(plan("click New Tab")[0].sensitive)
        self.assertFalse(plan("type python tutorial")[0].sensitive)

    def test_encode_text(self):
        self.assertEqual(encode_text("aA"), [(KEY_A, False), (KEY_A, True)])
        with self.assertRaises(ValueError):
            encode_text("emoji 🚀")
        with self.assertRaises(ValueError):
            encode_text("a" * 501)

    def test_natural_phrasing_and_navigation(self):
        steps = plan("please click the New Tab button?")
        self.assertEqual((steps[0].kind, steps[0].target), ("click", "New Tab button"))
        steps = plan("type hello world in the search box")
        self.assertEqual([s.kind for s in steps], ["click", "type"])
        self.assertEqual((steps[0].target, steps[1].text), ("search box", "hello world"))
        steps = plan("search for cats")
        self.assertEqual([s.kind for s in steps], ["key", "type", "key"])
        self.assertEqual((steps[0].shortcut, steps[1].text, steps[2].shortcut), ("ctrl+l", "cats", "enter"))
        self.assertEqual(plan("search for cats in hats")[1].text, "cats in hats")
        steps = plan("go to youtube.com")
        self.assertEqual([s.kind for s in steps], ["key", "type", "key"])
        self.assertEqual((steps[0].shortcut, steps[1].text, steps[2].shortcut), ("ctrl+l", "youtube.com", "enter"))
        self.assertEqual(plan("left-click Save")[0].kind, "click")


if __name__ == "__main__":
    unittest.main()
