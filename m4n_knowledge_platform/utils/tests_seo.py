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


class SocialMetaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        from wagtail.images import get_image_model
        from wagtail.images.tests.utils import get_test_image_file

        from m4n_knowledge_platform.utils.models import SocialMediaSettings

        Image = get_image_model()
        cls.default_image = Image.objects.create(title="Default", file=get_test_image_file(filename="default.png"))
        cls.own_image = Image.objects.create(title="Own", file=get_test_image_file(filename="own.png"))
        settings = SocialMediaSettings.load()
        settings.default_sharing_image = cls.default_image
        settings.default_sharing_text = "Default sharing text"
        settings.save()
        home = HomePage.objects.first()
        cls.plain = home.add_child(instance=HomePage(title="Plain page", slug="plain"))
        cls.shared = home.add_child(instance=HomePage(
            title="Shared page", slug="shared", social_image=cls.own_image, search_description="Search description",
        ))

    def test_falls_back_to_the_default_image_and_text(self):
        response = self.client.get("/plain/")
        self.assertContains(response, '<meta property="og:title" content="Plain page" />')
        self.assertContains(response, '<meta property="og:description" content="Default sharing text" />')
        self.assertContains(response, 'property="og:image" content="http://testserver/media/images/default')
        self.assertContains(response, '<meta name="twitter:card" content="summary_large_image" />')

    def test_uses_the_page_social_image_and_description(self):
        response = self.client.get("/shared/")
        self.assertContains(response, 'property="og:image" content="http://testserver/media/images/own')
        self.assertContains(response, '<meta property="og:description" content="Search description" />')
