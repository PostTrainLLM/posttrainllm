import tempfile
import unittest
from pathlib import Path

from glimmer_overlap import read_trace, residual_ms


class GlimmerOverlapTests(unittest.TestCase):
    def test_no_credit_before_debounce_or_after_correction(self):
        self.assertEqual(residual_ms(200, 100, exact=True), 200)
        self.assertEqual(residual_ms(200, 450, exact=False), 200)
        self.assertEqual(residual_ms(200, 250, exact=True), 70)
        self.assertEqual(residual_ms(200, 450, exact=True), 0)

    def test_invalid_times(self):
        for value in (-1, float("inf"), float("nan")):
            with self.assertRaises(ValueError):
                residual_ms(100, value, exact=True)

    def test_reject_incomplete_and_combined_runs(self):
        trace = (
            "Glimmer prepared 2\n"
            + "Glimmer direct 0.21 ignored\n" * 7
            + "Glimmer overlap 0.001 0.451 ignored\n" * 3
        )
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test.log"
            path.write_text(trace)
            self.assertEqual(read_trace(path)[2][0], (1, 451))
            for invalid in ("", trace * 2, trace.replace("0.001", "0.9")):
                path.write_text(invalid)
                with self.assertRaises(ValueError):
                    read_trace(path)
