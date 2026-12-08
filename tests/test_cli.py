import io
import json
import logging
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from contextlib import redirect_stderr, redirect_stdout

sys.path.insert(
    0,
    str(Path(__file__).resolve().parent.parent / "src"),
)

import config
from cli import build_parser, run_crawl, run_extract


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
    def run_cli_crawl(self, extra_args=None):
        args = self.parser.parse_args([
            "crawl",
            "--camis", "test_001",
            "--name", "Test Restaurant",
            "--url", "https://example.com",
            "--run-id", "test_run",
            *(extra_args or []),
        ])

        output = io.StringIO()

        with mock.patch("cli.initialize_database"):
            with mock.patch("cli.upsert_restaurants"):
                with mock.patch(
                    "cli.crawl_batch",
                    return_value=[],
                ) as crawler:
                    with redirect_stdout(output):
                        run_crawl(args, self.parser)

        return output.getvalue(), crawler
    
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

    def test_crawl_forwards_worker_count(self):
        _, crawler = self.run_cli_crawl([
            "--workers", "8",
        ])

        crawler.assert_called_once()

        self.assertEqual(
            crawler.call_args.kwargs["workers"],
            8,
        )

    def test_crawl_uses_isolated_browser(self):
        with mock.patch(
            "cli.crawl_site_isolated"
        ) as isolated_crawler:

            _, crawler = self.run_cli_crawl([
                "--render", "auto",
            ])

            crawler.assert_called_once()

            crawl_fn = crawler.call_args.kwargs["crawl_fn"]

            self.assertIs(
                crawl_fn.func,
                isolated_crawler,
            )

            self.assertEqual(
                crawl_fn.keywords["mode"],
                "auto",
            )
        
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
        self.assertIn("no_website: 1", output)
        self.assertNotIn("0 matches", output)

    def test_terminal_output_is_short_and_log_has_the_detail(self):
        output, _ = self.run_cli_extraction(self.make_result())

        self.assertIn("Finished: 1 extracted", output)
        self.assertNotIn("Restaurant-wide results", output)

        log = self.root / "data" / "processed" / "test_run" / "extract_log.txt"
        self.assertIn("Restaurant-wide results", log.read_text(encoding="utf-8"))
        self.assertIn(str(log), output)

    def test_verbose_prints_the_full_report(self):
        args = self.parser.parse_args([
            "extract", "--camis", "test_001", "--run-id", "test_run", "--verbose",
        ])
        output = io.StringIO()

        with mock.patch("cli.initialize_database"):
            with mock.patch("cli.extract_with_persistence", return_value=self.make_result()):
                with redirect_stdout(output):
                    run_extract(args)

        self.assertIn("Restaurant-wide results", output.getvalue())

    def run_extraction_logging(self, messages):
        """Run extract where reading a file raises library warnings."""
        args = self.parser.parse_args([
            "extract", "--camis", "test_001", "--run-id", "test_run",
        ])
        result = self.make_result()

        def noisy(*_args, **_kwargs):
            for message in messages:
                logging.getLogger("pypdf").warning(message)
            return result

        out, err = io.StringIO(), io.StringIO()
        with mock.patch("cli.initialize_database"):
            with mock.patch("cli.extract_with_persistence", side_effect=noisy):
                with redirect_stdout(out), redirect_stderr(err):
                    run_extract(args)
        return out.getvalue(), err.getvalue()

    def test_library_warnings_go_to_a_file_not_the_terminal(self):
        output, errors = self.run_extraction_logging([
            "Ignoring wrong pointing object 5 0 (offset 0)",
            "Some characters could not be decoded",
        ])

        self.assertNotIn("Ignoring wrong pointing object", output + errors)
        self.assertIn("2 warning(s)", output)

        path = self.root / "data" / "processed" / "test_run" / "extract_warnings.txt"
        text = path.read_text(encoding="utf-8")
        self.assertIn("[test_001] pypdf: Ignoring wrong pointing object", text)
        self.assertIn("Some characters could not be decoded", text)
        self.assertIn(str(path), output)

    def test_no_warnings_means_no_file_and_no_mention(self):
        output, errors = self.run_extraction_logging([])

        self.assertNotIn("warning(s)", output)
        self.assertEqual(errors, "")
        path = self.root / "data" / "processed" / "test_run" / "extract_warnings.txt"
        self.assertFalse(path.exists())

    def test_an_old_warnings_file_is_cleared_when_the_new_run_has_none(self):
        path = self.root / "data" / "processed" / "test_run" / "extract_warnings.txt"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("[old] pypdf: from an earlier run\n", encoding="utf-8")

        output, _ = self.run_extraction_logging([])

        self.assertNotIn("warning(s)", output)
        self.assertFalse(path.exists())

    def test_warnings_capture_is_removed_after_the_run(self):
        before = list(logging.getLogger().handlers)
        self.run_extraction_logging(["something odd"])

        self.assertEqual(logging.getLogger().handlers, before)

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