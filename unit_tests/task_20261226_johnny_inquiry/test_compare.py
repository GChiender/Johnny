from .base import Case


class Measurements(Case):
    def metric(self, value, limit, name="末端时延"):
        self.keep("技术约定", f"{name} {limit}")
        self.keep("回放", f"第一个目标\f{name} = {value}")
        return self.scan()[0]

    def test_computes_deficit_with_time_unit_change(self):
        report = self.metric("0.103 s", "≤ 80 ms")
        self.assertEqual(report["category"], "metric")
        self.assertEqual(report["status"], "breach")
        self.assertEqual(report["calculation"]["gap"], "23")
        self.assertEqual(report["calculation"]["unit"], "ms")
        self.assertIn("23 ms", report["summary"])
        self.assertEqual({item["title"] for item in report["evidence"]}, {"回放", "技术约定"})
        self.assertEqual(next(e["page"] for e in report["evidence"] if e["title"] == "回放"), 2)

    def test_decimal_equal_at_boundary(self):
        result = self.metric("300 毫秒", "<= 0.3 秒")
        self.assertEqual(result["status"], "met")
        self.assertEqual(result["calculation"]["gap"], "0")

    def test_minimum_frequency(self):
        result = self.metric("0.08 kHz", ">= 100 Hz", "控制频率")
        self.assertEqual(result["status"], "breach")
        self.assertEqual(result["calculation"]["gap"], "20")

    def test_percentage_points_not_relative_percentage(self):
        r = self.metric("72.4%", "≥ 80 %", "抓取成功率")
        self.assertEqual(r["calculation"]["gap"], "7.6")
        self.assertIn("百分点", r["summary"])

    def test_same_values_expressed_in_different_units(self):
        r = self.metric("1 cm", "= 10 mm", "滑移距离")
        self.assertEqual(r["status"], "equivalent")

    def test_conflicting_values_not_silently_averaged(self):
        r = self.metric("10 ms", "= 80 ms")
        self.assertEqual(r["status"], "conflict")
        self.assertIsNone(r["calculation"])

    def test_incompatible_units_declined(self):
        result = self.metric("7 m", "<= 70 ms")
        self.assertEqual(result["status"], "conflict")
        self.assertIn("单位", result["summary"])

    def test_three_way_conflict_blocks_apparent_success(self):
        self.metric("80 ms", "<= 110 ms")
        self.keep("晚间回放", "末端时延 = 120 ms")
        finding = self.ask("末端时延")
        self.assertEqual(finding["status"], "conflict")
        self.assertIsNone(finding["calculation"])

    def test_fact_can_supply_limit_but_changed_version_invalidates_it(self):
        self.keep("测量", "相机延迟 = 83 ms")
        limit = self.put("相机延迟", "≤ 75 ms")
        self.assertEqual(self.scan()[0]["status"], "breach")
        self.put("相机延迟", "≤ 90 ms", previous=limit["version"])
        self.assertEqual(self.scan()[0]["status"], "met")

    def test_no_comparison_across_subjects(self):
        self.keep("不同对象", "主臂时延 = 81 ms\n副臂时延 <= 65 ms")
        self.assertFalse(self.scan())

    def test_no_unanchored_arithmetic_or_single_data(self):
        self.keep("草稿", "假设 A = 30 ms 或 40 ms，算法有争议。\n速度 = abc\n延迟 = 2e6 ms\n过载 = 24 ms")
        self.assertFalse(self.scan())

    def test_no_arithmetic_from_answer_or_quoted_source(self):
        self.answer(text="相机延迟 = 120 ms")
        self.keep("资料", "相机延迟 <= 65 ms\n> 相机延迟 = 123 ms")
        self.assertFalse(self.scan())
