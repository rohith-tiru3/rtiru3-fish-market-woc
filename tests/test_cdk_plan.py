"""Check offline CloudFormation resource comparisons."""

import unittest

from scripts.cdk_plan import changes


class PlanTests(unittest.TestCase):
    def test_add_change_remove_and_unchanged(self):
        before = {"Keep": {}, "Remove": {}, "Update": {"Properties": {"Limit": 1}}}
        after = {"Keep": {}, "New": {}, "Update": {"Properties": {"Limit": 2}}}
        self.assertEqual(changes(before, after), {"add": 1, "modify": 1, "remove": 1})

    def test_first_stack(self):
        self.assertEqual(
            changes({}, {"Lake": {}}), {"add": 1, "modify": 0, "remove": 0}
        )
