from django.test import TestCase, override_settings


@override_settings(CANONICAL_HOST="more4nature.eu", REDIRECT_HOSTS=["knowledge.more4nature.eu"])
class CanonicalHostRedirectTests(TestCase):
    def test_redirects_old_host_keeping_path_and_query(self):
        response = self.client.get("/glossary/?query=data", HTTP_HOST="knowledge.more4nature.eu")
        self.assertEqual(response.status_code, 301)
        self.assertEqual(response["Location"], "https://more4nature.eu/glossary/?query=data")

    def test_redirects_the_admin_too(self):
        response = self.client.get("/admin/", HTTP_HOST="knowledge.more4nature.eu")
        self.assertEqual(response["Location"], "https://more4nature.eu/admin/")

    def test_leaves_other_hosts_alone(self):
        response = self.client.get("/", HTTP_HOST="more4nature.eu")
        self.assertNotEqual(response.status_code, 301)

    @override_settings(CANONICAL_HOST="")
    def test_does_nothing_without_canonical_host(self):
        response = self.client.get("/", HTTP_HOST="knowledge.more4nature.eu")
        self.assertNotEqual(response.status_code, 301)
