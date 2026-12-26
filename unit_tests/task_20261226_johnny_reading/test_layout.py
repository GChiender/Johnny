"""仿照排版现象构造，不从论文复制段落。"""

import json
import subprocess
from unittest.mock import patch

from johnny.reader_io import extract_pdf

from .test_reading import ReadingCase, source


class Layout(ReadingCase):
    def test_broken_formula_glyph_does_not_invalidate_an_entire_pdf(self):
        fake = {"pages": ["Introduction\nA camera", "\nA\x01B\n", "Results\nLatency was 12 ms."]}
        run = subprocess.CompletedProcess([], 0, json.dumps(fake).encode(), b"")
        with patch("subprocess.run", return_value=run):
            try:
                text = extract_pdf(b"%PDF-1.7\nfixture")["text"]
            except ValueError as exc:
                self.fail(f"应标出公式页，保留其他两页。{exc}")
        self.assertEqual(text, "Introduction\nA camera\f\nA�B\n\fResults\nLatency was 12 ms.")
        doc = self.analyze(source(text), question="延迟")["documents"][0]
        self.assertEqual(doc.get("uncertain_pages"), [2])
        self.assertEqual(doc["matches"][0]["page"], 3)

    def test_only_unreadable_characters_cannot_be_claimed_as_text(self):
        run = subprocess.CompletedProcess([], 0, json.dumps({"pages": ["\x01\x02", "�"]}).encode(), b"")
        with patch("subprocess.run", return_value=run), self.assertRaisesRegex(ValueError, "OCR"):
            extract_pdf(b"%PDF-1.7\nfixture")

    def test_warning_follows_selected_damaged_text(self):
        row = self.excerpt(source("Results\nLatency was 1� ms."), question="延迟")[0]
        draft = self.select(row["id"])
        self.assertIn("失真", draft["markdown"])
        self.assertIn("失真", draft["goal"])
        self.assertIn("1� ms", draft["goal"])
        self.assertNotIn("1 ms", draft["goal"])

    def test_affiliations_are_not_headers(self):
        row = self.excerpt(
            source("1 Meadow University 2 Hill Institute\nA benchmark is released."), question="benchmark"
        )[0]
        self.assertEqual(row["section"], "")

    def test_chart_ticks_and_hash_annotations_are_preserved(self):
        text = "V. EXPERIMENTS\n0 1 2 3 4 5\n#3 #4init\nThe grasp success rate is 54%."
        row = self.excerpt(source(text), question="成功率")[0]
        self.assertEqual(row["section"], "V. EXPERIMENTS")
        self.assertIn("#3", row["quote"])

    def test_value_rows_are_not_headings(self):
        text = "4 Experiment Setup\n14 -> 512\n# encoder layers 5\n4 RGB frames\nCamera latency is 11 ms."
        row = self.excerpt(source(text), question="延迟")[0]
        self.assertEqual(row["section"], "4 Experiment Setup")
        self.assertIn("RGB frames", row["quote"])

    def test_ordinary_sentences_starting_in_numbers_do_not_steal_a_heading(self):
        row = self.excerpt(
            source("Methods\n15 tasks use two hands.\n2 hours.\nThe camera is fixed."), question="相机"
        )[0]
        self.assertEqual(row["section"], "Methods")
        self.assertIn("2 hours.", row["quote"])

    def test_spaced_title_after_roman_numeral_marks_limitations(self):
        row = self.excerpt(
            source("VII. L IMITATIONS\nThe smooth surface is unique to the laboratory."), question="surface"
        )[0]
        self.assertEqual(row["kind"], "局限")
        self.assertEqual(row["section"], "VII. L IMITATIONS")

    def test_letter_subsections_after_references_restore_appendix(self):
        text = "References\n[2] 97% success rate.\fA More Details\nA.1 Data Split\nWe report a 38% success rate."
        rows = self.excerpt(source(text), question="成功率")
        self.assertTrue(rows)
        self.assertEqual(rows[0]["section"], "A.1 Data Split")
        self.assertEqual(rows[0]["page"], 2)
        self.assertNotIn("97%", str(rows))

    def test_author_initial_is_not_an_appendix(self):
        text = "Results\nCamera latency is 20 ms.\nR EFERENCES\nA. Smith and B. Jones\nA benefit of low latency. 1 ms."
        rows = self.excerpt(source(text), question="延迟")
        self.assertNotIn("1 ms", str(rows))
        self.assertIn("20 ms", str(rows))

    def test_markdown_and_numbered_utf8_headings(self):
        row = self.excerpt(
            source("## 二、 实验设置\n相机频率为 20 Hz。\n2.3 控制时延\n执行延迟 14 毫秒。"),
            question="延迟",
        )[0]
        self.assertEqual(row["section"], "2.3 控制时延")

    def test_hyphenated_line_wrap_matches_without_rewriting_the_quote(self):
        text = "2 Evaluation\nIn simula-\ntion the policy learns fast."
        rows = self.excerpt(source(text), question="仿真")
        self.assertTrue(rows)
        self.assertIn("simula-\ntion", rows[0]["quote"])
        self.assertIn("仿真", rows[0]["cues"])
        self.assertEqual(rows[0]["line"], 2)

    def test_explicit_hyphenated_robot_task_survives_line_break(self):
        self.assertTrue(self.excerpt(source("For Stack-\nBox the system failed."), question="Stack-Box"))
        self.assertFalse(self.excerpt(source("For Stack-\nBox the system failed."), question="StackBox"))

    def test_realworld_and_real_world_conditions(self):
        for label in ("Realworld", "Real World", "Real-world"):
            with self.subTest(label=label):
                rows = self.excerpt(source(label + " trials were recorded."), question="实机")
                self.assertTrue(rows)
                self.assertIn("实机", rows[0]["cues"])

    def test_negated_trial_environment_is_not_an_affirmative_cue(self):
        for quote, tag in (
            ("No real-world experiments were performed.", "实机"),
            ("没有实机试验，仅做仿真。", "实机"),
            ("Without simulation we run 5 trials.", "仿真"),
        ):
            with self.subTest(text=quote):
                row = self.excerpt(source(quote))[0]
                self.assertNotIn(tag, row["cues"])

    def test_number_of_trials_wins_over_generic_mention(self):
        text = "Overview\nThe success rate is compared to 2 baselines.\fResults\nSuccess rate is 72% on 50 trials."
        hits = self.excerpt(source(text), question="成功率")
        self.assertEqual(hits[0]["page"], 2)
        self.assertEqual(len(hits), 2)

    def test_long_document_keeps_the_strongest_match_in_original_page(self):
        repeated = "\n\n".join("Success rate comparison " + str(i) for i in range(3100))
        text = "Experiments\n" + repeated + "\fSuccess rate was 83% over 100 trials."
        hits = self.excerpt(source(text), question="成功率")
        self.assertEqual(len(hits), 6)
        self.assertEqual(hits[0]["page"], 2)
        self.assertEqual(hits[1]["line"], 2)

    def test_weak_term_overlap_is_not_a_complete_match(self):
        rows = self.excerpt(source("We discuss 2 baselines."), question="成功率和基线")
        self.assertTrue(rows)
        self.assertIn("成功率", rows[0].get("missing_terms", []))
        self.assertNotIn("基线", rows[0]["missing_terms"])

    def test_appendix_cross_reference_does_not_create_a_heading(self):
        text = "3 Results\nMore details in\nAppendix C.\nCamera latency is 8 ms."
        self.assertEqual(self.excerpt(source(text), question="延迟")[0]["section"], "3 Results")

    def test_inline_appendix_statistics_are_not_swallowed_as_headings(self):
        text = "References\n[1] Old results.\fAppendix\nB.2 Trials We used 41 trials to test transfer.\nA new scene."
        hits = self.excerpt(source(text), question="试次数")
        self.assertTrue(hits)
        self.assertIn("41 trials", hits[0]["quote"])

    def test_appendix_numeric_prose_can_also_close_reference_section(self):
        text = "References\n[1] 99 trials.\fC.3.1 Validation 34 trials were recorded."
        hits = self.excerpt(source(text), question="试次数")
        self.assertTrue(hits)
        self.assertIn("34 trials", hits[0]["quote"])
        self.assertNotIn("99 trials", str(hits))

    def test_markdown_heading_with_a_year_is_valid(self):
        row = self.excerpt(source("# Field Report 2026\nThe grasp failed."), question="抓取")[0]
        self.assertEqual(row["section"], "Field Report 2026")

    def test_lone_success_word_not_equivalent_to_a_success_rate(self):
        matches = self.excerpt(source("This success motivates our next study."), question="success rate")
        self.assertFalse(matches)

    def test_timing_heading_does_not_count_as_a_body_match(self):
        text = "3.2 Inference Latency\nWe used batch size eight."
        entries = self.excerpt(source(text), question="延迟")
        self.assertTrue(entries)
        self.assertIn("延迟", entries[0]["missing_terms"])

    def test_narrow_explicit_limitations_question_prioritizes_the_section(self):
        text = "2 Experiments\nA failure occurred on 8% of all trials.\f4 Limitations\nOnly indoor scenes were tested."
        entries = self.excerpt(source(text), question="局限性")
        self.assertEqual(entries[0]["page"], 2)
        self.assertEqual(entries[0]["section"], "4 Limitations")
