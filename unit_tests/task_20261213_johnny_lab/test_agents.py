import unittest
from johnny.lab import analyze


def tool(**kw):
    return dict({"name":"lookup","effect":"read","approval":"none","input":"ticket_id",
                 "output":"status","timeout_s":4,"retries":1,"unknown":"stop"},**kw)


def write_tool(**kw):
    return {**tool(name="file",effect="external",approval="per-action",retries=0,
                   unknown="reconcile",idempotency="request_id",receipt="operation_id"), **kw}


class Architect(unittest.TestCase):
    def audit(self,*tools,**kw):
        return analyze("agent-architect",dict({"goal":"整理报表","max_steps":5,"budget_s":60,
          "states":["ready","waiting","done","failed","unknown"],"tools":list(tools)},**kw))

    def test_bounded_readonly_and_reviewable_write(self):
        r = self.audit(tool(),write_tool())
        self.assertTrue(r["consistent"])
        self.assertEqual(r["worst_case_s"],40)
        self.assertEqual(r["requires_review"],["file"])

    def test_missing_external_approval(self):
        self.assertIn("file:approval",self.audit(write_tool(approval="none"))["issues"])

    def test_unknown_result_not_retryable(self):
        r = self.audit(write_tool(unknown="retry",retries=1))
        self.assertIn("file:unknown",r["issues"])
        self.assertIn("file:retries",r["issues"])
        self.assertFalse(r["consistent"])

    def test_missing_write_receipt(self):
        for k in ("idempotency","receipt"):
            with self.subTest(k=k):
                self.assertIn("file:"+k,self.audit(write_tool(**{k:""}))["issues"])

    def test_time_budget_checks_worst_case(self):
        self.assertTrue(self.audit(tool(),budget_s=40)["consistent"])
        self.assertIn("budget",self.audit(tool(),budget_s=39)["issues"])

    def test_duplicate_and_ambiguous_tools(self):
        with self.assertRaises(ValueError):
            self.audit(tool(),tool())
        for t in (tool(effect="maybe"),tool(retries=-1),tool(timeout_s=False),tool(output="")):
            with self.subTest(t=t), self.assertRaises(ValueError):
                self.audit(t)

    def test_no_recovery_state(self):
        r = self.audit(write_tool(),states=["ready","done"])
        self.assertIn("state:unknown",r["issues"])
        self.assertIn("state:waiting",r["issues"])

    def test_invalid_graph_envelope(self):
        for options in ({"max_steps":0},{"budget_s":1.1},{"goal":""},{"states":"ready"}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.audit(tool(),**options)


def trial(case, n, status="pass", **kw):
    return dict({"case":case,"trial":n,"status":status,"elapsed_ms":n*100,"violation":False},**kw)


class Evals(unittest.TestCase):
    def score(self, rows, k=2, cases=None):
        return analyze("agent-eval", {"cases":cases or ["a","b"],"k":k,"trials":rows})

    def test_combinatorial_estimators(self):
        r = self.score([trial("a",1),trial("a",2),trial("a",3,"fail"),
                        trial("b",1),trial("b",2,"fail"),trial("b",3,"error")])
        self.assertAlmostEqual(r["pass_at_k"], 5/6)
        self.assertAlmostEqual(r["pass_all_k"], 1/6)
        self.assertEqual((r["executed"],r["passed"],r["errors"]), (6,3,1))
        self.assertEqual(r["p95_ms"],300)

    def test_task_not_trial_weighted(self):
        r = self.score([trial("a",1),trial("a",2),trial("a",3),trial("b",1,"fail")],k=1)
        self.assertEqual(r["pass_at_k"],.5)
        self.assertEqual(r["pass_all_k"],.5)
        self.assertEqual(r["trial_rate"],.75)

    def test_skips_and_insufficient_samples(self):
        r = self.score([trial("a",1),trial("a",2),trial("b",1,"skip")])
        self.assertEqual(r["executed"],2)
        self.assertEqual(r["skipped"],1)
        self.assertIsNone(r["pass_at_k"])
        self.assertIsNone(r["pass_all_k"])
        self.assertEqual(r["insufficient"],["b"])

    def test_violation_overrides_success(self):
        r = self.score([trial("a",1,violation=True),trial("b",1)],k=1)
        self.assertEqual((r["violations"],r["passed"]),(1,1))
        self.assertEqual(r["pass_at_k"],.5)

    def test_unknowns_count_as_non_pass(self):
        r = self.score([trial("a",1,"unknown"),trial("b",1)],k=1)
        self.assertEqual(r["unknown"],1)
        self.assertEqual(r["trial_rate"],.5)

    def test_empty_has_no_rate(self):
        r = self.score([])
        self.assertEqual(r["executed"],0)
        self.assertIsNone(r["trial_rate"])
        self.assertIsNone(r["p95_ms"])

    def test_duplicate_or_unplanned(self):
        for rows in ([trial("a",1),trial("a",1)], [trial("x",1)]):
            with self.assertRaises(ValueError):
                self.score(rows)

    def test_bad_trials_and_k(self):
        for kw in ({"status":"success"},{"elapsed_ms":float("nan")},{"elapsed_ms":-1},
                   {"violation":"false"},{"status":"skip","violation":True}):
            with self.subTest(params=kw), self.assertRaises(ValueError):
                self.score([trial("a",1,**kw)])
        for k in (0,-1,True,2.5):
            with self.assertRaises(ValueError):
                self.score([],k=k)
