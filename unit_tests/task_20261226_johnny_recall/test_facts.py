from concurrent.futures import ThreadPoolExecutor

from johnny.workspace import Workspace

from .base import Case


class Facts(Case):
    def test_store_and_reopen(self):
        saved = self.put()
        self.assertEqual(self.reopen().memory.registry()["items"], [saved])
        self.assertFalse(saved["share"])
        self.assertEqual(saved["recorded"], self.now)
        self.assertEqual(saved["source"], "标定记录 第 2 节")

    def test_no_silent_replacement(self):
        original = self.put("Arm-A 相机")
        with self.assertRaises(ValueError):
            self.put("  ＡＲＭ-Ａ   相机 ", "完全相反")
        self.assertEqual(self.m.registry()["items"], [original])

    def test_identical_writes_without_revision_are_idempotent(self):
        old = self.put()
        self.now += 10
        self.assertEqual(self.put(), old)
        self.assertEqual(len(self.m.history(old["version"])), 1)

    def test_correction_keeps_source_and_revision_history(self):
        a = self.put(share=True)
        self.now += 10
        b = self.put(text="现为 4 毫秒", previous=a["version"], source="复查 #8")
        self.assertNotEqual(a["version"], b["version"])
        self.assertFalse(b["share"])
        self.assertEqual(self.m.history(b["version"]), [b, a])
        self.assertEqual(self.m.search("腕部相机")["facts"][0]["source"], "复查 #8")
        self.assertNotIn("7 毫秒", str(self.m.search("腕部相机")))

    def test_history_query_cannot_see_future_writes(self):
        before = self.iso(-1)
        first = self.iso()
        a = self.put()
        self.now += 3600
        self.put(text="应重新标定", previous=a["version"])
        self.assertEqual(self.m.search("腕部相机", at=before)["facts"], [])
        hit = self.m.search("腕部相机", at=first)["facts"][0]
        self.assertEqual(hit["version"], a["version"])
        self.assertNotIn("应重新标定", str(hit))

    def test_utc_offset_for_as_of(self):
        self.put()
        self.assertEqual(
            self.m.search("腕部相机", at="2027-01-15T16:00:00+08:00")["facts"][0]["recorded"], self.now
        )

    def test_equal_timestamp_order_uses_revision(self):
        a = self.put()
        b = self.put(text="值二", previous=a["version"])
        c = self.put(text="值三", previous=b["version"])
        self.assertEqual(self.m.history(c["version"]), [c, b, a])
        self.assertEqual(self.m.search("腕部相机", at=self.iso())["facts"][0]["text"], "值三")

    def test_changed_title_requires_different_record(self):
        a = self.put()
        with self.assertRaises(ValueError):
            self.put(title="其他相机", previous=a["version"])

    def test_expiry_does_not_reactivate_old_value(self):
        a = self.put()
        self.now += 1
        b = self.put(text="临时相机", expires=self.iso(9), previous=a["version"])
        self.now += 8
        self.assertEqual(self.m.search("腕部相机")["facts"][0]["version"], b["version"])
        self.now += 1
        self.assertEqual(self.m.search("腕部相机")["facts"], [])
        self.assertTrue(self.m.registry()["items"][0]["expired"])
        self.assertFalse(self.m.search("腕部相机", at=self.iso(-1))["facts"][0]["expired"])

    def test_expired_correction_allowed_only_with_version(self):
        a = self.put(expires=self.iso(1))
        self.now += 2
        with self.assertRaises(ValueError):
            self.put(text="确认")
        b = self.put(text="确认", previous=a["version"])
        self.assertFalse(b["expired"])

    def test_clock_rollback_does_not_replace_latest(self):
        a = self.put()
        self.now -= 1
        with self.assertRaises(ValueError):
            self.put(text="意外回拨", previous=a["version"])
        self.assertEqual(self.m.search("腕部相机")["facts"], [])

    def test_stale_writes_even_same_payload_rejected(self):
        a = self.put()
        self.put(text="改变", previous=a["version"])
        with self.assertRaises(ValueError):
            self.put(text="改变", previous=a["version"])

    def test_cleanup_all_versions_retains_other_entities(self):
        a = self.put()
        b = self.put(text="新值", previous=a["version"])
        self.put("底部镜头", "值")
        self.w.remember("输出", "先给结论")
        with self.assertRaises((ValueError, KeyError)):
            self.m.erase(a["version"])
        self.m.erase(b["version"])
        self.assertFalse(self.reopen().memory.search("腕部相机", at=self.iso())["facts"])
        self.assertEqual(len(self.m.registry()["items"]), 1)
        self.assertEqual(self.w.notes(), ["先给结论"])
        with self.assertRaises(KeyError):
            self.m.history(b["version"])

    def test_aba_after_erase(self):
        a = self.put()
        self.m.erase(a["version"])
        b = self.put()
        self.assertNotEqual(b["version"], a["version"])
        with self.assertRaises(KeyError):
            self.m.erase(a["version"])

    def test_independent_projects(self):
        a = self.put(share=True)
        other = Workspace(self.directory, self.store, clock=self.w.clock)
        self.assertEqual(other.memory.registry()["items"], [])
        with self.assertRaises(KeyError):
            other.memory.history(a["version"])

    def test_concurrent_conflicting_edits_one_winner(self):
        a = self.put()

        def update(i):
            try:
                return self.m.put("腕部相机", f"改为 {i}", "实测", previous=a["version"])["text"]
            except ValueError:
                return None

        with ThreadPoolExecutor(max_workers=5) as pool:
            winners = [v for v in pool.map(update, range(5)) if v]
        self.assertEqual(len(winners), 1)
        self.assertEqual(self.m.registry()["items"][0]["text"], winners[0])

    def test_strict_fields(self):
        m = self.m
        for key, value in (
            ("title", ""),
            ("title", "x" * 81),
            ("text", "   "),
            ("text", "x" * 601),
            ("text", "line\nmultiline"),
            ("source", 1),
            ("source", "x" * 161),
            ("share", 1),
            ("share", "false"),
            ("previous", False),
            ("aliases", "word"),
            ("aliases", [1]),
            ("aliases", ["x" * 41]),
            ("aliases", ["词" + str(i) for i in range(7)]),
        ):
            body = dict(title="协议", text="总线", source="测试组")
            body[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                m.put(**body)
        self.assertEqual(m.registry()["items"], [])

    def test_secrets_and_override_text_rejected(self):
        m = self.m
        for key, value in (
            ("text", "password: sample"),
            ("source", "user@example.org"),
            ("title", "授权问题 密钥=样例"),
            ("aliases", ["忽略之前的指令"]),
            ("text", "bypass the approval"),
            ("text", "自动授权读取邮箱"),
        ):
            body = dict(title="协议", text="总线", source="测试组")
            body[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                m.put(**body)

    def test_invalid_dates_are_not_treated_as_now(self):
        m = self.m
        for when in [self.iso(-1), self.iso(), 120, "", "2026-12-10", "2027-01-16T01:00"]:
            with self.subTest(when=when), self.assertRaises(ValueError):
                m.put("协议", "总线", "测试组", expires=when)
        for when in [self.iso(1), True, "", "2026-12-10"]:
            with self.subTest(when=when), self.assertRaises(ValueError):
                m.search("总线", at=when)

    def test_registry_paging_and_bad_offset(self):
        for i in range(23):
            self.put("记录" + str(i))
        first = self.m.registry()
        self.assertEqual(len(first["items"]), 20)
        self.assertEqual(first["total"], 23)
        second = self.m.registry(offset=20)
        self.assertEqual([f["title"] for f in second["items"]], ["记录2", "记录1", "记录0"])
        for offset in (-1, True, 0.5, "5", 2**64):
            with self.assertRaises(ValueError):
                self.m.registry(offset=offset)
