import copy

from unit_tests.task_20261226_johnny_recall.base import Case as Parent


def cell(i, shade="逆光", new=85, *, old=70, stage="train", block=None, **options):
    return dict(
        block=block or f"{stage}-{i}",
        stage=stage,
        factors={"光照": shade},
        scores={"原版": old, "变体": new},
        **options,
    )


def sample(train=4, test=4):
    return dict(
        title="标注流程比较",
        metric="核验通过分",
        direction="max",
        baseline="原版",
        min_gain=0,
        max_loss=0,
        rows=[
            r
            for stage, n in [("train", train), ("test", test)]
            for i in range(n)
            for r in (cell(i, stage=stage), cell(i, "正常", 60, stage=stage))
        ],
    )


class Case(Parent):
    def probe(self, dataset=None):
        original = sample() if dataset is None else dataset
        before = copy.deepcopy(original)
        result = self.post("probe", dataset=original)
        self.assertEqual(original, before)
        return result
