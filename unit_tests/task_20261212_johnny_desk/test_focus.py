import json

from johnny import bridge
from johnny.desk import Desk
from johnny.workspace import Workspace
from .test_desk import Fixture


class Focus(Fixture):
    def setUp(self):
        super().setUp()
        self.now = 1800000000
        self.w = Workspace(self.project, self.state, clock=lambda: self.now)
        self.d = Desk(self.w)
        self.jobs = []

    def save(self, goal, **kw):
        self.now += 1
        task = self.w.add(goal, **kw)["id"]
        self.jobs.append(task)
        return task

    def focus(self, text="今天先做什么？"):
        return self.d.handle("plan", {"goal": text}).get("focus", {})

    def ids(self, text="今天先做什么？"):
        return [r["id"] for r in self.focus(text).get("jobs", [])]

    def test_first_action_with_reason(self):
        upcoming = self.save("复现", due="2030-10-02T08:00+08:00")
        blocked = self.save("决定范围")
        lease = self.w.start(blocked)
        self.w.finish(blocked, lease, dict(status="waiting", question="按哪一版？",
                      reflection="none", evidence=[], answer="需要确定版本"))
        late = self.save("过期", due="2021-10-02T08:00+08:00")
        self.assertEqual(self.ids(), [late, blocked, upcoming])
        self.assertIn("到期", self.focus()["jobs"][0]["reason"])

    def test_recovery_before_fresh_work(self):
        failed = self.save("执行有误")
        self.w.fail(failed, self.w.start(failed), "失败")
        fresh = self.save("正常")
        self.assertEqual(self.ids("我还有什么待办"), [failed, fresh])
        self.assertNotIn("失败", json.dumps(self.focus(), ensure_ascii=False))

    def test_continue_sorts_by_last_touch_not_deadline(self):
        t = self.save("比较论文")
        newest = self.save("设计实验", due="2020-10-02T08:00+08:00")
        self.now += 1
        self.w.reply(t, "先比较划分")
        self.assertEqual(self.ids("接着做"), [t, newest])
        self.assertEqual(self.w.get(t)["status"], "ready")

    def test_hidden_or_in_progress_items_are_not_restarted(self):
        a = self.save("未处理")
        for action in ("pause", "cancel", "complete"):
            self.w.change(self.save(action), action)
        self.w.start(self.save("正在处理"))
        self.assertEqual(self.ids("what should I do next?"), [a])
        self.assertEqual(len(self.w.list()), 5)

    def test_bounded_and_project_local(self):
        Workspace(self.root,self.state).add("别的项目")
        self.assertEqual(self.focus().get("jobs"), [])
        for i in range(9):
            self.save("测试" + str(i))
        self.assertEqual(len(self.ids()), 5)
        self.assertTrue(set(self.ids()) <= set(self.jobs))

    def test_quotes_and_other_subjects_get_no_local_cards(self):
        self.save("未公开的组会计划")
        for prompt in ["翻译“今天先做什么？”", "接着做机器人算法", "上周谁问我还有什么待办"]:
            with self.subTest(prompt=prompt):
                self.assertFalse(self.focus(prompt))

    def test_cards_not_silently_shared(self):
        self.save("封存资料")
        t = self.save("今天先做什么？")
        self.assertNotIn("封存资料", bridge.context(self.w, t, local=True))
        self.assertNotIn("封存资料", bridge.cockpit(self.w, t))
