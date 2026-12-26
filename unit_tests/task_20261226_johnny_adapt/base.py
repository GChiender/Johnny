from unit_tests.task_20261226_johnny_recall.base import Case


class Learner(Case):
    def setUp(self):
        super().setUp()
        self.entry = self.put("双臂试验台", "本周机位蓝区", "场地记录", share=True)
        self.version = self.entry["version"]
        self.other = self.put("灵巧手", "接触力输出", "报表")

    def teach(self, query, version=None):
        return self.post("teach", query=query, version=version or self.version)

    def train(self, cue="小鲸"):
        return [self.teach(cue + " " + word) for word in ["日志", "录像", "材质"]]

    def rules(self):
        return self.post("evolution")["rules"]

    def rule(self, cue="小鲸"):
        rules = [r for r in self.rules() if r["cue"] == cue]
        self.assertEqual(len(rules), 1)
        return rules[0]

    def facts(self, query="小鲸 周报"):
        return self.m.search(query)["facts"]
