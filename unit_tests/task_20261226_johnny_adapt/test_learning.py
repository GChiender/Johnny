from johnny.workspace import Workspace
from .base import Learner


class Learning(Learner):
    def test_forward_only_candidate_then_new_query(self):
        self.assertFalse(self.facts())
        first = self.teach("小鲸 日志")
        self.assertEqual(self.rules(), [])
        second = self.teach("小鲸 录像")
        rule = self.rule()
        self.assertEqual(rule["state"], "trial")
        self.assertEqual(rule["training"], [first["id"], second["id"]])
        self.assertFalse(self.facts())
        third = self.teach("小鲸 材质")
        rule = self.rule()
        self.assertEqual(rule["state"], "active")
        self.assertEqual(rule["proof"], third["id"])
        self.assertTrue(third["improved"])
        self.assertNotIn(third["id"], rule["training"])
        self.assertEqual(self.facts()[0]["version"], self.version)
        self.assertIn("小鲸", self.facts()[0]["reason"])

    def test_generalizes_to_english_names_and_casefold(self):
        self.train("VR8")
        self.assertEqual(self.facts("ｖｒ８ calibration")[0]["version"], self.version)
        self.assertFalse(self.facts("vr80 calibration"))
        self.assertFalse(self.facts("myvr8"))

    def test_candidate_cannot_confirm_itself(self):
        self.teach("小鲸 日志")
        self.teach("小鲸 录像")
        for _ in range(5):
            self.assertFalse(self.facts("小鲸 材质"))
        self.assertEqual(self.rule()["state"], "trial")

    def test_already_correct_result_without_improvement_does_not_promote(self):
        self.teach("小鲸 日志")
        self.teach("小鲸 录像")
        result = self.teach("小鲸 双臂试验台")
        self.assertFalse(result["improved"])
        self.assertFalse(self.facts())
        self.assertEqual(self.rule()["state"], "trial")
        self.assertTrue(self.teach("小鲸 材质")["improved"])
        self.assertEqual(self.rule()["state"], "active")

    def test_only_the_actual_helpful_cue_gets_credit(self):
        self.teach("DOR 小鲸 日志")
        self.teach("DOR 小鲸 录像")
        self.teach("小鲸 材质")
        self.assertEqual(self.rule("dor")["state"], "trial")
        self.assertTrue(self.facts())
        self.assertFalse(self.facts("DOR 其他"))

    def test_opposing_label_automatically_suspends_and_can_be_undone(self):
        self.train()
        issue = self.teach("小鲸 连接器", self.other["version"])
        self.assertFalse(self.facts())
        self.assertEqual(self.rule()["state"], "conflict")
        self.post("unlearn", id=issue["id"])
        self.assertEqual(self.rule()["state"], "active")
        self.assertTrue(self.facts())

    def test_training_undo_does_not_reassign_held_out_role_to_the_past(self):
        first, _, _ = self.train()
        self.post("unlearn", id=first["id"])
        self.assertFalse(self.facts())
        self.assertEqual(self.rule()["state"], "trial")
        self.teach("小鲸 成本")
        self.assertEqual(self.rule()["state"], "active")

    def test_replacing_a_training_example_cannot_reuse_the_old_proof(self):
        first, _, _ = self.train()
        self.post("unlearn", id=first["id"])
        self.teach("小鲸 双臂试验台")
        self.assertFalse(self.facts())
        self.assertIsNone(self.rule()["proof"])

    def test_withdraw_proof(self):
        _, _, last = self.train()
        self.post("unlearn", id=last["id"])
        self.assertEqual(self.rule()["state"], "trial")
        self.assertFalse(self.facts())

    def test_denies_two_live_destinations_in_one_question(self):
        self.train()
        for word in ["照片", "评价", "设备"]:
            self.teach("方舟 " + word, self.other["version"])
        self.assertTrue(self.facts("方舟 复核"))
        self.assertFalse(self.facts("小鲸 方舟"))

    def test_direct_topic_and_alias_outrank_adaptation(self):
        self.train()
        clean = self.put("后勤核对", "第一轮", "文件", aliases=["小鲸"])
        self.assertEqual([x["version"] for x in self.facts()], [clean["version"]])
        self.assertEqual(self.facts("灵巧手 小鲸")[0]["version"], self.other["version"])

    def test_persist_and_isolate(self):
        self.train()
        self.assertEqual(self.reopen().memory.search("小鲸")["facts"][0]["version"], self.version)
        adjacent = Workspace(self.directory, self.store, clock=self.w.clock)
        self.assertFalse(adjacent.memory.search("小鲸")["facts"])
        self.assertEqual(adjacent.adapt.report()["samples"], [])

    def test_erase_removes_learned_raw_examples(self):
        self.train()
        self.m.erase(self.version)
        self.assertEqual(self.post("evolution")["samples"], [])
        self.assertEqual(self.rules(), [])
        self.assertFalse(self.facts())
        self.put("双臂试验台", "重建")
        self.assertFalse(self.facts())

    def test_new_revision_does_not_inherit_learned_name(self):
        self.train()
        self.put("双臂试验台", "迁移", previous=self.version)
        self.assertFalse(self.facts())
        self.assertFalse(self.rules())
        self.assertNotIn("小鲸", str(self.post("evolution")))

    def test_expired_entry_and_labels_not_used(self):
        self.version = self.put("临时方案", "代班", expires=self.iso(2))["version"]
        self.train()
        self.assertTrue(self.facts())
        self.now += 2
        self.assertFalse(self.rules())
        self.assertFalse(self.facts())
        with self.assertRaises(ValueError):
            self.desk.handle("teach", {"query": "小鲸 组件", "version": self.version})

    def test_asof_does_not_apply_current_rules(self):
        self.train()
        self.assertTrue(self.facts())
        self.assertFalse(self.m.search("小鲸", at=self.iso())["facts"])

    def test_skill_memory_and_project_fact_are_unchanged(self):
        self.train()
        self.assertEqual(self.m.history(self.version), [self.entry])
        self.assertEqual(self.w.lessons(), [])
        self.assertEqual(self.w.list(), [])
