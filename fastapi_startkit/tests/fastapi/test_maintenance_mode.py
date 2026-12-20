import base64
import json
import tempfile
import time
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from cleo.testers.command_tester import CommandTester
from fastapi import FastAPI
from fastapi.testclient import TestClient

from fastapi_startkit.application import Application
from fastapi_startkit.container.container import Container
from fastapi_startkit.facades import Event
from fastapi_startkit.fastapi import (
    MAINTENANCE_BYPASS_COOKIE_NAME,
    DownCommand,
    FastAPIProvider,
    FileBasedMaintenanceMode,
    MaintenanceMode,
    MaintenanceModeBypassCookie,
    PreventRequestsDuringMaintenance,
    RequestHandled,
    UpCommand,
)
from fastapi_startkit.fastapi.middleware import REQUEST_ID_HEADER
from fastapi_startkit.support import Provider


class TestFileBasedMaintenanceMode(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.down_path = self.root / "storage" / "framework" / "down"
        self.store = FileBasedMaintenanceMode(self.down_path)

    def test_implements_maintenance_mode_protocol(self) -> None:
        self.assertIsInstance(self.store, MaintenanceMode)

    def test_inactive_by_default(self) -> None:
        self.assertFalse(self.store.active())
        self.assertEqual(self.store.data(), {})

    def test_activate_persists_payload_and_deactivate_removes_it(self) -> None:
        payload = {"status": 503, "secret": "token-123", "retry": 60}
        self.store.activate(payload)

        self.assertTrue(self.store.active())
        self.assertTrue(self.down_path.exists())
        self.assertEqual(self.store.data(), payload)

        self.store.deactivate()
        self.assertFalse(self.store.active())
        self.assertFalse(self.down_path.exists())
        self.assertEqual(self.store.data(), {})

        self.store.deactivate()
        self.assertFalse(self.store.active())

    def test_data_handles_corrupt_or_non_dict_json(self) -> None:
        self.down_path.parent.mkdir(parents=True, exist_ok=True)
        for content in ["{not valid json", "[]", '"just-a-string"']:
            with self.subTest(content=content):
                self.down_path.write_text(content, encoding="utf-8")
                self.assertEqual(self.store.data(), {})

    def test_data_handles_invalid_utf8_bytes(self) -> None:
        self.down_path.parent.mkdir(parents=True, exist_ok=True)
        self.down_path.write_bytes(b"\xff\xfe\x80\x81")

        self.assertTrue(self.store.active())
        self.assertEqual(self.store.data(), {})


class TestMaintenanceModeBypassCookie(unittest.TestCase):
    def test_create_and_verify_valid_cookie(self) -> None:
        now = 1_700_000_000
        cookie = MaintenanceModeBypassCookie.create("my-secret-token", ttl=3600, now=now)

        self.assertTrue(MaintenanceModeBypassCookie.is_valid(cookie, "my-secret-token", now=now))
        self.assertTrue(MaintenanceModeBypassCookie.is_valid(cookie, "my-secret-token", now=now + 3600))

    def test_rejects_wrong_secret(self) -> None:
        now = 1_700_000_000
        cookie = MaintenanceModeBypassCookie.create("my-secret-token", ttl=3600, now=now)

        self.assertFalse(MaintenanceModeBypassCookie.is_valid(cookie, "other-secret", now=now))

    def test_rejects_expired_cookie(self) -> None:
        now = 1_700_000_000
        cookie = MaintenanceModeBypassCookie.create("my-secret-token", ttl=3600, now=now)

        self.assertFalse(MaintenanceModeBypassCookie.is_valid(cookie, "my-secret-token", now=now + 3601))

    def test_rejects_tampered_and_malformed_cookies(self) -> None:
        now = 1_700_000_000
        valid = MaintenanceModeBypassCookie.create("my-secret-token", ttl=3600, now=now)
        decoded = json.loads(base64.urlsafe_b64decode(valid.encode("ascii")).decode("utf-8"))

        tampered_expiry = base64.urlsafe_b64encode(
            json.dumps({"expires_at": decoded["expires_at"] + 9999, "mac": decoded["mac"]}).encode("utf-8")
        ).decode("ascii")
        tampered_mac = base64.urlsafe_b64encode(
            json.dumps({"expires_at": decoded["expires_at"], "mac": "0" * 64}).encode("utf-8")
        ).decode("ascii")
        bool_expiry = base64.urlsafe_b64encode(
            json.dumps({"expires_at": True, "mac": decoded["mac"]}).encode("utf-8")
        ).decode("ascii")
        list_payload = base64.urlsafe_b64encode(b"[]").decode("ascii")

        cases = [
            ("empty", "", "my-secret-token"),
            ("empty_secret", valid, ""),
            ("invalid_base64", "!!!not-base64!!!", "my-secret-token"),
            ("non_json", base64.urlsafe_b64encode(b"not-json").decode("ascii"), "my-secret-token"),
            ("list_payload", list_payload, "my-secret-token"),
            ("bool_expiry", bool_expiry, "my-secret-token"),
            ("tampered_expiry", tampered_expiry, "my-secret-token"),
            ("tampered_mac", tampered_mac, "my-secret-token"),
        ]
        for label, cookie, secret in cases:
            with self.subTest(label=label):
                self.assertFalse(MaintenanceModeBypassCookie.is_valid(cookie, secret, now=now))


class TestDownAndUpCommands(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self._original_container_instance = Container._instance
        self.addCleanup(self._restore_container)
        self.app = Application(base_path=self.root, providers=[FastAPIProvider])
        self.maintenance: MaintenanceMode = self.app.make("maintenance")

    def _restore_container(self) -> None:
        Container._instance = self._original_container_instance

    def _run_down(self, args: str = "") -> CommandTester:
        cmd = DownCommand()
        cmd.set_container(self.app)
        tester = CommandTester(cmd)
        tester.execute(args, interactive=False)
        return tester

    def _run_up(self, args: str = "") -> CommandTester:
        cmd = UpCommand()
        cmd.set_container(self.app)
        tester = CommandTester(cmd)
        tester.execute(args, interactive=False)
        return tester

    def test_down_and_up_lifecycle(self) -> None:
        down = self._run_down()
        self.assertEqual(down.status_code, 0)
        self.assertIn("Application is now in maintenance mode.", down.io.fetch_output())
        self.assertTrue(self.maintenance.active())
        self.assertEqual(self.maintenance.data()["status"], 503)

        down_again = self._run_down("--status=500")
        self.assertEqual(down_again.status_code, 0)
        self.assertIn("Application is already down.", down_again.io.fetch_output())
        self.assertEqual(self.maintenance.data()["status"], 503)

        up = self._run_up()
        self.assertEqual(up.status_code, 0)
        self.assertIn("Application is now live.", up.io.fetch_output())
        self.assertFalse(self.maintenance.active())

        up_again = self._run_up()
        self.assertEqual(up_again.status_code, 0)
        self.assertIn("Application is not in maintenance mode.", up_again.io.fetch_output())

    def test_down_with_secret_and_options(self) -> None:
        view = self.root / "maintenance.html"
        view.write_text("<h1>Back Soon</h1>", encoding="utf-8")

        tester = self._run_down(
            '--secret="my-secret-token" --status=500 --retry=60 --refresh=15 '
            "--redirect=/maintenance --render=maintenance.html"
        )

        self.assertEqual(tester.status_code, 0)
        self.assertIn("my-secret-token", tester.io.fetch_output())
        data = self.maintenance.data()
        self.assertEqual(data["secret"], "my-secret-token")
        self.assertEqual(data["status"], 500)
        self.assertEqual(data["retry"], 60)
        self.assertEqual(data["refresh"], 15)
        self.assertEqual(data["redirect"], "/maintenance")
        self.assertEqual(data["template"], "<h1>Back Soon</h1>")

    def test_down_with_generated_secret(self) -> None:
        tester = self._run_down("--with-secret")

        self.assertEqual(tester.status_code, 0)
        secret = self.maintenance.data()["secret"]
        self.assertIsInstance(secret, str)
        self.assertTrue(len(secret) > 0)
        self.assertIn(secret, tester.io.fetch_output())

    def test_down_validates_invalid_options(self) -> None:
        cases = [
            ("--status=abc", "Invalid --status"),
            ("--status=999", "Invalid --status"),
            ("--retry=0", "Invalid --retry"),
            ("--refresh=-5", "Invalid --refresh"),
            ("--render=missing.html", "Maintenance view file not found"),
            ('--secret="/"', "Invalid --secret"),
            ('--secret="///"', "Invalid --secret"),
            ('--secret=""', "Invalid --secret"),
        ]
        for args, expected_error in cases:
            with self.subTest(args=args):
                tester = self._run_down(args)
                self.assertEqual(tester.status_code, 1)
                self.assertIn(expected_error, tester.io.fetch_error())
                self.assertFalse(self.maintenance.active())

    def test_commands_registered_on_application(self) -> None:
        self.assertEqual(self.app.run("down", '--secret="cli-secret"'), 0)
        self.assertTrue(self.maintenance.active())
        self.assertEqual(self.maintenance.data()["secret"], "cli-secret")

        self.assertEqual(self.app.run("up"), 0)
        self.assertFalse(self.maintenance.active())

    def test_commands_fallback_to_global_container_when_container_not_set(self) -> None:
        down_tester = CommandTester(DownCommand())
        down_tester.execute("", interactive=False)
        self.assertEqual(down_tester.status_code, 0)
        self.assertTrue(self.maintenance.active())

        up_tester = CommandTester(UpCommand())
        up_tester.execute("", interactive=False)
        self.assertEqual(up_tester.status_code, 0)
        self.assertFalse(self.maintenance.active())


class TestPreventRequestsDuringMaintenance(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self._original_container_instance = Container._instance
        self.addCleanup(self._restore_container)

        self.app = Application(base_path=self.root, providers=[FastAPIProvider])
        self.maintenance: MaintenanceMode = self.app.make("maintenance")

        @self.app.fastapi.get("/")
        def home():
            return {"status": "ok"}

        @self.app.fastapi.get("/dashboard")
        def dashboard():
            return {"page": "dashboard"}

        @self.app.fastapi.get("/health")
        def health():
            return {"healthy": True}

        self.client = TestClient(self.app.fastapi)

    def _restore_container(self) -> None:
        Container._instance = self._original_container_instance

    def test_requests_succeed_when_not_in_maintenance(self) -> None:
        response = self.client.get("/dashboard")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"page": "dashboard"})

    def test_returns_503_and_emits_request_handled_event_during_maintenance(self) -> None:
        seen = []
        Event.listen(RequestHandled, lambda e: seen.append(e))
        self.app.run("down")

        response = self.client.get("/dashboard")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"message": "Service Unavailable"})
        self.assertIn(REQUEST_ID_HEADER, response.headers)
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0].status_code, 503)

    def test_returns_configured_status_retry_and_refresh_headers(self) -> None:
        self.app.run("down", "--status=502 --retry=120 --refresh=30")

        response = self.client.get("/dashboard")

        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.headers.get("retry-after"), "120")
        self.assertEqual(response.headers.get("refresh"), "30")

    def test_renders_html_template_when_configured(self) -> None:
        view = self.root / "down.html"
        view.write_text("<html><body>Maintenance</body></html>", encoding="utf-8")
        self.app.run("down", f"--render={view} --retry=45")

        response = self.client.get("/dashboard")

        self.assertEqual(response.status_code, 503)
        self.assertIn("text/html", response.headers["content-type"])
        self.assertEqual(response.text, "<html><body>Maintenance</body></html>")
        self.assertEqual(response.headers.get("retry-after"), "45")

    def test_redirect_option_redirects_and_avoids_loop(self) -> None:
        self.app.run("down", "--redirect=/maintenance")

        redirected = self.client.get("/dashboard", follow_redirects=False)
        self.assertEqual(redirected.status_code, 302)
        self.assertEqual(redirected.headers["location"], "/maintenance")

        target = self.client.get("/maintenance", follow_redirects=False)
        self.assertEqual(target.status_code, 503)

    def test_redirect_option_supports_absolute_url(self) -> None:
        self.app.run("down", "--redirect=https://status.example.com")

        redirected = self.client.get("/dashboard", follow_redirects=False)
        self.assertEqual(redirected.status_code, 302)
        self.assertEqual(redirected.headers["location"], "https://status.example.com")

    def test_redirect_option_with_query_string_avoids_loop(self) -> None:
        self.app.run("down", '--redirect="/maintenance?reason=deploy"')

        redirected = self.client.get("/dashboard", follow_redirects=False)
        self.assertEqual(redirected.status_code, 302)
        self.assertEqual(redirected.headers["location"], "/maintenance?reason=deploy")

        target = self.client.get("/maintenance?reason=deploy", follow_redirects=False)
        self.assertEqual(target.status_code, 503)

    def test_slash_only_secret_payload_does_not_bypass_root(self) -> None:
        for secret in ["/", "///"]:
            with self.subTest(secret=secret):
                self.maintenance.activate({"status": 503, "secret": secret})
                client = TestClient(self.app.fastapi)
                response = client.get("/", follow_redirects=False)
                self.assertEqual(response.status_code, 503)
                self.assertNotIn(MAINTENANCE_BYPASS_COOKIE_NAME, response.cookies)

    def test_secret_url_with_trailing_slash_and_query_string_allows_bypass(self) -> None:
        self.app.run("down", '--secret="my-secret-token"')

        for path in ["/my-secret-token/", "/my-secret-token?foo=bar"]:
            with self.subTest(path=path):
                client = TestClient(self.app.fastapi)
                bypass = client.get(path, follow_redirects=False)
                self.assertEqual(bypass.status_code, 302)
                self.assertEqual(bypass.headers["location"], "/")
                self.assertIn(MAINTENANCE_BYPASS_COOKIE_NAME, bypass.cookies)

                allowed = client.get("/dashboard")
                self.assertEqual(allowed.status_code, 200)
                self.assertEqual(allowed.json(), {"page": "dashboard"})

    def test_secret_url_sets_signed_cookie_and_allows_bypass(self) -> None:
        self.app.run("down", '--secret="my-secret-token"')

        blocked = self.client.get("/dashboard")
        self.assertEqual(blocked.status_code, 503)

        bypass = self.client.get("/my-secret-token", follow_redirects=False)
        self.assertEqual(bypass.status_code, 302)
        self.assertEqual(bypass.headers["location"], "/")
        self.assertIn(MAINTENANCE_BYPASS_COOKIE_NAME, bypass.cookies)
        set_cookie_header = bypass.headers["set-cookie"].lower()
        self.assertIn("httponly", set_cookie_header)
        self.assertIn("samesite=lax", set_cookie_header)

        allowed = self.client.get("/dashboard")
        self.assertEqual(allowed.status_code, 200)
        self.assertEqual(allowed.json(), {"page": "dashboard"})

    def test_https_bypass_sets_secure_cookie(self) -> None:
        self.app.run("down", '--secret="my-secret-token"')
        https_client = TestClient(self.app.fastapi, base_url="https://testserver")

        bypass = https_client.get("/my-secret-token", follow_redirects=False)
        self.assertEqual(bypass.status_code, 302)
        self.assertIn("secure", bypass.headers["set-cookie"].lower())

    def test_invalid_tampered_or_expired_bypass_cookies_are_rejected(self) -> None:
        self.app.run("down", '--secret="my-secret-token"')

        wrong_secret_cookie = MaintenanceModeBypassCookie.create("wrong-secret")
        expired_cookie = MaintenanceModeBypassCookie.create(
            "my-secret-token",
            ttl=10,
            now=int(time.time()) - 100,
        )

        cases = [
            ("garbage", "not-a-valid-cookie"),
            ("wrong_secret", wrong_secret_cookie),
            ("expired", expired_cookie),
        ]
        for label, cookie_value in cases:
            with self.subTest(label=label):
                client = TestClient(self.app.fastapi)
                client.cookies.set(MAINTENANCE_BYPASS_COOKIE_NAME, cookie_value)
                response = client.get("/dashboard")
                self.assertEqual(response.status_code, 503)

    def test_normal_operation_resumes_after_up(self) -> None:
        self.app.run("down", '--secret="my-secret-token"')
        self.assertEqual(self.client.get("/dashboard").status_code, 503)

        self.app.run("up")
        response = self.client.get("/dashboard")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"page": "dashboard"})

    def test_except_paths_bypass_maintenance(self) -> None:
        api = FastAPI()

        @api.get("/health")
        def health():
            return {"healthy": True}

        @api.get("/status/check")
        def status_check():
            return {"status": "green"}

        @api.get("/dashboard")
        def dashboard():
            return {"page": "dashboard"}

        api.add_middleware(
            PreventRequestsDuringMaintenance,
            except_paths=("/health", "status/*"),
        )
        self.app.run("down")
        client = TestClient(api)

        self.assertEqual(client.get("/health").status_code, 200)
        self.assertEqual(client.get("/status/check").status_code, 200)
        self.assertEqual(client.get("/Health").status_code, 503)
        self.assertEqual(client.get("/dashboard").status_code, 503)

    def test_empty_payload_passes_through(self) -> None:
        down_file = Path(self.app.storage_path("framework/down"))
        down_file.parent.mkdir(parents=True, exist_ok=True)
        down_file.write_text("{}", encoding="utf-8")

        response = self.client.get("/dashboard")
        self.assertEqual(response.status_code, 200)

    def test_non_http_scope_passes_through(self) -> None:
        received_scopes = []

        async def inner_app(scope, receive, send):
            received_scopes.append(scope["type"])

        middleware = PreventRequestsDuringMaintenance(inner_app, maintenance=self.maintenance)
        self.app.run("down")

        import asyncio

        asyncio.run(middleware({"type": "lifespan"}, mock.AsyncMock(), mock.AsyncMock()))
        self.assertEqual(received_scopes, ["lifespan"])


