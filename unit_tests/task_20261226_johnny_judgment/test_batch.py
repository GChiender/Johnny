from unittest.mock import patch
from johnny import recall, signals
from unit_tests.task_20261226_johnny_pulse.base import Case


class Batch(Case):
    def test_multiple_watches_only_read_the_history_once(self):
        for i in range(4):
            self.answer(f"查录案件 {i}", f"PAR-{i} 腕关节延迟 {i} ms")
            self.w.pulse.follow(f"PAR-{i}")
        self.w.add("腕关节延迟？")
        queries = []
        with self.w.conn() as db:
            db.set_trace_callback(queries.append)
            signals.capture(db, self.now)
        scans = [q for q in queries if "event_sources" in q and "evidence" in q and "clarifications" not in q]
        self.assertEqual(len(scans), 1, "历史应一次取出，按查询独立排序")

    def test_top_hits_match_independent_retrieval_for_every_query(self):
        for i in range(7):
            self.answer(f"历史研究 {i}", f"SIG-{i} 曲线 温度波动 {i} ms")
        for question in ["SIG-0", "温度", "未曾有过的说明", "SIG-6 曲线"]:
            self.w.pulse.follow(question)
        with self.w.conn() as db:
            frame = signals.capture(db, self.now)
            for _, query, items in frame["interests"]:
                self.assertEqual(items, recall.top(recall.episodes(db, self.now, query), 2))

    def test_disputed_and_unsourced_items_are_omitted_in_batch(self):
        prior = self.answer("实验A", "功率值 50")
        self.answer("实验B", "功率值 10", ())
        self.w.feedback(prior["id"], "untested", prior["version"], None)
        self.w.pulse.follow("功率值")
        self.step()
        self.assertEqual(self.item("follow")["status"], "open")

    def test_multiple_watch_queries_do_not_retokenize_one_answer(self):
        self.answer("仪表", "这一条原始资料记录上的项目代号为 WIND-3000")
        for i in range(8):
            self.w.pulse.follow(f"渐变曲线 {i}")
        with patch.object(recall, "tokens", wraps=recall.tokens) as scan:
            with self.w.conn() as db:
                signals.capture(db, self.now)
        reads = [x for x in scan.call_args_list if "这一个" in x.args[0] or "原始资料记录" in x.args[0]]
        self.assertEqual(len(reads), 1)
