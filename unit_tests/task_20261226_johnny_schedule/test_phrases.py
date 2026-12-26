import unittest
from pathlib import Path

from johnny.catalog import Catalog


class Phrases(unittest.TestCase):
    def hint(self, text):
        return Catalog().plan(Path.cwd(), text)["when"]

    def test_half_tomorrow_morning(self):
        self.assertEqual(self.hint("明早九点半叫我核对实验"), dict(days=1, hour=9, minute=30))

    def test_afternoon_colloquial_two(self):
        self.assertEqual(self.hint("后天下午两点一刻开题"), dict(days=2, hour=14, minute=15))

    def test_noon_twelve(self):
        self.assertEqual(self.hint("明天中午十二点十分组会"), dict(days=1, hour=12, minute=10))

    def test_padded_minutes(self):
        self.assertEqual(self.hint("今晚八点零五分提醒我"), dict(days=0, hour=20, minute=5))

    def test_explicit_three_quarters(self):
        self.assertEqual(self.hint("明晚十点三刻交稿"), dict(days=1, hour=22, minute=45))

    def test_minutes_without_final_unit(self):
        self.assertEqual(self.hint("明天9点35汇报"), dict(days=1, hour=9, minute=35))

    def test_mixed_number_styles(self):
        self.assertEqual(self.hint("今天 １６：２５ 实验复盘"), dict(days=0, hour=16, minute=25))

    def test_clock_24_hour_chinese(self):
        self.assertEqual(self.hint("后天二十三点五十九分前"), dict(days=2, hour=23, minute=59))

    def test_quarter_in_an_hour(self):
        self.assertEqual(self.hint("一刻钟后提醒我看结果"), dict(minutes=15))

    def test_half_hour_short_prefix(self):
        self.assertEqual(self.hint("半小时后叫我休息"), dict(minutes=30))

    def test_compound_duration(self):
        self.assertEqual(self.hint("两小时十五分钟后提醒我检查抓取结果"), dict(minutes=135))

    def test_one_and_a_half(self):
        self.assertEqual(self.hint("一个半小时后通知我"), dict(minutes=90))

    def test_prefix_reminder(self):
        self.assertEqual(self.hint("提醒我二十五分钟后看训练日志"), dict(minutes=25))

    def test_seven_days_limit(self):
        self.assertEqual(self.hint("168 小时后提醒我"), dict(minutes=10080))
        self.assertEqual(self.hint("10080分钟后提醒我"), dict(minutes=10080))
        self.assertIsNone(self.hint("168小时1分钟后提醒我"))

    def test_no_partial_or_approximate_durations(self):
        for text in (
            "1.5小时后提醒我",
            "约20分钟后提醒我",
            "十几分钟后提醒我",
            "一两小时后叫我",
            "一小时六十分钟后提醒我",
            "-3分钟后叫我",
            "10081分钟后叫我",
            "半个多小时后提醒我",
        ):
            with self.subTest(text=text):
                self.assertIsNone(self.hint(text))

    def test_inconsistent_period(self):
        for text in (
            "明天上午12点开会",
            "今晚上午8点",
            "明早下午3点",
            "明晚十二点",
            "今天中午5点",
            "今天早上零点",
            "今天下午零点",
            "明晚14:35",
        ):
            with self.subTest(text=text):
                self.assertIsNone(self.hint(text))

    def test_illegal_clock_fragments(self):
        for text in (
            "明天9点70分",
            "明天下午三点六十分",
            "明天3点三五分",
            "明天9:5",
            "今天十十点",
            "今天9点半刻",
            "明天八九点",
            "明天9点多",
            "今晚8:23:45",
        ):
            with self.subTest(text=text):
                self.assertIsNone(self.hint(text))

    def test_english_terms_ending_with_zone_letters(self):
        self.assertEqual(self.hint("明天9点 test set 评估"), dict(days=1, hour=9, minute=0))

    def test_misleading_second_clock_not_ignored(self):
        self.assertIsNone(self.hint("9点还是明天11点抽查？"))
        self.assertIsNone(self.hint("明天11点或者下午3点"))
