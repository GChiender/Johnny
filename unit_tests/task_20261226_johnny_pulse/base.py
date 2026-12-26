from unit_tests.task_20261226_johnny_inquiry.base import Case as Parent


class Case(Parent):
    def step(self):
        return self.post("think")

    def feed(self, hidden=False):
        return self.post("pulse", hidden=hidden)

    def item(self, category=None):
        entries = self.feed()["items"]
        if category:
            entries = [r for r in entries if r["category"] == category]
        self.assertEqual(len(entries), 1, str([r["category"] for r in entries]))
        return entries[0]

    def react(self, card, action):
        return self.post("react", version=card["version"], action=action)

    def control(self, paused):
        state = self.feed()
        return self.post("pulse-control", paused=paused, epoch=state["epoch"])

    def breach(self):
        self.keep("仪表", "抓取耗时 = 210 ms")
        self.keep("说明", "抓取耗时 <= 150 ms")
        self.step()
        return self.item("metric")
