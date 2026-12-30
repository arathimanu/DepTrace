import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import requests

os.environ.setdefault("NEO4J_URI", "bolt://127.0.0.1:7687")
os.environ.setdefault("NEO4J_USERNAME", "test-user")
os.environ.setdefault("NEO4J_PASSWORD", "test-password")

from fastapi.testclient import TestClient

from app import main
from app.services import dependency_resolver, graph_service, vulnerability_scanner


class FakeRecord(dict):
    def data(self):
        return dict(self)


class FakeResult(list):
    def consume(self):
        return None


class FakeSession:
    def __init__(self, responses=None):
        self.responses = list(responses or [])
        self.queries = []
        self.last_transaction = None

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def run(self, query, **_parameters):
        self.queries.append(query)
        response = self.responses.pop(0) if self.responses else []
        return FakeResult(FakeRecord(row) for row in response)

    def execute_write(self, callback, *args):
        transaction = FakeTransaction()
        self.last_transaction = transaction
        callback(transaction, *args)
        return transaction


class FakeTransaction:
    def __init__(self):
        self.queries = []

    def run(self, query, **_parameters):
        self.queries.append(query)
        return FakeResult()


class BackendReliabilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(main.app)

    @classmethod
    def tearDownClass(cls):
        cls.client.close()

    def upload(self, content, filename="requirements.txt"):
        return self.client.post("/scan", files={"file": (filename, content)})

    def test_upload_rejects_empty_comment_only_invalid_utf8_and_bad_requirements(self):
        self.assertEqual(self.upload(b"").status_code, 400)
        self.assertEqual(self.upload(b"# comment only\n").status_code, 400)
        invalid_utf8 = self.upload(b"requests==2.32.3\n\xff")
        self.assertEqual(invalid_utf8.status_code, 400)
        self.assertIn("UTF-8", invalid_utf8.json()["detail"])
        invalid_requirement = self.upload(b"requests !!!\n")
        self.assertEqual(invalid_requirement.status_code, 400)
        self.assertIn("Invalid requirement", invalid_requirement.json()["detail"])

    def test_upload_rejects_pip_options_direct_urls_and_wrong_file_type(self):
        self.assertEqual(self.upload(b"--index-url https://example.invalid/simple\n").status_code, 400)
        self.assertEqual(self.upload(b"demo @ https://example.invalid/demo.whl\n").status_code, 400)
        self.assertEqual(self.upload(b"requests\n", "requirements.csv").status_code, 400)

    def test_upload_reads_only_one_byte_over_the_size_limit(self):
        response = self.upload(b"#" + b"x" * main.MAX_REQUIREMENTS_SIZE, "requirements.txt")
        self.assertEqual(response.status_code, 413)

    def test_failed_resolution_returns_safe_422_and_timeout_returns_504(self):
        with patch.object(main, "resolve_dependencies", side_effect=dependency_resolver.DependencyResolutionError("safe resolver message")):
            failed = self.upload(b"requests==2.32.3\n")
        self.assertEqual(failed.status_code, 422)
        self.assertEqual(failed.json()["detail"], "safe resolver message")

        with patch.object(main, "resolve_dependencies", side_effect=dependency_resolver.DependencyResolutionTimeout("resolver timed out")):
            timeout = self.upload(b"requests==2.32.3\n")
        self.assertEqual(timeout.status_code, 504)

    def test_pip_timeout_is_bounded_and_temporary_report_is_cleaned(self):
        with tempfile.TemporaryDirectory() as directory:
            requirements = Path(directory) / "requirements.txt"
            requirements.write_text("requests==2.32.3\n", encoding="utf-8")
            report_directory = []

            def timed_out(command, **kwargs):
                report_index = command.index("--report") + 1
                report_directory.append(Path(command[report_index]).parent)
                self.assertNotIn("shell", kwargs)
                self.assertEqual(kwargs["timeout"], dependency_resolver.RESOLUTION_TIMEOUT_SECONDS)
                raise subprocess.TimeoutExpired(command, kwargs["timeout"])

            with patch.object(dependency_resolver.subprocess, "run", side_effect=timed_out):
                with self.assertRaises(dependency_resolver.DependencyResolutionTimeout):
                    dependency_resolver.resolve_dependencies(requirements)
            self.assertTrue(report_directory)
            self.assertFalse(report_directory[0].exists())

    def test_pip_failure_does_not_return_raw_stderr(self):
        with tempfile.TemporaryDirectory() as directory:
            requirements = Path(directory) / "requirements.txt"
            requirements.write_text("requests==2.32.3\n", encoding="utf-8")
            result = subprocess.CompletedProcess(["pip"], 1, "", "credential=private-value")
            with patch.object(dependency_resolver.subprocess, "run", return_value=result):
                with self.assertRaises(dependency_resolver.DependencyResolutionError) as raised:
                    dependency_resolver.resolve_dependencies(requirements)
            self.assertNotIn("private-value", str(raised.exception))

    def test_save_scan_uses_one_managed_write_transaction(self):
        fake_session = FakeSession()
        with patch.object(graph_service.driver, "session", return_value=fake_session):
            resolution_id = graph_service.save_scan({
                "packages": [{"name": "requests", "version": "2.32.3", "direct": True}],
                "dependencies": [],
            }, project_name="reliability-test")
        self.assertTrue(resolution_id)
        self.assertEqual(len(fake_session.last_transaction.queries), 3)

    def test_neo4j_unavailable_health_is_reported_without_leaking_error(self):
        with patch.object(main.neo4j_driver, "verify_connectivity", side_effect=RuntimeError("private connection detail")):
            response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["neo4j_status"], "unavailable")
        self.assertNotIn("private connection detail", response.text)

    def test_neo4j_summary_failure_returns_safe_service_error(self):
        with patch.object(main, "get_dashboard_summary", side_effect=RuntimeError("private database detail")):
            response = self.client.get("/dashboard/summary")
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("private database detail", response.text)

    def test_missing_scan_and_ecosystem_package_return_404(self):
        with patch.object(main, "get_scan", side_effect=ValueError("Scan not found.")):
            self.assertEqual(self.client.get("/scans/missing-id").status_code, 404)
        with patch.object(main, "get_dependency_impact", side_effect=ValueError("Scan not found.")):
            self.assertEqual(self.client.get("/resolutions/missing-id/impact").status_code, 404)
        with patch.object(main, "get_reverse_dependants", side_effect=ValueError("Package not found.")):
            self.assertEqual(self.client.get("/ecosystem/packages/missing/dependants").status_code, 404)

    def test_invalid_api_parameters_return_422(self):
        self.assertEqual(self.client.get("/ecosystem/packages/popular?limit=0").status_code, 422)
        self.assertEqual(self.client.get("/ecosystem/packages/requests/dependants?max_depth=6").status_code, 422)

    def test_osv_retries_timeout_and_rejects_malformed_payload(self):
        with patch.object(vulnerability_scanner.requests, "post", side_effect=requests.Timeout("timeout")) as post:
            with patch.object(vulnerability_scanner.time, "sleep"):
                with self.assertRaises(requests.Timeout):
                    vulnerability_scanner.query_osv("requests", "2.32.3")
        self.assertEqual(post.call_count, vulnerability_scanner.OSV_MAX_ATTEMPTS)
        self.assertEqual(post.call_args.kwargs["timeout"], vulnerability_scanner.OSV_TIMEOUT_SECONDS)

        empty_response = type("Response", (), {
            "raise_for_status": lambda self: None,
            "json": lambda self: {},
        })()
        with patch.object(vulnerability_scanner.requests, "post", return_value=empty_response):
            self.assertEqual(vulnerability_scanner.query_osv("blinker", "1.9.0"), [])

        malformed_response = type("Response", (), {
            "raise_for_status": lambda self: None,
            "json": lambda self: {"vulns": "not-a-list"},
        })()
        with patch.object(vulnerability_scanner.requests, "post", return_value=malformed_response):
            with self.assertRaises(vulnerability_scanner.OSVResponseError):
                vulnerability_scanner.query_osv("requests", "2.32.3")

    def test_failed_osv_query_is_recorded_as_failed_not_clear(self):
        first = FakeSession([[{"name": "requests", "version": "2.32.3"}]])
        status_write = FakeSession()
        final = FakeSession([[
            {
                "name": "requests",
                "version": "2.32.3",
                "direct": True,
                "osv_query_status": "failed",
                "vulnerability_count": 0,
                "vulnerabilities": [],
            }
        ]])
        sessions = iter([first, status_write, final])
        with patch.object(vulnerability_scanner.driver, "session", side_effect=lambda: next(sessions)):
            with patch.object(vulnerability_scanner, "query_osv", side_effect=requests.Timeout("offline")):
                with patch.object(vulnerability_scanner.time, "sleep"):
                    summary = vulnerability_scanner.scan_resolution("resolution-id")
        self.assertEqual(summary["packages_scanned"], 0)
        self.assertEqual(summary["packages_failed"], ["requests"])
        self.assertIn("osv_query_status = \"failed\"", status_write.queries[0])


if __name__ == "__main__":
    unittest.main()
