import unittest

from johnny.lab import analyze


def card():
    return {"id":"arXiv:2303.04137v5", "title":"研究示例", "access":"full",
            "claims":[{"claim":"改进了指标","locator":"p.5 表 2","kind":"result","evidence":"相同划分和基线，三次测量"}]}


class Reader(unittest.TestCase):
    def run_card(self, **kw):
        return analyze("paper-reader", {**card(), **kw})

    def test_version_and_location(self):
        r = self.run_card()
        self.assertEqual(r["work"],"arxiv:2303.04137")
        self.assertEqual(r["version"],5)
        self.assertEqual(r["link"],"https://arxiv.org/abs/2303.04137v5")
        self.assertTrue(r["complete"])
        self.assertFalse(r["verified"])

    def test_doi(self):
        r = self.run_card(id="https://doi.org/10.1234/Example.X")
        self.assertEqual(r["work"],"doi:10.1234/example.x")
        self.assertIsNone(r["version"])

    def test_abstract_not_full(self):
        r = self.run_card(access="abstract")
        self.assertFalse(r["complete"])
        self.assertIn("abstract-only", r["issues"])

    def test_no_claim_and_missing_locator(self):
        self.assertFalse(self.run_card(claims=[])["complete"])
        gap = card()["claims"][0]
        gap["locator"] = " "
        self.assertIn("1:locator", self.run_card(claims=[gap])["issues"])

    def test_missing_evidence_and_inferred_support(self):
        gap = dict(card()["claims"][0], evidence="")
        self.assertIn("1:evidence", self.run_card(claims=[gap])["issues"])
        self.assertEqual(self.run_card(claims=[dict(gap,kind="hypothesis")])["reported"],0)

    def test_bad_identity(self):
        for bad in ("https://elsewhere.invalid/abs/2303.04137", "arXiv:2399.04137", "2303.04137v0",
                    "10.12/demo", "2303.04137#note", "2303.04137v6;exit", "", None):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.run_card(id=bad)

    def test_invalid_claim_categories_rejected(self):
        with self.assertRaises(ValueError):
            self.run_card(claims=[dict(card()["claims"][0], kind="absolute proof")])

    def test_full_text_excerpt_can_be_cross_checked_locally(self):
        claims = [dict(card()["claims"][0], excerpt="trial   counts match")]
        self.assertTrue(self.run_card(claims=claims, text="The trial\ncounts match after review.")["complete"])
        self.assertIn("1:excerpt", self.run_card(claims=claims, text="No matching fragment.")["issues"])


def record(key, **kw):
    return dict({"id":key,"task":"抓取","dataset":"A","split":"test","metric":"success",
                 "unit":"%","protocol":"v1","value":70.0,"status":"included"}, **kw)


class Map(unittest.TestCase):
    def mapping(self, *records):
        return analyze("literature-map", {"records":list(records)})

    def test_deduplicate_versions(self):
        r = self.mapping(record("2303.04137v1"),record("arXiv:2303.04137v5",value=72))
        self.assertEqual(r["unique_works"],1)
        self.assertEqual(r["duplicates"],1)
        self.assertEqual(r["groups"][0]["values"],[72])

    def test_multiple_tasks_not_lost(self):
        r = self.mapping(record("2303.04137"),record("2303.04137",task="推送"))
        self.assertEqual(r["unique_works"],1)
        self.assertEqual(len(r["groups"]),2)

    def test_exclusion_and_missing_conditions(self):
        r = self.mapping(record("2303.04137",status="retracted"),record("2304.01234",split=""))
        self.assertEqual(r["excluded"],1)
        self.assertEqual(len(r["incomplete"]),1)
        self.assertFalse(r["groups"])

    def test_avoid_unfair_ranking(self):
        r = self.mapping(record("2303.04137"), record("2401.11111",unit="ratio",value=.9),
                         record("2402.11111",protocol="v2"), record("2403.11111",dataset="B"))
        self.assertEqual(len(r["groups"]),4)
        self.assertEqual(r["comparable_groups"],0)

    def test_doi_normalization_and_conflict(self):
        r = self.mapping(record("doi:10.5555/Ex"),record("https://doi.org/10.5555/ex"))
        self.assertEqual(r["duplicates"],1)
        with self.assertRaises(ValueError):
            self.mapping(record("2401.11111"),record("2401.11111",value=4))

    def test_nonfinite_and_impossible_rate(self):
        for bad in [float("nan"), float("inf"), True, 112]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.mapping(record("2303.04137",value=bad))


def item(key, **kw):
    return {**{"id":key,"date":"2026-01-08","title":"机器人视觉","tags":["vision"],"code":False},**kw}


class Radar(unittest.TestCase):
    def radar(self, *items, **kw):
        return analyze("frontier-radar",dict({"start":"2026-01-01","end":"2026-01-08",
                      "seen":["2303.04137v4"],"topics":["vision","vla"],"items":list(items)},**kw))

    def test_update_distinct_from_novel(self):
        result = self.radar(item("2303.04137v5"),item("2402.12345v1"))
        self.assertEqual(result["updates"][0]["id"],"2303.04137v5")
        self.assertEqual(len(result["new"]),1)

    def test_time_and_seen(self):
        r = self.radar(item("2303.04137v3"),item("2304.00001",date="2025-12-31"),
                       item("2402.23456",date="2026-01-01"),item("2310.30000",date="2026-01-09"))
        self.assertEqual([i["id"] for i in r["new"]],["2402.23456"])

    def test_order_and_dedup(self):
        r = self.radar(item("2305.11111v2"),item("2305.11111v1"),
                       item("2306.22222",tags=["Vision","VLA"],code=True), item("2307.00001",tags=["other"]))
        self.assertEqual([i["id"] for i in r["new"]],["2306.22222","2305.11111v2"])

    def test_no_match_is_honest(self):
        self.assertFalse(self.radar(item("2303.04137v4"))["new"])
        self.assertEqual(self.radar()["screened"],0)

    def test_bad_range_and_invalid_dates(self):
        for change in [{"start":"2026-01-10"},{"end":"bad"},{"topics":[]}]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.radar(**change)
        with self.assertRaises(ValueError):
            self.radar(item("2303.11111",date="2026-02-30"))


class RevisionOrder(unittest.TestCase):
    def test_later_version_cannot_hide_conflicting_old_rows(self):
        rows = [record("2303.04137v5"),record("2303.04137v1"),record("2303.04137v1",value=66)]
        with self.assertRaises(ValueError):
            analyze("literature-map", {"records":rows})

    def test_retraction_applies_across_versions(self):
        rows = [record("2303.04137v1"),record("2303.04137v5",status="retracted")]
        self.assertEqual(analyze("literature-map", {"records":rows})["groups"],[])
