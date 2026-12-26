from unit_tests.task_20261226_johnny_pulse.base import Case as Parent

PROMPT = "传感器时间基准？"
ONE = "整理飞行标定曲线的统计量"
TWO = "补充飞行标定曲线的图注"
NEXT = "给飞行标定曲线标上单位"


class Case(Parent):
    def solved(self, goal, question=PROMPT, *, refs=("复核记录第 4 页",), task=None):
        wait = self.answer(goal, "还需核对一个条件", (), task=task, wait=question)
        self.w.reply(wait["id"], "仅供当轮使用的临时答复")
        return self.answer(task=wait["id"], text="该轮已核验，临时说明不应扩散", evidence=refs)

    def pair(self):
        return self.solved(ONE), self.solved(TWO)

    def cases(self):
        self.step()
        return [i for i in self.feed()["items"] if i["category"] == "pattern"]

    def pattern(self):
        rows = self.cases()
        self.assertEqual(len(rows), 1, "需从不同任务的中途澄清主动发现重复障碍")
        return rows[0]
