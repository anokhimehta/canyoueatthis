import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from contextlib import redirect_stdout

sys.path.insert(
    0,
    str(Path(__file__).resolve().parent.parent / "src"),
)

import config
from cli import build_parser, run_extract


class CLITests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

        self.root = Path(self.temp_dir.name)
        self.parser = build_parser()

        patcher = mock.patch.object(
            config, "PROJECT_ROOT", self.root
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def make_result(self, extraction_id="extraction_001"):
        return {
            "camis": "test_001",
            "crawl_id": "crawl_001",
            "extraction_id": extraction_id,
            "run_id": "test_run",
            "detector_version": "1.0",
            "status": "completed",
            "reason": None,
            "crawl_outcome": "ok",
            "menu_discovery_status": "menu_candidates_retrieved",
            "text_length": 100,
            "unique_text_length": 100,
            "signal_counts": {},
            "pages": [],
            "unique_page_count": 0,
            "duplicate_page_count": 0,
            "skipped_files": [],
        }

    def run_cli_extraction(self, result):
        args = self.parser.parse_args([
            "extract",
            "--camis", "test_001",
            "--run-id", "test_run",
        ])

        output = io.StringIO()

        with mock.patch("cli.initialize_database"):
            with mock.patch(
                "cli.extract_with_persistence",
                return_value=result,
            ) as extractor:
                with redirect_stdout(output):
                    run_extract(args)

        return output.getvalue(), extractor

    def test_default_run_id(self):
        args = self.parser.parse_args([
            "extract",
            "--camis", "test_001",
        ])

        self.assertEqual(args.run_id, config.RUN_ID)

    def test_custom_crawl_run_id(self):
        args = self.parser.parse_args([
            "crawl",
            "--table", "restaurants.csv",
            "--run-id", "custom_run",
        ])

        self.assertEqual(args.run_id, "custom_run")

    def test_extraction_uses_run_directories(self):
        result = self.make_result()

        _, extractor = self.run_cli_extraction(result)

        extractor.assert_called_once_with(
            "test_001",
            run_id="test_run",
            raw_dir=self.root / "data" / "raw" / "test_run",
            outcomes_dir=(
                self.root / "data" / "outcomes" / "test_run"
            ),
        )

    def test_extraction_preserves_json_history(self):
        first = self.make_result("extraction_001")
        second = self.make_result("extraction_002")

        self.run_cli_extraction(first)
        self.run_cli_extraction(second)

        folder = (
            self.root
            / "data"
            / "processed"
            / "test_run"
            / "crawl_001"
        )

        first_file = (
            folder / "extraction_001" / "test_001.json"
        )

        second_file = (
            folder / "extraction_002" / "test_001.json"
        )

        self.assertTrue(first_file.is_file())
        self.assertTrue(second_file.is_file())

        self.assertEqual(
            json.loads(first_file.read_text()),
            first,
        )

        self.assertEqual(
            json.loads(second_file.read_text()),
            second,
        )

    def test_extraction_skips_missing_crawl(self):
        output, _ = self.run_cli_extraction(None)

        self.assertIn("no completed crawl", output)
        self.assertIn("1 skipped", output)

        files = list(self.root.rglob("*.json"))

        self.assertEqual(files, [])

    def test_not_evaluated_is_reported_separately(self):
        result = self.make_result()

        result.update({
            "status": "not_evaluated",
            "reason": "no_website",
            "crawl_outcome": "no_website",
            "menu_discovery_status": "no_website",
            "text_length": 0,
            "unique_text_length": 0,
        })

        output, _ = self.run_cli_extraction(result)

        self.assertIn("1 not evaluated", output)
        self.assertIn("Reason: no_website", output)
        self.assertNotIn("0 matches", output)

    def test_summary_custom_run_id(self):
        args = self.parser.parse_args([
            "summary",
            "--run-id", "custom_run",
        ])

        self.assertEqual(args.run_id, "custom_run")

    def test_summary_reads_nested_outcomes(self):
        from render import render_summary

        outcomes_dir = self.root / "outcomes"

        for crawl_id in ("crawl_001", "crawl_002"):
            folder = outcomes_dir / crawl_id
            folder.mkdir(parents=True)

            record = {
                "render": {
                    "needed": True,
                    "used": True,
                    "helped": True,
                    "reasons": {},
                }
            }

            (folder / "test_001.json").write_text(
                json.dumps(record),
                encoding="utf-8",
            )

        result = render_summary(
            outcomes_dir=outcomes_dir
        )

        self.assertEqual(result["restaurants"], 2)
        self.assertEqual(result["needed_browser"], 2)
        self.assertEqual(result["browser_used"], 2)
        self.assertEqual(result["browser_helped"], 2)