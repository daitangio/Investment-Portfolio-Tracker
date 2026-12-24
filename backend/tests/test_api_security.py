import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.routing import iter_route_contexts
from fastapi.testclient import TestClient

from database import get_db
from main import app

PUBLIC = {
    ("GET", "/"),
    ("GET", "/health"),
    ("GET", "/openapi.json"),
    ("GET", "/docs"),
    ("GET", "/docs/oauth2-redirect"),
    ("GET", "/redoc"),
    ("POST", "/api/v1/auth/register"),
    ("POST", "/api/v1/auth/login"),
    ("GET", "/api/v1/tax/jurisdictions"),
}


def _all_routes() -> set[tuple[str, str]]:
    return {
        (method, route.path)
        for route in iter_route_contexts(app.routes)
        for method in (route.methods or ())
        if method != "HEAD"
    }


class AuthenticationSweepTests(unittest.TestCase):
    def setUp(self):
        self.db_opened = False

        async def no_db():
            self.db_opened = True
            yield None

        app.dependency_overrides[get_db] = no_db
        self.addCleanup(app.dependency_overrides.clear)
        # Not used as a context manager, so startup (and the database) is skipped
        self.client = TestClient(app, raise_server_exceptions=False)

    def test_every_non_public_route_rejects_anonymous_requests(self):
        open_routes = []
        for method, path in sorted(_all_routes() - PUBLIC):
            url = re.sub(r"{[^}]+}", "00000000-0000-0000-0000-000000000000", path)
            if self.client.request(method, url).status_code != 401:
                open_routes.append(f"{method} {path}")
        self.assertEqual(open_routes, [], "Routes reachable without a token")
        self.assertFalse(self.db_opened, "The database was opened for an anonymous request")

    def test_public_list_has_no_stale_entries(self):
        self.assertEqual(PUBLIC - _all_routes(), set())

    def test_health_check_is_public(self):
        self.assertEqual(self.client.get("/health").status_code, 200)


if __name__ == "__main__":
    unittest.main()
