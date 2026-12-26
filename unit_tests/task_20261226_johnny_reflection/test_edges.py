from .base import Case, ONE, TWO, NEXT


class Bounds(Case):
    def test_do_not_guess_where_an_ambiguous_question_starts(self):
        for goal in [ONE, TWO]:
            self.solved(goal, "版本以哪个为准？\n传感器时间基准？")
        self.assertFalse(self.cases())

    def test_question_with_multiple_answer_paragraphs_keeps_its_exact_identity(self):
        for goal in [ONE, TWO]:
            wait = self.answer(goal, "第一段有疑问？\n第二段为背景。", (), wait="传感器时间基准？")
            self.w.reply(wait["id"], "临时补充")
            self.answer(task=wait["id"])
        self.assertEqual(self.pattern()["question"], "传感器时间基准？")

    def test_serialized_receipts_from_earlier_version(self):
        self.pair()
        with self.w.conn(True) as db:
            if db.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='clarifications'"
            ).fetchone():
                db.execute("DELETE FROM clarifications")
        self.pattern()

    def test_goal_ranking_has_a_cutoff_and_discloses_it(self):
        self.pair()
        for i in range(33):
            self.w.add(f"研究课题 {i}")
        self.w.add(NEXT)
        self.assertIn("job", self.pattern())
        self.assertGreaterEqual(self.feed()["remaining"], 2)

    def test_punctuation_is_not_a_goal_distinction(self):
        self.solved("航向偏差拟合")
        self.solved("航向偏差，拟合。")
        self.assertFalse(self.cases())

    def test_quoted_or_contact_question_is_not_republished(self):
        for goal in [ONE, TWO]:
            self.solved(goal, "抄送 test@example.org 吗？")
        self.assertFalse(self.cases())

    def test_failure_then_retry_without_fresh_check_is_not_a_solution(self):
        self.solved(ONE)
        wait = self.answer(TWO, wait="传感器时间基准？")
        ident = wait["id"]
        self.w.reply(ident, "回复")
        self.w.fail(ident, self.w.start(ident), "无回执")
        self.w.change(ident, "resume")
        self.answer(task=ident)
        self.assertFalse(self.cases())

    def test_one_conversation_cannot_appear_twice(self):
        self.pair()
        for i in range(3):
            self.solved(f"飞行标定曲线的参数区间 {i}")
        row = self.pattern()
        refs = [c["job"] for c in row["evidence"] if c["kind"] == "clarification"]
        self.assertEqual(len(set(refs)), len(refs))
        self.assertGreaterEqual(len(refs), 2)
        self.assertLessEqual(len(refs), 3)
