"""A skipped designated test must not appear in the pass receipt."""
import io
import unittest
from verify_tests import ReceiptResult


class ReceiptResultTest(unittest.TestCase):
    def test_only_actual_success_is_recorded(self):
        class Synthetic(unittest.TestCase):
            def test_pass(self):
                self.assertTrue(True)
            @unittest.skip("explicit skip control")
            def test_skip(self):
                self.fail("must not run")
        suite=unittest.defaultTestLoader.loadTestsFromTestCase(Synthetic)
        result=unittest.TextTestRunner(stream=io.StringIO(),resultclass=ReceiptResult).run(suite)
        self.assertTrue(result.wasSuccessful())
        self.assertEqual(len(result.skipped),1)
        self.assertEqual(len(result.passed),1)
        self.assertTrue(next(iter(result.passed)).endswith(".test_pass"))


if __name__=="__main__":
    unittest.main()
