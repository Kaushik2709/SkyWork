import unittest

import companion  # Add the shared companion modules to the import path.
from application_map import ApplicationMap, MappedControl
from desktop_targets import ForegroundTarget
from files_search import FilesSearch, SearchResult


class FilesSearchTests(unittest.TestCase):
    window = ForegroundTarget("Nautilus", 42, ":1.42", "/window")
    field = MappedControl("", "entry", None, frozenset({"editable"}), (0,))

    @staticmethod
    def row(name, index):
        return MappedControl(name, "table cell", None, frozenset({"sensitive"}), (1, index),
                             object_path=f"/result/{index}")

    def test_first_folder_uses_visible_order_and_excludes_files(self):
        results = [
            SearchResult("file:///sample/first", frozenset({"first"}), True),
            SearchResult("file:///sample/second", frozenset({"second"}), True),
            SearchResult("file:///sample/document", frozenset({"document"}), False),
        ]
        mapped = ApplicationMap(self.window, (
            self.field, self.row("document. File", 0), self.row("second. Folder", 1), self.row("first. Folder", 2),
        ))
        self.assertTrue(FilesSearch.confirmed_results(mapped, results))
        self.assertEqual(FilesSearch.first_folder(mapped, results).uri, "file:///sample/second")

    def test_unmatched_first_folder_is_not_skipped(self):
        results = [SearchResult("file:///sample/second", frozenset({"second"}), True)]
        mapped = ApplicationMap(self.window, (self.field, self.row("unrelated. Folder", 0),
                                              self.row("second. Folder", 1)))
        with self.assertRaisesRegex(RuntimeError, "no longer match"):
            FilesSearch.first_folder(mapped, results)

    def test_duplicate_names_require_clarification(self):
        results = [SearchResult(uri, frozenset({"invoices"}), True)
                   for uri in ("file:///sample/invoices", "file:///another/invoices")]
        mapped = ApplicationMap(self.window, (self.field, self.row("invoices. Folder", 0)))
        with self.assertRaisesRegex(RuntimeError, "ambiguous"):
            FilesSearch.first_folder(mapped, results)

    def test_empty_result_requires_an_explicit_visible_empty_state(self):
        empty = MappedControl("No Results Found", "heading", None, frozenset(), (1,))
        self.assertFalse(FilesSearch.confirmed_results(ApplicationMap(self.window, (self.field,)), []))
        sidebar = MappedControl("Home", "list item", None, frozenset({"selected"}), (0, 0))
        self.assertTrue(FilesSearch.confirmed_results(ApplicationMap(self.window, (self.field, empty, sidebar)), []))

    def test_result_without_active_search_field_is_not_accepted(self):
        results = [SearchResult("file:///sample/folder", frozenset({"folder"}), True)]
        mapped = ApplicationMap(self.window, (self.row("folder. Folder", 0),))
        self.assertFalse(FilesSearch.confirmed_results(mapped, results))
        with self.assertRaisesRegex(RuntimeError, "Return to"):
            FilesSearch.first_folder(mapped, results)
