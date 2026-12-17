import unittest

import pilot


def opened(i):
    return dict(participant=f"p{i:03}", event="opened", received=1000 + i, visit="v", seq=0)


class ReportTest(unittest.TestCase):
    def test_cohort_counts_up_to_the_cap(self):
        self.assertEqual(pilot.summarize([opened(i) for i in range(21)])["qualified_visitors"], 21)
        many = pilot.summarize([opened(i) for i in range(pilot.COHORT + 1)])
        self.assertEqual(many["qualified_visitors"], pilot.COHORT)
        self.assertEqual(pilot.COHORT, 100)


if __name__ == "__main__":
    unittest.main()