class InMemoryMaintenanceMode:
    def __init__(self) -> None:
        self._payload: dict[str, Any] | None = None

    def activate(self, payload: dict[str, Any]) -> None:
        self._payload = dict(payload)

    def deactivate(self) -> None:
        self._payload = None

    def active(self) -> bool:
        return self._payload is not None

    def data(self) -> dict[str, Any]:
        return dict(self._payload) if self._payload is not None else {}


class TestFastAPIProviderMaintenanceBoot(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self._original_container_instance = Container._instance
        self.addCleanup(self._restore_container)

    def _restore_container(self) -> None:
        Container._instance = self._original_container_instance

    def test_boots_cleanly_when_subclass_overrides_register_without_maintenance_binding(self) -> None:
        class CustomFastAPIProvider(FastAPIProvider):
            def register(self) -> None:
                self.app._fastapi = FastAPI(title="Custom App")

            def boot(self) -> None:
                super().boot()

        app = Application(base_path=self.root, providers=[CustomFastAPIProvider])
        self.assertFalse(app.has("maintenance"))

        @app.fastapi.get("/ping")
        def ping():
            return {"ok": True}

        client = TestClient(app.fastapi)
        self.assertEqual(client.get("/ping").status_code, 200)

        self.assertEqual(app.run("down"), 0)
        self.assertEqual(client.get("/ping").status_code, 503)

        self.assertEqual(app.run("up"), 0)
        self.assertEqual(client.get("/ping").status_code, 200)

    def test_boots_with_custom_bound_maintenance_implementation(self) -> None:
        custom_maintenance = InMemoryMaintenanceMode()

        class CustomMaintenanceProvider(Provider):
            def register(self) -> None:
                self.app.bind("maintenance", custom_maintenance)

        app = Application(
            base_path=self.root,
            providers=[CustomMaintenanceProvider, FastAPIProvider],
        )
        self.assertIs(app.make("maintenance"), custom_maintenance)

        @app.fastapi.get("/ping")
        def ping():
            return {"ok": True}

        client = TestClient(app.fastapi)
        self.assertEqual(client.get("/ping").status_code, 200)

        custom_maintenance.activate({"status": 503})
        self.assertEqual(client.get("/ping").status_code, 503)

        custom_maintenance.deactivate()
        self.assertEqual(client.get("/ping").status_code, 200)
