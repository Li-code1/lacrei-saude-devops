from django.test import SimpleTestCase, override_settings


class HealthEndpointTests(SimpleTestCase):
    def test_health_returns_ok_json(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertIn("application/json", response["Content-Type"])
        self.assertEqual(response.json()["status"], "ok")

    def test_health_accepts_trailing_slash(self):
        self.assertEqual(self.client.get("/health/").status_code, 200)

    def test_head_is_allowed(self):
        self.assertEqual(self.client.head("/health").status_code, 200)

    @override_settings(APP_VERSION="abc123")
    def test_health_exposes_running_version(self):
        self.assertEqual(self.client.get("/health").json()["version"], "abc123")

    def test_write_methods_return_405(self):
        for method in ("post", "put", "patch", "delete"):
            with self.subTest(method=method):
                response = getattr(self.client, method)("/health")
                self.assertEqual(response.status_code, 405)


class ErrorAndSecurityTests(SimpleTestCase):
    def test_unknown_route_returns_json_404(self):
        response = self.client.get("/nao-existe")
        self.assertEqual(response.status_code, 404)
        self.assertIn("application/json", response["Content-Type"])
        self.assertIn("detail", response.json())

    def test_security_headers_are_present(self):
        response = self.client.get("/health")
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertEqual(response["X-Frame-Options"], "DENY")
        self.assertEqual(response["Referrer-Policy"], "same-origin")

    def test_server_error_handler_returns_json_500(self):
        from apps.health.views import server_error

        request = self.client.request().wsgi_request
        response = server_error(request)
        self.assertEqual(response.status_code, 500)
        self.assertIn(b"detail", response.content)
