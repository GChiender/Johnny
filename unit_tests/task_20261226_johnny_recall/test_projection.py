from johnny import bridge
from johnny.catalog import SOURCE_DELIMITER

from .base import Case


class Projection(Case):
    def test_desktop_fact_creation_and_search(self):
        created = self.post("fact", title="校对协议", text="固定两轮", source="项目计划")
        found = self.post("recall", query="校对协议")
        self.assertEqual(found["facts"][0]["version"], created["version"])
        self.assertEqual(self.post("shelf")["items"], [created])
        self.assertEqual(self.post("versions", version=created["version"]), [created])
        self.post("erase-fact", version=created["version"])
        self.assertFalse(self.post("recall", query="校对协议")["facts"])

    def test_unrelated_model_does_not_get_private_facts_or_other_episodes(self):
        self.put(text="私有值")
        self.answer(text="腕部相机有独立的任务答复")
        task = self.w.add("重新校验腕部相机")["id"]
        data = self.context(task)
        self.assertNotIn("私有值", str(data))
        self.assertNotIn("独立的任务答复", str(data))
        self.assertNotIn("校验表", str(data))
        self.assertIn("私有值", str(self.post("plan", goal="继续研究腕部相机")["recall"]))

    def test_explicit_sharing_binds_origin_and_excludes_export(self):
        entry = self.put(text="同步时钟", share=True)
        task = self.w.add("回顾腕部相机")["id"]
        ref = self.context(task)["facts"][0]
        self.assertEqual(ref["version"], entry["version"])
        self.assertEqual(ref["source"], entry["source"])
        self.assertNotIn("同步时钟", bridge.cockpit(self.w, task))
        self.assertNotIn("同步时钟", self.w.journal(task))
        self.assertNotIn("同步时钟", str(self.desk.state()))

    def test_private_revision_retracts_previous_sharing(self):
        entry = self.put(share=True)
        task = self.w.add("回顾腕部相机")["id"]
        self.assertIn("7 毫秒", str(self.context(task)))
        self.put(text="改为 9 毫秒", previous=entry["version"])
        self.assertNotIn("毫秒", str(self.context(task)))

    def test_unrelated_and_expired_shared_facts_not_in_prompt(self):
        self.put(share=True, expires=self.iso(1))
        self.assertNotIn("7 毫秒", str(self.context(self.w.add("写脚本")["id"])))
        self.now += 1
        self.assertNotIn("7 毫秒", str(self.context(self.w.add("腕部相机")["id"])))

    def test_quoted_paper_does_not_retrieve_memory(self):
        self.put(share=True)
        goal = "阅读这份论文" + SOURCE_DELIMITER + "腕部相机"
        self.assertNotIn("7 毫秒", str(self.post("plan", goal=goal)))
        self.assertNotIn("7 毫秒", str(self.context(self.w.add(goal)["id"])))

    def test_latest_reply_drives_retrieval(self):
        self.put(share=True)
        task = self.w.add("组会")["id"]
        self.w.reply(task, "改为复核腕部相机")
        self.assertIn("7 毫秒", str(self.context(task)))
        self.w.reply(task, "改为整理会议纪要")
        self.assertNotIn("7 毫秒", str(self.context(task)))

    def test_prompt_facts_have_a_separate_bound(self):
        for i in range(8):
            self.put(f"相机型号{i}", share=True)
        self.assertEqual(len(self.context(self.w.add("相机型号")["id"])["facts"]), 3)

    def test_reject_extra_keys_and_invalid_request_shapes(self):
        self.assertEqual(self.m.registry()["total"], 0)
        for op, body in (
            ("fact", dict(title="a", source="b", text="c", external=True)),
            ("shelf", dict(path="path")),
            ("recall", dict(query="ok", exclude="other")),
            ("versions", dict(version=None)),
            ("erase-fact", dict(version=[])),
            ("fact", dict(title="a", text="b")),
            ("recall", dict(query="ok", limit=True)),
        ):
            with self.subTest(op=op), self.assertRaises(ValueError):
                self.desk.handle(op, body)
