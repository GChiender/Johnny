from unit_tests.task_20261226_johnny_recall.base import Case as Parent


class Case(Parent):
    def keep(self, title, text, **kwargs):
        return self.post("keep", title=title, text=text, **kwargs)

    def ask(self, query):
        return self.post("investigate", query=query)

    def scan(self):
        return self.post("discover")["items"]
