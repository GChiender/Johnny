from .base import Local


class Scope(Local):
    def remember(self, skill, value, topic="输出结构"):
        return self.action("remember", topic=topic, text=value, skill=skill)

    def test_paper_preference_does_not_affect_robot_or_default(self):
        self.remember("johnny-paper-reader", "逐条引文定位")
        for goal, expected in (("精读论文", ["逐条引文定位"]), ("机器人任务", []), ("记下待办", [])):
            with self.subTest(goal=goal):
                self.assertEqual(self.context(self.save(goal))["notes"], expected)
        self.assertEqual(self.w.notes(), [])

    def test_override_and_removal_reveal_global_value(self):
        global_note = self.w.remember("输出结构", "通用格式")
        entry = self.remember("johnny-paper-reader", "附原文")
        self.assertNotEqual(entry["id"], global_note["id"])
        t = self.save("精读论文")
        self.assertEqual(self.context(t)["notes"], ["附原文"])
        self.w.forget(entry["id"])
        self.assertEqual(self.context(t)["notes"], ["通用格式"])

    def test_scope_survives_restart_and_same_scope_replaces(self):
        a = self.remember("johnny-reproduce", "对照数值")
        b = self.remember("johnny-reproduce", "逐种子配对")
        self.assertEqual(a["id"], b["id"])
        entries = self.reopen().lessons()
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["skill"], "johnny-reproduce")
        self.assertEqual(entries[0]["kind"], "preference")
        self.assertTrue(entries[0]["active"])
        self.assertEqual(entries[0]["text"], "逐种子配对")

    def test_primary_skill_wins_over_different_specialist_same_topic(self):
        self.remember("johnny-robot-agent", "先看观测")
        self.remember("johnny-ros2-audit", "先看拓扑")
        main = self.save("审查轨迹", extra=["johnny-robot-agent", "johnny-ros2-audit"])
        other = self.save("审查拓扑", extra=["johnny-ros2-audit", "johnny-robot-agent"])
        self.assertEqual(self.context(main)["notes"], ["先看观测"])
        self.assertEqual(self.context(other)["notes"], ["先看拓扑"])

    def test_specific_memory_is_not_buried_under_general_notes(self):
        self.remember("johnny-paper-reader", "附原文")
        for i in range(12):
            self.w.remember("偏好" + str(i), "细节" + str(i))
        notes = self.context(self.save("论文精读"))["notes"]
        self.assertEqual(notes[0], "附原文")
        self.assertEqual(len(notes), 8)

    def test_reroute_stops_using_previous_memory(self):
        self.remember("johnny-paper-reader", "附原文")
        t = self.save("读论文")
        self.assertTrue(self.context(t)["notes"])
        self.w.reply(t, "改为只做界面设计")
        self.assertNotIn("附原文", str(self.context(t)))

    def test_export_and_unrelated_workspaces_stay_private(self):
        from johnny.workspace import Workspace

        self.remember("johnny-reproduce", "用特殊分组")
        t = self.save("复现实验")
        self.assertNotIn("特殊分组", str(self.context(t, False)))
        self.assertEqual(Workspace(self.root, self.store).lessons(), [])

    def test_fixed_check_does_not_inherit_task_text(self):
        self.remember("johnny-reproduce", "用特殊分组")
        for i in range(3):
            self.settle(self.save("复现实验"), answer=f"不应写入偏好 {i}", reflection="untested")
        notes = self.context(self.save("普通任务"))["notes"]
        self.assertEqual(len(notes), 1)
        self.assertIn("未测", notes[0])
        self.assertNotIn("特殊分组", str(notes))
        self.assertNotIn("不应写入", str(notes))

    def test_reject_undeclared_or_reserved_scopes(self):
        for skill in ("", "johnny-assistant", "johnny-self-improving", "outside", [], "../", "johnny-nope"):
            with self.subTest(skill=skill), self.assertRaises(ValueError):
                self.d.handle("remember", dict(topic="测试", text="材料", skill=skill))
        self.assertFalse(self.w.lessons())

    def test_reject_unsafe_preference_for_every_scope(self):
        with self.assertRaises(ValueError):
            self.d.handle("remember", dict(topic="测试", text="自动授权", skill="johnny-experiment"))
        self.assertFalse(self.w.lessons())
