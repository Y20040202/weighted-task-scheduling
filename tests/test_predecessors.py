import unittest

from benchmark_predecessors import ProbeCounter, binary_predecessor, build_predecessors, linear_predecessor


class PredecessorTests(unittest.TestCase):
    def test_prefix_numbering_and_ties(self):
        cases = [
            ([], [], []),
            ([0, 0, 3, 5], [3, 5, 5, 6], [0, 0, 1, 3]),
            ([0, 1, 2], [2, 2, 3], [0, 0, 2]),
            ([0, 0, 1], [2, 4, 5], [0, 0, 0]),
        ]
        for starts, ends, expected in cases:
            for find in (linear_predecessor, binary_predecessor):
                with self.subTest(starts=starts, method=find.__name__):
                    self.assertEqual(build_predecessors(starts, ends, find), expected)

    def test_linear_comparison_counts(self):
        n = 1000
        for starts, expected in [(range(n), n - 1), ([0] * n, n * (n - 1) // 2)]:
            ends = ProbeCounter(range(1, n + 1))
            build_predecessors(starts, ends, linear_predecessor)
            self.assertEqual(ends.probes, expected)
