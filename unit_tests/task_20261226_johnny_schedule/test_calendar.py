import unittest
from datetime import date, timedelta

from johnny.timing import time_hint
from johnny.workspace import due_epoch


class Calendar(unittest.TestCase):
    def check_date(self, text, expected, hour, minute):
        self.assertEqual(time_hint(text), dict(date=expected.isoformat(), hour=hour, minute=minute))

    def test_next_week_relative_to_monday(self):
        monday = date.today() - timedelta(days=date.today().weekday())
        self.check_date("下周三下午两点提交", monday + timedelta(days=9), 14, 0)

    def test_this_sunday_with_xingqi(self):
        monday = date.today() - timedelta(days=date.today().weekday())
        self.check_date("本星期天 18:30 前复盘", monday + timedelta(days=6), 18, 30)

    def test_nearest_unspecified_weekday(self):
        d = date.today()
        self.check_date("周五上午九点半跑对照", d + timedelta(days=(4 - d.weekday()) % 7), 9, 30)

    def test_next_week_number(self):
        monday = date.today() - timedelta(days=date.today().weekday())
        self.check_date("下星期一 09:30 做简报", monday + timedelta(days=7), 9, 30)

    def test_gregorian_leap_day(self):
        self.check_date("2028年2月29日晚上八点开组会", date(2028, 2, 29), 20, 0)

    def test_date_with_hyphens(self):
        self.check_date("在 2029-01-02 18:45 提交预印本", date(2029, 1, 2), 18, 45)

    def test_no_year_is_next_occurrence(self):
        today = date.today()
        next_jan = date(today.year + int((today.month, today.day) > (1, 1)), 1, 1)
        self.check_date("1月1号中午12点核对经费", next_jan, 12, 0)

    def test_week_and_year_transitions(self):
        # 以周日为界；本周一已是过去，不能自动滚到下周一。
        import inspect

        from johnny import timing

        self.assertIn("today", inspect.signature(timing.time_hint).parameters)
        on = date(2028, 12, 31)
        self.assertEqual(time_hint("下周一9点组会", today=on), dict(date="2029-01-01", hour=9, minute=0))
        self.assertEqual(time_hint("这周一9点组会", today=on), dict(date="2028-12-25", hour=9, minute=0))
        self.assertEqual(time_hint("周日9点", today=on), dict(date="2028-12-31", hour=9, minute=0))
        self.assertEqual(
            time_hint("2月29日9点", today=date(2027, 12, 31)), dict(date="2028-02-29", hour=9, minute=0)
        )

    def test_impossible_dates_do_not_shift(self):
        for text in (
            "2027年2月29日9点",
            "2027-02-29 09:30",
            "4月31日9点",
            "本周八下午2点",
            "下下周一9点",
            "上周一11点",
            "前天上午9点",
        ):
            with self.subTest(text=text):
                self.assertIsNone(time_hint(text))

    def test_timezone_overflow_rejected_before_write(self):
        for value in ("0001-01-01T00:00+14:00", "9999-12-31T23:59-12:00"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                due_epoch(value)
