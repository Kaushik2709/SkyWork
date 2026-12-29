import unittest

from conversation import Conversation, ContextError


class ConversationTests(unittest.TestCase):
    def test_repeat_followup_and_local_recap(self):
        context = Conversation()
        context.confirm("Find Settings button")
        self.assertEqual(context.resolve("Find it again"), ("Find Settings button", None))
        self.assertEqual(context.resolve("Now show me Save As below it?"), ("show me Save As below settings", None))
        self.assertEqual(context.resolve("What did you find?"), (None, "Last verified request · Find Settings button"))

    def test_new_share_and_cleared_context_need_a_target(self):
        context = Conversation()
        for _ in range(2):
            for query in ("Find it again", "Find Save below it", "What did you find?"):
                with self.assertRaisesRegex(ContextError, "Find a visible target first"):
                    context.resolve(query)
            context.confirm("Find Settings")
            context.clear()

    def test_a_qualified_result_cannot_be_an_unqualified_reference(self):
        context = Conversation()
        context.confirm("Find Save below Settings")
        with self.assertRaisesRegex(ContextError, "explicitly"):
            context.resolve("Find Cancel above it")
        self.assertEqual(context.resolve("Find it again"), ("Find Save below Settings", None))

    def test_bound_rewritten_queries_and_keep_normal_requests(self):
        context = Conversation()
        context.confirm("Find "+("long " * 12)+"name")
        with self.assertRaisesRegex(ContextError, "shorter"):
            context.resolve("Find the other settings button below it")
        self.assertEqual(context.resolve("Find App.ini"), ("Find App.ini", None))

    def test_explanation_intent(self):
        context = Conversation()
        self.assertIsNone(context.explanation("Find Help"))
        with self.assertRaises(ContextError):
            context.explanation("What does that button do?")
        self.assertEqual(context.explanation("Please describe this screen"), ("describe this screen", False))
        self.assertEqual(context.explanation("What is Export used for?"), ("What is Export used for", False))
        context.confirm("Find Export button")
        self.assertEqual(context.explanation("What does it do?"), ("Find Export button", True))
        self.assertEqual(context.resolve("How about Downloads?"), ("Find Downloads", None))
