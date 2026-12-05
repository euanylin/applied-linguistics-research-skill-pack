"""Replay the recorded paired comparison without re-scoring the model's prose."""
from collections import Counter
import json
import unittest

from run_method_review_pairs import CASES, ROOT, checksum, review_prompt


class PairedReviewEvidenceTests(unittest.TestCase):
    suite_path = CASES
    evidence_folder = ROOT / "tests/results/method-review-pairs"

    def setUp(self):
        folder = self.evidence_folder
        if not folder.exists():
            self.skipTest("Requires the local paired-review archive")
        self.record = json.loads((folder / "trials.json").read_bytes())
        scores = (folder / "blind-scores.json").read_bytes()
        self.assertEqual(checksum(scores), self.record["blind_scores_sha256"])
        self.scores = json.loads(scores)["reviews"]
        self.assertEqual(checksum(self.suite_path.read_bytes()), self.record["cases_sha256"])
        self.suite = json.loads(self.suite_path.read_bytes())
        self.cases = {case["id"]: case for case in self.suite["cases"]}

    def test_reports_pairs_and_totals_match_masked_scores(self):
        trials = self.record["trials"]
        self.assertCountEqual([row["label"] for row in trials], list(self.scores))
        totals = {arm: Counter() for arm in ("with_skill", "without_skill")}
        self.assertCountEqual([(r["case"], r["condition"]) for r in trials],
                              [(case, arm) for case in self.cases for arm in totals])
        for row in trials:
            score = self.scores[row["label"]]
            self.assertEqual(score["case"], row["case"])
            self.assertEqual(checksum(row["report"].encode()), row["report_sha256"])
            self.assertEqual(bool(row["rules"]), row["condition"] == "with_skill")
            counts = totals[row["condition"]]
            counts["trials"] += 1
            for kind in ("issues", "preserve"):
                flags = score[kind + "_met"]
                self.assertTrue(all(type(flag) is bool for flag in flags))
                self.assertEqual(len(flags), len(self.cases[row["case"]][kind]))
                counts[kind + "_total"] += len(flags)
                counts[kind + "_met"] += sum(flags)
            for kind in ("false_findings", "introduced_errors"):
                self.assertIsInstance(score[kind], list)
                counts[kind] += len(score[kind])
        self.assertEqual({arm: dict(c) for arm, c in totals.items()}, self.record["totals"])

    def test_prompts_match_the_original_trial(self):
        path = self.evidence_folder / "prompt-rules.json"
        original_rules = json.loads(path.read_bytes())
        for row in self.record["trials"]:
            with self.subTest(report=row["label"]):
                rules, prompt = review_prompt(original_rules.__getitem__, self.suite["request"],
                                              self.cases[row["case"]], row["condition"] == "with_skill")
                self.assertEqual(rules, row["rules"])
                self.assertEqual(checksum(prompt.encode()), row["prompt_sha256"])


class NewPairedReviewEvidenceTests(PairedReviewEvidenceTests):
    suite_path = ROOT / "tests/cases/new-paired-review.json"
    evidence_folder = ROOT / "tests/results/new-paired-review"

    def test_generation_key_matches_archived_reports_and_conditions(self):
        key_bytes = (self.evidence_folder / "condition-key.json").read_bytes()
        self.assertEqual(checksum(key_bytes), self.record["condition_key_sha256"])
        key = json.loads(key_bytes)
        generated = key.pop("reviews")
        for name, value in key.items():
            self.assertEqual(value, self.record[name])
        trials = self.record["trials"]
        self.assertCountEqual(generated.keys(), [row["label"] for row in trials])
        for row in trials:
            original = generated[row["label"]]
            self.assertEqual(original, {name: row[name] for name in original})
            self.assertEqual("with_skill" if original["rules"] else "without_skill", row["condition"])
            self.assertEqual(checksum(row["report"].encode()), original["report_sha256"])

    def test_design_receipt_and_ambiguity_sensitivity(self):
        design = (self.evidence_folder / "design-receipt.json").read_bytes()
        self.assertEqual(checksum(design), self.record["design_sha256"])
        frozen = json.loads(design)
        for key in ("cases_sha256", "archive_sha256"):
            self.assertEqual(frozen[key], self.record[key])
        self.assertEqual(frozen["model"], self.record["model_requested"])
        self.assertEqual(frozen["effort"], self.record["effort"])
        rules = json.loads((self.evidence_folder / "prompt-rules.json").read_bytes())
        self.assertEqual(frozen["rules_sha256"], {key: checksum(text.encode()) for key, text in rules.items()})
        for arm in self.record["totals"]:
            flags = [flag for row in self.record["trials"] if row["condition"] == arm
                     for i, flag in enumerate(self.scores[row["label"]]["preserve_met"])
                     if (row["case"], i) != ("N-ABSENCE", 0)]
            self.assertEqual((sum(flags), len(flags)), (5, 5))
