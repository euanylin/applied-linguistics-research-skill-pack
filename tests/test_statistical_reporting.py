"""Synthetic English and Chinese manuscript reporting checks."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from stats_auditor import screen


class ReportingTests(unittest.TestCase):
    def test_indented_paragraph_continuation_and_separate_code_block(self):
        text = ("# Synthetic Results\n\nThe comparison gave\n    p = 1.27.\n"
                "\n    p = 3 in an example\n    CI [3, 1]\n\nVisible again: p = .02.\n")
        rows = screen(text, "Synthetic Results")["observations"]
        self.assertEqual([(r["line"], r["column"], r["text"], r["issue"]) for r in rows],
                         [(4, 5, "p = 1.27", "check_probability_bound"), (9, 16, "p = .02", None)])

    def test_locate_scope_and_keep_valid_exceptions(self):
        text = "# Methods\np = 3\n# Results\np < .001 and p = 1.\n90% CI [−.4, −.1].\n`p = 2`\n~~~\np = 9\n~~~\np = 1.2\n"
        result = screen(text, "Results")
        self.assertEqual([(r["line"], r["issue"]) for r in result["observations"]],
                         [(4, None), (4, None), (5, None), (10, "check_probability_bound")])
        self.assertEqual(result["reanalysis"], "not_run")

    def test_chinese_and_reversed_bounds(self):
        result = screen("结果为 p值＜0，置信区间【0.20，−.10】。\np = 0.000, p ≥ 0, p = 1e-5.")
        self.assertEqual(result["issues"], 3)
        self.assertIn("check_rounding_or_reporting_precision", [r["issue"] for r in result["observations"]])
        self.assertIn("check_interval_endpoint_order", [r["issue"] for r in result["observations"]])

    def test_unreported_or_unrecognized_returns_empty(self):
        self.assertEqual(screen("No interval is reported.")["observations"], [])

    def test_literal_worksheet_in_results_is_not_a_reported_statistic(self):
        text = "# Results\n\n<pre>\np = 7\n</pre>\n\nThe actual contrast had p = .04.\n"
        rows = screen(text, "Results")["observations"]
        self.assertEqual([(r["line"], r["text"], r["issue"]) for r in rows], [(7, "p = .04", None)])
        line = "<pre>p = 7</pre> The observed p = 1.2."
        rows = screen("# Results\n\n" + line, "Results")["observations"]
        self.assertEqual([(r["line"], r["column"], r["text"], r["issue"]) for r in rows],
                         [(3, line.index("p = 1.2") + 1, "p = 1.2", "check_probability_bound")])

    def test_markdown_emphasis_and_chinese_prose_preserve_raw_locations(self):
        text = ("# Methods\n*p* = 2\n# Results\n"
                "两组比较的p值＝1.20。 Another test: *p* = 1.20.\n"
                "The third test had _p_ < .01.\n"
                "`*p* = 4` and group = 5.\n")
        rows = screen(text, "Results")["observations"]
        self.assertEqual([(r["line"], r["text"], r["issue"]) for r in rows],
                         [(4, "p值＝1.20", "check_probability_bound"),
                          (4, "*p* = 1.20", "check_probability_bound"),
                          (5, "_p_ < .01", None)])
        for row in rows:
            line = text.splitlines()[row["line"] - 1]
            self.assertEqual(row["column"], line.index(row["text"]) + 1)

    def test_inline_math_symbol_and_complete_formula(self):
        text = ("# Synthetic results\n$p$ = 1.20, $p$ = .020 and $p = .02$.\n"
                "No test was reported. The literal example was `$p$ = 3`.\n")
        result = screen(text, "Synthetic results")
        self.assertEqual([(r["line"], r["column"], r["text"], r["issue"])
                          for r in result["observations"]],
                         [(2, 1, "$p$ = 1.20", "check_probability_bound"),
                          (2, 13, "$p$ = .020", None), (2, 29, "p = .02", None)])

    def test_scientific_and_percentage_reports_use_the_entire_value(self):
        examples = [
            ("p = 4 × 10⁻³", None), ("p = 4 × 10^-3", None),
            (r"p = 4 \times 10^{-3}", None), ("p = 4E−3", None),
            ("p = 4 × 10¹", "check_probability_bound"),
            ("p = 4.2%", None), ("p值＜100 ％", None),
            ("p = 120%", "check_probability_bound"), ("p > 100%", "check_probability_bound"),
            ("p = 0%", "check_rounding_or_reporting_precision"),
        ]
        for expression, issue in examples:
            with self.subTest(expression=expression):
                rows = screen("Synthetic result: " + expression + ".")["observations"]
                self.assertEqual([(row["text"], row["column"], row["issue"]) for row in rows],
                                 [(expression, 19, issue)])

    def test_unsupported_numeric_suffix_never_reports_a_partial_coefficient(self):
        for expression in ("4 × 10⁻", "4 x 10^", "4.2e-", "4 / 100", "4.2.1"):
            with self.subTest(expression=expression):
                self.assertEqual(screen("p = " + expression)["observations"], [])

    def test_tex_inequalities_and_percentages_retain_the_printed_unit(self):
        for expression, issue in [
            (r"p = 4.2\%", None), (r"p = 4.2\,\%", None),
            (r"p > 100\%", "check_probability_bound"), (r"p = 120\%", "check_probability_bound"),
            (r"p \leq .05", None), (r"p \ge 1.20", "check_probability_bound"),
            (r"p \le 0", None), (r"p \geq 1", None),
        ]:
            with self.subTest(expression=expression):
                rows = screen("# Results\nReported $" + expression + "$.", "Results")["observations"]
                self.assertEqual([(r["line"], r["column"], r["text"], r["issue"]) for r in rows],
                                 [(2, 11, expression, issue)])
        self.assertEqual(screen(r"$p \left( .05 \right)$ and $p \geometric .05$.")["observations"], [])

    def test_decimal_comma_probability_retains_value_and_raw_location(self):
        for expression, issue in [("p = 0,032", None), ("p = 1,20", "check_probability_bound"),
                                  ("p < ,05", None), ("p = 4,2 × 10⁻³", None), ("p = 3,2%", None),
                                  ("p = 0,000", "check_rounding_or_reporting_precision")]:
            with self.subTest(expression=expression):
                result = screen("Synthetic: " + expression + ", with 12 observations.")
                self.assertEqual([(r["text"], r["column"], r["issue"]) for r in result["observations"]],
                                 [(expression, 12, issue)])
        self.assertEqual(screen("p = 0,01,02 and p = 0,03.4")["observations"], [])
        self.assertEqual([r["text"] for r in screen("p = 1, 12 observations; CI [0,1]")["observations"]],
                         ["p = 1", "CI [0,1]"])

    def test_interval_decimal_comma_with_semicolon_preserves_endpoints_and_location(self):
        for expression, issue in [
            ("CI [0,7; 0,2]", "check_interval_endpoint_order"),
            ("置信区间【−,25；-,10】", None),
            ("confidence interval (1,2E−2; ,9e-2)", "check_interval_endpoint_order"),
            ("CI [0.1; 0.2]", None), ("CI [0,1]", None), ("CI [−.1，-0.2]", "check_interval_endpoint_order"),
        ]:
            with self.subTest(expression=expression):
                rows = screen("# Synthetic\nResult: " + expression + ".")["observations"]
                self.assertEqual([(r["text"], r["line"], r["column"], r["issue"]) for r in rows],
                                 [(expression, 2, 9, issue)])

    def test_ambiguous_or_malformed_interval_is_not_reported(self):
        for expression in ("CI [0,7,0,2]", "CI [0,7, 1]", "CI [0,7; 1,2,3]", "CI [1,2e-; ,2]"):
            with self.subTest(expression=expression):
                self.assertEqual(screen(expression)["observations"], [])

    def test_english_narrative_intervals(self):
        for expression, issue in [
            ("confidence interval was [0.41, 0.29]", "check_interval_endpoint_order"),
            ("confidence interval is [0.29, 0.41]", None),
            ("CI was [−0,6; −0,2]", None),
            ("CI is [−0,2; −0,6]", "check_interval_endpoint_order"),
        ]:
            with self.subTest(expression=expression):
                rows = screen("# Synthetic\nThe " + expression + ".")["observations"]
                self.assertEqual([(r["text"], r["line"], r["column"], r["issue"]) for r in rows],
                                 [(expression, 2, 5, issue)])
        for sentence in ("The CI was unavailable [3, 1].", "The confidence interval wasp [3, 1].",
                         "The overconfidence interval is [3, 1].", "The estimate was [3, 1]."):
            with self.subTest(sentence=sentence):
                self.assertEqual(screen(sentence)["observations"], [])

    def test_chinese_narrative_intervals(self):
        for expression, issue in [
            ("置信区间为【0.48，0.12】", "check_interval_endpoint_order"),
            ("置信区间为【0.12，0.48】", None),
            ("信賴區間為（−0,12；−0,48）", "check_interval_endpoint_order"),
            ("置信區間是 [0.12, 0.48]", None),
            ("信赖区间是【0.12，0.48】", None),
        ]:
            with self.subTest(expression=expression):
                rows = screen("# 合成结果\n差值的95%" + expression + "。", "合成结果")["observations"]
                self.assertEqual([(r["text"], r["line"], r["column"], r["issue"]) for r in rows],
                                 [(expression, 2, 7, issue)])
        for phrase in ("置信区间不是", "信賴區間並非", "置信区间为例时可写", "差值为"):
            with self.subTest(phrase=phrase):
                self.assertEqual(screen(phrase + "【0.48，0.12】。")["observations"], [])
