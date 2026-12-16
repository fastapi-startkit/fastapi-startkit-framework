import sys
import unittest
import unittest.mock
import warnings

from fastapi import FastAPI
from fastapi.testclient import TestClient

from fastapi_startkit.application import Application
from fastapi_startkit.config import AppConfig
from fastapi_startkit.container.container import Container
from fastapi_startkit.fastapi.providers.fastapi_provider import FastAPIProvider
from fastapi_startkit.masoniteorm import DatabaseProvider
from fastapi_startkit.support import Provider


class RoutingProvider(Provider):
    def register(self):
        self.app.bind("routing", True)

    def boot(self):
        self.app.fastapi.get("/from-provider")(lambda: {"ok": True})


def make_fastapi() -> FastAPI:
    fastapi = FastAPI()
    fastapi.get("/")(lambda: {"message": "Hello World"})
    return fastapi


class ApplicationFastAPITest(unittest.TestCase):
    def setUp(self):
        self.original = Container._instance
        self.addCleanup(setattr, Container, "_instance", self.original)

    def test_constructor_binds_instance(self):
        fastapi = make_fastapi()
        application = Application[AppConfig](fastapi=fastapi)
        self.assertIs(application.fastapi, fastapi)
        self.assertIsNotNone(application._fastapi)

    def test_default_has_no_fastapi_until_accessed(self):
        application = Application()
        self.assertIsNone(application._fastapi)
        with self.assertWarns(DeprecationWarning):
            self.assertIsInstance(application.fastapi, FastAPI)

    def test_missing_fastapi_package_raises(self):
        application = Application()
        with unittest.mock.patch.dict(sys.modules, {"fastapi": None}):
            with self.assertRaisesRegex(RuntimeError, "FastAPI is not installed"):
                application.fastapi

    def test_provided_instance_does_not_warn(self):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            Application(fastapi=make_fastapi()).fastapi

    def test_existing_routes_preserved_and_provider_attaches(self):
        fastapi = make_fastapi()
        application = Application[AppConfig](fastapi=fastapi, providers=[RoutingProvider])
        client = TestClient(application.fastapi)
        self.assertEqual(client.get("/").json(), {"message": "Hello World"})
        self.assertEqual(client.get("/from-provider").json(), {"ok": True})
        self.assertIs(application.fastapi, fastapi)

    def test_fastapi_provider_reuses_passed_instance(self):
        fastapi = make_fastapi()
        application = Application(fastapi=fastapi, providers=[FastAPIProvider])
        self.assertIs(application.fastapi, fastapi)
        self.assertTrue(any(m.cls.__name__ == "RequestLifecycleMiddleware" for m in fastapi.user_middleware))

    def test_provider_tuple_with_config(self):
        application = Application[AppConfig](providers=[(RoutingProvider, {})])
        self.assertTrue(application.make("routing"))

    def test_database_provider_exported(self):
        self.assertTrue(issubclass(DatabaseProvider, Provider))

    def test_use_fastapi_is_deprecated_but_binds(self):
        application = Application()
        fastapi = make_fastapi()
        with self.assertWarns(DeprecationWarning):
            result = application.use_fastapi(fastapi)
        self.assertIs(result, application)
        self.assertIs(application.fastapi, fastapi)

    def test_fastapi_provider_does_not_warn(self):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            Application(providers=[FastAPIProvider])

    def test_base_path_backwards_compatible(self):
        application = Application("/tmp")
        self.assertEqual(str(application.base_path), "/tmp")


if __name__ == "__main__":
    unittest.main()
