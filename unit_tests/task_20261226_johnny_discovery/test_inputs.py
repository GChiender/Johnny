from .base import Case, sample


class Constraints(Case):
    def reject(self, data):
        with self.assertRaises(ValueError):
            self.desk.handle("probe", dict(dataset=data))

    def test_invalid_fields(self):
        self.probe()
        for key, x in [
            ("rows", []),
            ("rows", [False]),
            ("metric", ""),
            ("min_gain", -1),
            ("max_loss", True),
            ("min_gain", float("nan")),
            ("min_gain", 10**160),
            ("direction", "more"),
            ("direction", []),
            ("baseline", "other"),
            ("url", "some url"),
            ("title", " API_KEY: sample "),
            ("title", "样例\n命令"),
        ]:
            with self.subTest(key=key):
                self.reject({**sample(), key: x})
        for key in sample():
            data = sample()
            data.pop(key)
            self.reject(data)

    def test_invalid_cells(self):
        self.probe()
        for key, x in [
            ("count", 0),
            ("count", 1000001),
            ("count", 1.0),
            ("count", True),
            ("block", None),
            ("block", ""),
            ("stage", "dev"),
            ("stage", True),
            ("exec", "action"),
            ("factors", []),
            ("factors", {}),
            ("factors", {"光照": 1}),
            ("factors", {"光照": "x", "额外": "1"}),
            ("scores", None),
            ("scores", {}),
            ("scores", {"A": 1}),
            ("scores", {"原版": 1, "变体": True}),
            ("scores", {"原版": 1, "变体": float("inf")}),
            ("scores", {"原版": 1, "变体": 10**100}),
            ("blocked", "原版"),
            ("blocked", ["不存在"]),
            ("blocked", [[]]),
            ("blocked", ["变体", "变体"]),
        ]:
            data = sample()
            data["rows"][0][key] = x
            with self.subTest(key=key):
                self.reject(data)

    def test_identical_block_cannot_cross_the_partition(self):
        self.probe()
        data = sample()
        data["rows"][8]["block"] = "ＴＲＡＩＮ-０"
        self.reject(data)

    def test_duplicate_cell_cannot_increase_support(self):
        self.probe()
        data = sample()
        data["rows"].append(dict(data["rows"][0]))
        self.reject(data)

    def test_reject_single_option_and_non_equivalent_columns(self):
        self.probe()
        data = sample()
        for row in data["rows"]:
            del row["scores"]["变体"]
        self.reject(data)
        data = sample()
        data["rows"][0]["scores"] = {"新名称": 20, "原版": 5}
        self.reject(data)

    def test_prevent_partitioning_explosion(self):
        self.probe()
        data = sample()
        data["rows"] = data["rows"] * 1000
        self.reject(data)
        data = sample()
        for row in data["rows"]:
            row["factors"] = {"因子" + str(i): "a" for i in range(6)}
        self.reject(data)

    def test_single_phase_test_only_is_invalid(self):
        self.probe()
        self.reject(sample(train=0, test=4))

    def test_missing_attributes(self):
        self.probe()
        for key in ["scores", "factors", "stage", "block"]:
            data = sample()
            data["rows"][0].pop(key)
            self.reject(data)

    def test_desk_extra_fields_and_empty_body(self):
        self.probe()
        for body in [None, {}, {"dataset": sample(), "path": "x"}]:
            with self.assertRaises(ValueError):
                self.desk.handle("probe", body)
