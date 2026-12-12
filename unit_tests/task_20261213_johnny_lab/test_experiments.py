import unittest

from johnny.lab import analyze


class Experiment(unittest.TestCase):
    def design(self, **kw):
        return analyze("experiment", dict({"hypothesis":"视觉增强提升泛化", "metric":"success",
            "direction":"max","baseline":"base","ablations":["crop","noise"],"seeds":[1,3,9],
            "splits":{"train":["site-a","site-b"],"validation":["site-c"],"test":["site-d"]},
            "minutes_per_run":25,"budget_minutes":225},**kw))

    def test_budget_boundary_and_reproducible_pairing(self):
        r = self.design()
        self.assertTrue(r["within_budget"])
        self.assertEqual(r["total_minutes"],225)
        self.assertEqual(len(r["runs"]),9)
        self.assertEqual([run["variant"] for run in r["runs"] if run["seed"]==1],["base","crop","noise"])
        self.assertEqual(self.design(),r)

    def test_never_silently_shrink_matrix(self):
        r = self.design(budget_minutes=224)
        self.assertFalse(r["within_budget"])
        self.assertEqual(r["shortfall"],1)
        self.assertEqual(len(r["runs"]),9)

    def test_split_leakage_blocks(self):
        r = self.design(splits={"train":["room1","room2"],"validation":["room3"],"test":["room2"]})
        self.assertEqual(r["leaks"],["room2"])
        self.assertFalse(r["ready"])

    def test_missing_evaluation_group(self):
        for missing in ({"train":["room1"]}, {"train":["a"],"validation":[],"test":["b"]}):
            with self.subTest(group=missing), self.assertRaises(ValueError):
                self.design(splits=missing)

    def test_duplicate_or_invalid_seeds(self):
        for bad in ([],[0,0],[False],[2.3],[-1],["7"]):
            with self.subTest(seeds=bad), self.assertRaises(ValueError):
                self.design(seeds=bad)

    def test_variant_conflicts(self):
        for bad in (["base"],["noise","noise"],[""],[]):
            with self.subTest(variants=bad), self.assertRaises(ValueError):
                self.design(ablations=bad)

    def test_budget_validation(self):
        for bad in (0,True,float("inf"),-1,"200"):
            with self.subTest(budget=bad), self.assertRaises(ValueError):
                self.design(minutes_per_run=bad)


def row(seed, ref, value, **others):
    return dict({"seed":seed,"reference":ref,"candidate":value,"split":"holdout","unit":"ms"},**others)


class Reproduce(unittest.TestCase):
    def compare(self, rows, **kw):
        return analyze("reproduce", dict({"metric":"latency","direction":"min","tolerance":1,
           "seeds":[3,5],"split":"holdout","unit":"ms","rows":rows},**kw))

    def test_match_is_pairwise(self):
        r = self.compare([row(5,10,11),row(3,6,5)])
        self.assertEqual(r["outcome"],"within-tolerance")
        self.assertEqual(r["mean_gain"],0)
        self.assertEqual(r["max_abs_delta"],1)

    def test_mean_hides_degradation(self):
        r = self.compare([row(3,5,8),row(5,9,6)])
        self.assertEqual(r["mean_gain"],0)
        self.assertEqual(r["outside"],[3,5])
        self.assertEqual(r["outcome"],"outside-tolerance")

    def test_maximize_direction(self):
        r = self.compare([row(3,2,4),row(5,8,9)],direction="max")
        self.assertEqual(r["mean_gain"],1.5)

    def test_missing_seeds_unknown(self):
        r = self.compare([row(3,3,3)])
        self.assertEqual(r["missing"],[5])
        self.assertEqual(r["outcome"],"incomplete")
        self.assertIsNone(self.compare([])["mean_gain"])

    def test_unit_or_split_mismatch(self):
        for change in ({"unit":"s"},{"split":"train"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.compare([row(3,3,3,**change)])

    def test_duplicate_unknown_seed(self):
        for rs in ([row(3,1,3),row(3,1,3)], [row(99,1,2)]):
            with self.assertRaises(ValueError):
                self.compare(rs)

    def test_bad_values(self):
        for kw in ({"tolerance":-1},{"direction":"?"},{"tolerance":float("nan")}):
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                self.compare([row(3,1,2)],**kw)
        for bad in (True, float("inf"), None):
            with self.subTest(value=bad), self.assertRaises(ValueError):
                self.compare([row(3,1,bad)])
