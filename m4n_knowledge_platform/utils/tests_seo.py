from django.test import TestCase, override_settings
from wagtail.models import Site

from m4n_knowledge_platform.home.models import HomePage


class RobotsTxtTests(TestCase):
    @override_settings(ROBOTS_ALLOW_INDEXING=True)
    def test_production_lists_the_sitemap(self):
        response = self.client.get("/robots.txt", HTTP_HOST="more4nature.eu")
        self.assertEqual(response["Content-Type"], "text/plain")
        self.assertContains(response, "Disallow: /admin/")
        self.assertContains(response, "Sitemap: http://more4nature.eu/sitemap.xml")
        self.assertNotContains(response, "Disallow: /\n")

    @override_settings(ROBOTS_ALLOW_INDEXING=False)
    def test_other_environments_are_not_indexed(self):
        response = self.client.get("/robots.txt")
        self.assertEqual(response.content.decode(), "User-agent: *\nDisallow: /\n")


class SitemapTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        site = Site.objects.get(is_default_site=True)
        site.hostname = "more4nature.eu"
        site.port = 443
        site.save()
        home = HomePage.objects.first()
        cls.listed = home.add_child(instance=HomePage(title="Listed page", slug="listed"))
        cls.hidden = home.add_child(instance=HomePage(title="Hidden page", slug="hidden", appear_in_search_results=False))

    def test_lists_pages_with_the_site_hostname(self):
        response = self.client.get("/sitemap.xml", HTTP_HOST="more4nature.eu")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "<loc>https://more4nature.eu/listed/</loc>")

    def test_leaves_out_pages_not_in_search_results(self):
        response = self.client.get("/sitemap.xml", HTTP_HOST="more4nature.eu")
        self.assertNotContains(response, "/hidden/")
