import json
import re
import string
from typing import override
from bs4 import BeautifulSoup
from django.core.paginator import EmptyPage, PageNotAnInteger, Paginator
from django.conf import settings
from django import forms
from django.db import models
from django.db.models.functions import Coalesce, Lower, Trim
from django.db.models import Q
from django.http import Http404
from django.shortcuts import redirect
from django.template.defaultfilters import slugify
from django.utils.translation import gettext_lazy as _

from modelcluster.fields import ParentalKey, ParentalManyToManyField
from modelcluster.models import ClusterableModel
from modelcluster.contrib.taggit import ClusterTaggableManager
from taggit.models import TaggedItemBase
from wagtail.admin.panels import FieldPanel, FieldRowPanel, InlinePanel, MultiFieldPanel, TabbedInterface, ObjectList
from wagtail import blocks
from wagtail.fields import RichTextField, StreamField
from m4n_knowledge_platform.utils.blocks import CaptionedImageBlock, InternalLinkBlock, MissionItemBlock, PositionedImageBlock, ResourceLinkStreamBlock
from wagtail.snippets.blocks import SnippetChooserBlock
from m4n_knowledge_platform.utils.models import BasePage
from wagtail.fields import RichTextField
from wagtail.models import Orderable, Page, TranslatableMixin
from wagtail.search import index
from wagtail.rich_text import expand_db_html
from wagtail.snippets.models import register_snippet
from wagtailterms.models import Term
from wagtailgeowidget import geocoders
from wagtailgeowidget.helpers import geosgeometry_str_to_struct
from wagtailgeowidget.panels import GeoAddressPanel, LeafletPanel

from ..news.models import ArticlePage, NewsListingPage
from ..utils.models import ArticleTopic, AuthorSnippet, BreadcrumbFields, CaseContactSnippet, CaseScopeSnippet, LanguageSnippet, PolicySnippet, PolicyTypeSnippet, get_policy_contribution_levels

from m4n_knowledge_platform.utils.templatetags.util_tags import table_of_contents_array, format_heading_id

class KnowledgeArticleTag(TaggedItemBase):
    content_object = ParentalKey(
            'knowledgeplatform.KnowledgeArticlePage',
            on_delete=models.CASCADE, related_name='tagged_items'
    )

class KnowledgeCaseTag(TaggedItemBase):
    content_object = ParentalKey(
            'knowledgeplatform.KnowledgeHubCasePage',
            on_delete=models.CASCADE, related_name='tagged_items'
    )

class KnowledgeArticleAttachedResource(models.Model):
    title = models.CharField(max_length=255, blank=False, null=False)
    description = models.TextField(blank=True)
    url = models.URLField(blank=False, null=False)

    page = ParentalKey(
        'knowledgeplatform.KnowledgeArticlePage',
        on_delete=models.CASCADE,
        related_name='attached_resources'
    )

    panels = [
        FieldPanel("title"),
        FieldPanel("description"),
        FieldPanel("url"),
    ]

class KnowledgeCaseAttachedResource(models.Model):
    title = models.CharField(max_length=255, blank=False, null=False)
    description = models.TextField(blank=True)
    url = models.URLField(blank=False, null=False)

    page = ParentalKey(
        'knowledgeplatform.KnowledgeHubCasePage',
        on_delete=models.CASCADE,
        related_name='attached_resources'
    )

    panels = [
        FieldPanel("title"),
        FieldPanel("description"),
        FieldPanel("url"),
    ]

class KnowledgeCaseAttachedDataset(models.Model):
    title = models.CharField(max_length=255, blank=False, null=False)
    description = models.TextField(blank=True)
    url = models.URLField(blank=False, null=False)
    source = models.TextField(blank=True)

    page = ParentalKey(
        'knowledgeplatform.KnowledgeHubCasePage',
        on_delete=models.CASCADE,
        related_name='attached_datasets'
    )

    panels = [
        FieldPanel("title"),
        FieldPanel("description"),
        FieldPanel("url"),
        FieldPanel("source",
            heading="Source (API, report, dataset)"),
    ]

STAKEHOLDER_CHOICES = [
    ("authority", "Authority"),
    ("citizen-science-initiative", "Citizen Science Initiative"),
    ("undefined", "Undefined"),
]

class KnowledgeCaseStakeholder(models.Model):
    title = models.CharField(max_length=255, blank=False, null=False)
    description = models.TextField(blank=True)
    url = models.URLField(blank=True)
    stakeholder_type = models.CharField(
        max_length=255,
        choices=STAKEHOLDER_CHOICES,
        default="undefined"
    )

    page = ParentalKey(
        'knowledgeplatform.KnowledgeHubCasePage',
        on_delete=models.CASCADE,
        related_name='stakeholders'
    )

    panels = [
        FieldPanel("title"),
        FieldPanel("description"),
        FieldPanel("url"),
        FieldPanel("stakeholder_type",
            heading="Stakeholders"),
    ]

    def __str__(self):
        return self.title

    @property
    def stakeholder_type_label(self):
        """Display label for the type, empty when undefined so no pill is shown."""
        if self.stakeholder_type == "undefined":
            return ""
        return self.get_stakeholder_type_display()

@register_snippet
class KnowledgeArticleLicense(models.Model):
    title = models.CharField(blank=False, max_length=255)
    url = models.URLField(blank=False, null=False)
    slug = models.SlugField(blank=False, max_length=255)

    def __str__(self):
        return self.title

    class Meta:
        verbose_name = "license"
        verbose_name_plural = "licenses"


@register_snippet
class KnowledgeArticleFormat(TranslatableMixin, models.Model):
    title = models.CharField(blank=False, max_length=255)
    description = models.CharField(blank=False, max_length=225)
    slug = models.SlugField(blank=False, max_length=255)

    def __str__(self):
        return self.title

    class Meta(TranslatableMixin.Meta):
        verbose_name = "article format"
        verbose_name_plural = "article formats"


@register_snippet
class KnowledgeArticleCompliance(TranslatableMixin, models.Model):
    title = models.CharField(blank=False, max_length=255)
    description = models.CharField(blank=False, max_length=225)
    slug = models.SlugField(blank=False, max_length=255)

    def __str__(self):
        return self.title

    class Meta(TranslatableMixin.Meta):
        verbose_name = "compliance type"
        verbose_name_plural = "compliance types"


@register_snippet
class KnowledgeArticleCapacityModalitySnippet(TranslatableMixin, models.Model):
    title = models.CharField(blank=False, max_length=255)
    description = models.TextField(blank=False)
    slug = models.SlugField(blank=False, max_length=255)

    def __str__(self):
        return self.title

    class Meta(TranslatableMixin.Meta):
        verbose_name = "capacity modality"
        verbose_name_plural = "capacity modalities"


@register_snippet
class KnowledgeArticleCapacityTagSnippet(TranslatableMixin, models.Model):
    title = models.CharField(blank=False, max_length=255)
    description = models.TextField(blank=False)
    slug = models.SlugField(blank=False, max_length=255)

    def __str__(self):
        return self.title

    class Meta(TranslatableMixin.Meta):
        verbose_name = "capacity tag"
        verbose_name_plural = "capacity tags"


class KnowledgeArticleCapacityTag(Orderable):
    page = ParentalKey(
        'knowledgeplatform.KnowledgeArticlePage',
        on_delete=models.CASCADE,
        related_name='capacities',
    )
    capacity = models.ForeignKey(
        'knowledgeplatform.KnowledgeArticleCapacityTagSnippet',
        on_delete=models.PROTECT,
        related_name='article_links',
    )

    panels = [
        FieldPanel('capacity'),
    ]

    def __str__(self):
        return self.capacity.title

class Authorship(Orderable):
    page = ParentalKey(
        'knowledgeplatform.KnowledgeArticlePage',
        on_delete=models.CASCADE,
        related_name='authorships',
    )
    author = models.ForeignKey(
        'utils.AuthorSnippet',
        on_delete=models.CASCADE,
        related_name='authorships',
    )

    panels = [
        FieldPanel('author'),
    ]

    def __str__(self):
        return self.author.title

class CaseContact(Orderable):
    page = ParentalKey(
        'knowledgeplatform.KnowledgeHubCasePage',
        on_delete=models.CASCADE,
        related_name='contacts',
    )
    contact = models.ForeignKey(
        'utils.CaseContactSnippet',
        on_delete=models.CASCADE,
        related_name='contacts',
    )

    panels = [
        FieldPanel('contact'),
    ]

    def __str__(self):
        return self.contact.title

class CasePolicy(Orderable):
    page = ParentalKey(
        'knowledgeplatform.KnowledgeHubCasePage',
        on_delete=models.CASCADE,
        related_name='policies',
    )
    policy = models.ForeignKey(
        'utils.PolicySnippet',
        on_delete=models.CASCADE,
        related_name='policies',
    )

    panels = [
        FieldPanel('policy'),
    ]

    def __str__(self):
        return self.policy.title

class KnowledgeArticlePageResourceLanguage(Orderable):
    page = ParentalKey(
        'knowledgeplatform.KnowledgeArticlePage',
        on_delete=models.CASCADE,
        related_name='languages',
    )

    language = models.ForeignKey(
        'utils.LanguageSnippet',
        on_delete=models.PROTECT,
        related_name='resources',
    )

    url = models.URLField(blank=False, null=False)

    panels = [
        FieldPanel('language'),
        FieldPanel('url')
    ]

    def __str__(self):
        return self.language.name

class KnowledgeArticlePage(ArticlePage, ClusterableModel):

    template = "pages/knowledge_article_page.html"
    display_table_of_contents = models.BooleanField(default=True)
    display_body = models.BooleanField(default=True)

    parent_page_types = ["knowledgeplatform.KnowledgeHubListingPage"]
    tags = ClusterTaggableManager(through=KnowledgeArticleTag, blank=True)
    search_keywords = models.TextField(blank=True)

    article_format = models.ForeignKey(
        "knowledgeplatform.KnowledgeArticleFormat",
        blank=True,
        null=True,
        on_delete=models.deletion.PROTECT,
        related_name="pages",
    )

    article_license = models.ForeignKey(
        "knowledgeplatform.KnowledgeArticleLicense",
        blank=True,
        null=True,
        on_delete=models.deletion.PROTECT,
        related_name="pages",
    )

    compliance_type = models.ForeignKey(
        "knowledgeplatform.KnowledgeArticleCompliance",
        blank=True,
        null=True,
        on_delete=models.deletion.PROTECT,
        related_name="pages",
    )

    capacity_modality = models.ForeignKey(
        "knowledgeplatform.KnowledgeArticleCapacityModalitySnippet",
        blank=True,
        null=True,
        on_delete=models.deletion.PROTECT,
        related_name="pages",
    )

    capacity_application = RichTextField(
        blank=True, features=["bold", "italic", "link"]
    )

    capacity_limitation = RichTextField(
        blank=True, features=["bold", "italic", "link"]
    )

    capacity_support = RichTextField(
        blank=True, features=["bold", "italic", "link"]
    )

    external_resource = models.BooleanField(default=False)

    need_categories = ParentalManyToManyField(
        "needs_and_solutions_hub.NeedsAndSolutionsHubFilterPage",
        blank=True,
        related_name="articles",
        help_text="Needs this article is shown under in the needs and solutions hub",
    )

    content_panels = ArticlePage.content_panels[0:1] + ArticlePage.content_panels[2:3] + ArticlePage.content_panels[4:-1] + [
        InlinePanel("attached_resources"),
        InlinePanel("footnotes", label="Footnotes"),
        MultiFieldPanel(
            [
                InlinePanel(
                    "page_related_pages",
                    label="Pages",
                ),
            ],
            heading="Related pages",
        ),
    ]

    metadata_panels = [
        ArticlePage.content_panels[3],
        InlinePanel("authorships", label="Authors"),
        FieldPanel("article_format"),
        FieldPanel("article_license"),
        FieldPanel("compliance_type"),
        FieldPanel("need_categories", widget=forms.CheckboxSelectMultiple),
        FieldPanel("capacity_modality"),
        InlinePanel("capacities", label="Capacity tags"),
        FieldPanel("capacity_application"),
        FieldPanel("capacity_limitation"),
        FieldPanel("capacity_support"),
        InlinePanel("languages", label='Languages'),
        FieldPanel("external_resource",
            help_text="Is external resource?")
    ]

    promote_panels = ArticlePage.promote_panels + [
        FieldPanel('tags')
    ]

    settings_panels = ArticlePage.settings_panels + [
        FieldPanel("search_keywords"),
        MultiFieldPanel(
            [
                FieldPanel("display_table_of_contents"),
                FieldPanel("display_body"),
            ],
            heading="Display options",
        ),
    ]

    # This is where all the tabs are created
    edit_handler = TabbedInterface(
        [
            ObjectList(content_panels, heading='Content'),
            ObjectList(metadata_panels, heading="Metadata"),
            ObjectList(promote_panels, heading='Promote'),
            ObjectList(settings_panels, heading='Settings'),
        ]
    )

    search_fields = ArticlePage.search_fields + [
        index.SearchField("search_keywords"),
        index.SearchField("body"),
        index.SearchField("introduction"),
        index.SearchField("title"),
        index.SearchField("capacity_application"),
    ]

    def full_clean(self, *args, **kwargs):
        # We don't use the singular "author" association, but it's defined as non-null
        # on the superclass, so we default it to something sensible here.
        if not self.author_id:
                self.author = AuthorSnippet.objects.get_or_create(title="more4nature")[0]
        super().full_clean(*args, **kwargs)

    @property
    def external_url(self):
        """
        Link to an external resource, preferring the version in the page's language.
        Empty for regular articles.
        """
        if not self.external_resource:
            return ""

        resources = list(self.languages.all())
        for resource in resources:
            if resource.language.code == self.locale.language_code:
                return resource.url
        return resources[0].url if resources else ""

    def serve(self, request, *args, **kwargs):
        # External resources (eg. the needs and solutions hub resources) only exist for
        # metadata and their page is never shown. We should always redirect visitors to the resource
        if self.external_resource and not getattr(request, "is_preview", False):
            if url := self.external_url:
                return redirect(url)
            raise Http404
        return super().serve(request, *args, **kwargs)

    def get_sitemap_urls(self, request=None):
        if self.external_resource:
            return []
        return super().get_sitemap_urls(request)

    @property
    def table_of_contents(self):
        return table_of_contents_array(self.body)

    @property
    def page_authors(self):
        return Authorship.objects.filter(page_id=self.pk)

    @property
    def page_attached_resources(self):
        return KnowledgeArticleAttachedResource.objects.filter(page_id=self.pk)

    @property
    def live_need_categories(self):
        # Need categories are pages, kept in their admin (tree) order
        return self.need_categories.live().order_by("path")

    @property
    def has_real_translations(self):
        return (
            self.get_translations()
            .live()
            .filter(alias_of__isnull=True)
            .exists()
        )

    @property
    def topic_page(self):
        return (
            KnowledgeHubTopicPage.objects
            .live()
            .public()
            .filter(topic_id=self.topic.id)
            .filter(locale=self.locale)
        )

class FilterableListingMixin:

    def paginate_queryset(self, queryset, request):
        """Paginate the queryset."""
        page_number = request.GET.get("page", 1)
        paginator = Paginator(queryset, settings.DEFAULT_PER_PAGE)
        try:
            page = paginator.page(page_number)
        except PageNotAnInteger:
            page = paginator.page(1)
        except EmptyPage:
            page = paginator.page(paginator.num_pages)
        return (paginator, page, page.object_list, page.has_other_pages())

    def base_queryset(self):
        return KnowledgeArticlePage.objects.child_of(self)

    def filter_topic(self, request):
        return request.GET.get("topic")

    def filter_format(self, request):
        return request.GET.get("format")

    def filter_license(self, request):
        return request.GET.get("license")

    def filter_compliance_type(self, request):
        return request.GET.get("compliance_type")

    def filter_tag(self, request):
        return request.GET.getlist("tag")

    def filter_capacity_modality(self, request):
        return request.GET.get("capacity_modality")

    def filter_language(self, request):
        return request.GET.get("language")

    def filter_external_resource(self, request):
        value = request.GET.get("external_resource")
        return value if value in ("yes", "no") else None

    def filter_need_category(self, request):
        return request.GET.get("need_category")

    def search_query(self, request):
        return request.GET.get("query")

    def topic_filter_visible(self):
        return True

    def format_filter_visible(self):
        return True

    def licence_filter_visible(self):
        return True

    def compliance_type_filter_visible(self):
        return True

    def tag_filter_visible(self):
        return True

    def capacity_filters_visible(self):
        return False

    def need_category_filter_visible(self):
        return False

    def search_filter_visible(self):
        return False

    def apply_filters(self, queryset, topic=None, article_format=None, article_license=None, article_compliance_type=None, tags=None,
                      capacity_modality=None, language=None, external_resource=None, need_category=None):
        """
        Apply any combination of article filters to a queryset.
        """

        if topic:
            queryset = queryset.filter(topic__slug=topic)

        if article_format:
            queryset = queryset.filter(
                article_format__slug=article_format
            )

        if article_license:
            queryset = queryset.filter(
                article_license__slug=article_license
            )

        if article_compliance_type:
            queryset = queryset.filter(
                compliance_type__slug=article_compliance_type
            )

        if tags:
            #AND option (discarded)
            for tag in tags:
                queryset = queryset.filter(tags__slug=tag)

            # OR option
            #tag_query = Q()

            #for tag in tags:
            #    tag_query |= Q(tags__slug=tag)
            # queryset = queryset.filter(tag_query)

        if capacity_modality:
            queryset = queryset.filter(capacity_modality__slug=capacity_modality)

        if language:
            queryset = queryset.filter(languages__language__code=language)

        if external_resource:
            queryset = queryset.filter(external_resource=(external_resource == "yes"))

        if need_category:
            queryset = queryset.filter(need_categories__slug=need_category)

        return queryset.distinct()

    @property
    def preserve_order(self):
        return False

    def get_featured_article(self):
        """The featured article for the listing."""
        featured_article_id = getattr(self, "featured_article_id", None)
        if not featured_article_id:
            return None
        featured_article = (
            KnowledgeArticlePage.objects.live().public().filter(pk=featured_article_id).first()
        )
        return featured_article.localized if featured_article else None

    def get_context(self, request, *args, **kwargs):
        if hasattr(super(), "get_context"):
            context = super().get_context(request, *args, **kwargs)
        else:
            context = {}

        base_queryset = (
            self.base_queryset()
                .live()
                .public()
                .annotate(
                    date=Coalesce("publication_date", "first_published_at"),
                )
                .select_related(
                    "author",
                    "topic",
                    "article_format",
                    "article_license",
                    "compliance_type"
                )
                .prefetch_related("tags")
        )

        if not self.preserve_order:
            base_queryset = base_queryset.order_by("-date")

        # Get url parameters
        filters = {
            "topic": self.filter_topic(request),
            "article_format": self.filter_format(request),
            "article_license": self.filter_license(request),
            "article_compliance_type": self.filter_compliance_type(request),
            "tags": self.filter_tag(request),
        }
        if self.capacity_filters_visible():
            filters.update({
                "capacity_modality": self.filter_capacity_modality(request),
                "language": self.filter_language(request),
                "external_resource": self.filter_external_resource(request),
            })
        if self.need_category_filter_visible():
            filters["need_category"] = self.filter_need_category(request)
        search_query = self.search_query(request)

        def filtered_without(key):
            # Options for each filter are computed with every other filter applied
            return self.apply_filters(
                base_queryset, **{k: v for k, v in filters.items() if k != key}
            )

        queryset = self.apply_filters(base_queryset, **filters)

        article_topics = (
            ArticleTopic.objects.filter(
                article_pages__in=filtered_without("topic")
            )
            .values("title", "slug")
            .distinct()
            .order_by("title")
        )

        article_formats = (
            KnowledgeArticleFormat.objects.filter(
                pages__in=filtered_without("article_format")
            )
            .values("title", "slug")
            .distinct()
            .order_by("title")
        )

        article_licenses = (
            KnowledgeArticleLicense.objects.filter(
                pages__in=filtered_without("article_license")
            )
            .values("title", "slug")
            .distinct()
            .order_by("title")
        )

        article_compliance_types = (
            KnowledgeArticleCompliance.objects.filter(
                pages__in=filtered_without("article_compliance_type")
            )
            .values("title", "slug")
            .distinct()
            .order_by("title")
        )

        tag_ids = (
            KnowledgeArticleTag.objects.filter(
                content_object__in=filtered_without("tags")
            )
            .values("tag")
            .distinct()
            .order_by("tag")
        )

        tags = KnowledgeArticleTag.objects.filter(tag_id__in=tag_ids).order_by("tag")

        if self.capacity_filters_visible():
            context["capacity_modalities"] = (
                KnowledgeArticleCapacityModalitySnippet.objects.filter(
                    pages__in=filtered_without("capacity_modality")
                )
                .values("title", "slug")
                .distinct()
                .order_by("title")
            )
            context["resource_languages"] = (
                LanguageSnippet.objects.filter(
                    resources__page__in=filtered_without("language")
                )
                .values("name", "code")
                .distinct()
                .order_by("name")
            )
            context["external_resource_options"] = set(
                filtered_without("external_resource")
                .order_by()
                .values_list("external_resource", flat=True)
                .distinct()
            )
            context["matching_capacity_modality"] = filters["capacity_modality"]
            context["matching_language"] = filters["language"]
            context["matching_external_resource"] = filters["external_resource"]

        if self.need_category_filter_visible():
            # Need categories are pages, kept in their admin (tree) order
            context["need_categories"] = (
                Page.objects.live()
                .filter(pk__in=filtered_without("need_category").values("need_categories"))
                .values("title", "slug")
                .order_by("path")
            )
            context["matching_need_category"] = filters["need_category"]

        matching_topic = filters["topic"]
        matching_format = filters["article_format"]
        matching_license = filters["article_license"]
        matching_compliance_type = filters["article_compliance_type"]
        matching_tags = filters["tags"]

        # Topics
        context["topics"] = article_topics
        context["matching_topic"] = matching_topic

        # Format
        context["formats"] = article_formats
        context["matching_format"] = matching_format

        # License
        context["licenses"] = article_licenses
        context["matching_license"] = matching_license

        # Compliance
        context["compliance_types"] = article_compliance_types
        context["matching_compliance_type"] = matching_compliance_type

        # Tags
        context["tags"] = tags
        context["matching_tags"] = matching_tags

        # Search filter
        if search_query:
            # The only way "possible" to avoid adding all filters to searchable fields
            queryset = KnowledgeArticlePage.objects.filter(
                pk__in=queryset.values("pk")
            ).search(search_query)

            context["search_query"] = search_query

        # The featured article is only highlighted on the unfiltered listing,
        # where it is left out of the grid so it does not show twice
        # Topic pages always filter by their own topic, which is not a user filter
        user_filters = [v for k, v in filters.items() if k != "topic" or self.topic_filter_visible()]
        featured_article = None
        if not search_query and not any(user_filters):
            featured_article = self.get_featured_article()
            if featured_article:
                queryset = queryset.exclude(translation_key=featured_article.translation_key)

        context["search_results"] = queryset
        context["SEO_NOINDEX"] = bool(search_query)  # prevent google from indexing

        # Paginate article pages
        paginator, page, _object_list, is_paginated = self.paginate_queryset(
            queryset, request
        )

        context["paginator"] = paginator
        context["paginator_page"] = page
        context["is_paginated"] = is_paginated
        context["featured_article"] = featured_article if page.number == 1 else None

        return context

class KnowledgeHubListingPage(FilterableListingMixin, NewsListingPage):

    template = "pages/knowledge_listing_page.html"

    subpage_types = ["knowledgeplatform.KnowledgeArticlePage"]
    max_count = None

    display_on_landing = models.BooleanField(default=True)

    featured_article = models.ForeignKey(
        "knowledgeplatform.KnowledgeArticlePage",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        help_text="Highlighted at the top of the listing.",
    )

    image = StreamField(
        [("image", CaptionedImageBlock())],
        blank=True,
        max_num=1,
    )

    content_panels = (
        NewsListingPage.content_panels
        + [
            FieldPanel("image"),
            FieldPanel("featured_article"),
            FieldPanel("display_on_landing")
        ]
    )

    class Meta:
        verbose_name = "article listing page"


class KnowledgeHubTopicPage(FilterableListingMixin, BreadcrumbFields, Page):

    template = "pages/knowledge_listing_page.html"

    promote_panels = Page.promote_panels + BreadcrumbFields.promote_panels

    # Intro text
    introduction = RichTextField(blank=True)

    topic = models.ForeignKey(
            ArticleTopic,
            on_delete=models.SET_NULL,
            null=True,
            blank=True,
            related_name="topic_page",
        )

    featured_article = models.ForeignKey(
        "knowledgeplatform.KnowledgeArticlePage",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        help_text="Highlighted at the top of the listing and in the thematic areas of the landing. Choose an article on this page's topic.",
    )

    content_panels = Page.content_panels + [
        FieldPanel("topic"),
        FieldPanel("introduction"),
        FieldPanel("featured_article"),
    ]

    @override
    def base_queryset(self):
        return KnowledgeArticlePage.objects

    @override
    def filter_topic(self, request):
        return self.topic.slug

    @override
    def topic_filter_visible(self):
        return False

    @property
    def articles(self):
        return KnowledgeArticlePage.objects.live().public().filter(topic=self.topic)

    def get_landing_articles(self):
        """Articles for the landing grid, leaving out the featured article shown above them."""
        featured_article = self.get_featured_article()
        articles = self.articles
        if featured_article:
            articles = articles.exclude(translation_key=featured_article.translation_key)
        return articles[:3]

    class Meta:
        verbose_name = "topic page"


class KnowledgeHubHomePage(BasePage):
    template = "pages/knowledge_home_page.html"

    # Hero
    hero_image = models.ForeignKey(
        "images.CustomImage",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    hero_subtitle = RichTextField(blank=True)

    # Intro text
    introduction = RichTextField(blank=True)
    discover_more_page = StreamField(
        [("link", InternalLinkBlock())],
        blank=True,
        min_num=0,
        max_num=1,
    )
    introduction_image = models.ForeignKey(
        "images.CustomImage",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        help_text="Shown below the introduction text and the link.",
    )

    # Thematic areas
    thematic_areas_title = models.CharField(blank=False,
        max_length=255,
        default="Thematic areas")
    thematic_areas_intro = RichTextField(blank=True)
    thematic_areas_order = StreamField(
        [("topic", blocks.PageChooserBlock(page_type="knowledgeplatform.KnowledgeHubTopicPage"))],
        blank=True,
        help_text="Order in which the thematic areas are shown. Thematic areas not listed here are shown afterwards, in the page tree order.",
    )

    # Mission - TODO move to about page?
    mission_title = models.CharField(blank=False,
        max_length=255,
        default="Our mission and strategy")
    mission_intro = RichTextField(blank=True)
    mission_image = models.ForeignKey(
        "images.CustomImage",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        help_text="Wide image shown below the items.",
    )
    mission_items = StreamField(
        [("item", MissionItemBlock())],
        blank=True,
    )

    # Resources
    resources_title = models.CharField(blank=False,
        max_length=255,
        default="more4nature resources")
    resources_intro = RichTextField(blank=True)
    resources_links = StreamField(
        ResourceLinkStreamBlock(),
        blank=True,
        help_text="Additional internal pages (eg. the glossary) or external sites shown as links below the resources.",
    )

    working_with_title = models.CharField(max_length=255, blank=True)
    override_case_statistics = models.BooleanField(
        default=False,
        help_text="Show the numbers below instead of counting them from the published cases, eg. while cases are still being uploaded. Numbers left blank are still counted.",
    )
    cases_count_override = models.PositiveIntegerField(null=True, blank=True, verbose_name="Cases")
    citizen_science_initiatives_count_override = models.PositiveIntegerField(
        null=True, blank=True, verbose_name="Citizen science initiatives"
    )
    authorities_count_override = models.PositiveIntegerField(null=True, blank=True, verbose_name="Authorities")
    working_with_statistics = StreamField(
        [("statistic", SnippetChooserBlock("utils.Statistic"))],
        blank=True,
        max_num=4,
    )

    search_fields = [] # We don't want the homepage to appear in search

    content_panels = BasePage.content_panels + [
        MultiFieldPanel(
            [
                FieldPanel("hero_subtitle"),
                FieldPanel("hero_image"),
            ],
            heading="Hero section",
        ),
        FieldPanel("introduction"),
        FieldPanel("discover_more_page"),
        FieldPanel("introduction_image"),
        MultiFieldPanel(
            [
                FieldPanel("thematic_areas_title"),
                FieldPanel("thematic_areas_intro"),
                FieldPanel("thematic_areas_order", heading="Order"),
            ],
            heading="Thematic areas",
        ),
        MultiFieldPanel(
            [
                FieldPanel("mission_title"),
                FieldPanel("mission_intro"),
                FieldPanel("mission_items", heading="Items"),
                FieldPanel("mission_image"),
            ],
            heading="Mission",
        ),
        MultiFieldPanel(
            [
                FieldPanel("resources_title"),
                FieldPanel("resources_intro"),
                FieldPanel("resources_links", heading="Links"),
            ],
            heading="Resources",
        ),
        MultiFieldPanel(
            [
                FieldPanel("working_with_title", heading="Title"),
                FieldPanel("override_case_statistics"),
                FieldRowPanel(
                    [
                        FieldPanel("cases_count_override"),
                        FieldPanel("citizen_science_initiatives_count_override"),
                        FieldPanel("authorities_count_override"),
                    ],
                    heading="Case statistics override",
                ),
                FieldPanel("working_with_statistics", heading="Additional statistics"),
            ],
            heading="Who we are working with section",
        ),
    ]

    def get_topic_page_children(self):
        return self.get_children().type(KnowledgeHubTopicPage).live()

    def get_ordered_topic_pages(self):
        """Topic pages in the order set in thematic_areas_order, followed by the rest in tree order."""
        # Compare by translation key so the order also applies to translations of this page
        order = {}
        for block in self.thematic_areas_order:
            if block.value:
                order.setdefault(block.value.translation_key, len(order))
        topic_pages = list(self.get_topic_page_children().specific())
        return sorted(topic_pages, key=lambda topic_page: order.get(topic_page.translation_key, len(order)))

    def get_case_listing_children(self):
        return self.get_children().type(KnowledgeHubCaseListingPage).live()

    def get_case_listing_page(self):
        return self.get_case_listing_children().first()

    def get_case_pages(self):
        case_listing_page = self.get_case_listing_page()
        if not case_listing_page:
            return KnowledgeHubCasePage.objects.none()
        return KnowledgeHubCasePage.objects.child_of(case_listing_page).live().public()

    def get_cases_count(self):
        return self.get_case_pages().count()

    def get_stakeholders_count(self, stakeholder_type):
        """Distinct stakeholders of a type across the published cases, the same stakeholder can take part in several cases."""
        return (
            KnowledgeCaseStakeholder.objects.filter(page__in=self.get_case_pages(), stakeholder_type=stakeholder_type)
            .annotate(normalised_title=Lower(Trim("title")))
            .values("normalised_title")
            .distinct()
            .count()
        )

    def get_case_statistics(self):
        """Case statistics for the "working with" section, counted from the cases unless overridden."""
        statistics = [
            (self.cases_count_override, self.get_cases_count, _("Cases")),
            (
                self.citizen_science_initiatives_count_override,
                lambda: self.get_stakeholders_count("citizen-science-initiative"),
                _("Citizen science initiatives"),
            ),
            (
                self.authorities_count_override,
                lambda: self.get_stakeholders_count("authority"),
                _("Authorities"),
            ),
        ]
        return [
            {
                "statistic": override if self.override_case_statistics and override is not None else count(),
                "description": description,
            }
            for override, count, description in statistics
        ]

    def get_resource_listings(self):
        return [
            child for child in self.get_children().type(KnowledgeHubListingPage).live().specific()
            if child.display_on_landing
        ]

    def get_needs_hub(self):
        from m4n_knowledge_platform.needs_and_solutions_hub.models import NeedsAndSolutionsHubIndexPage # Avoid circular import

        return self.get_children().type(NeedsAndSolutionsHubIndexPage).live().specific().first()

    class Meta:
        verbose_name = "hub home page"


class KnowledgeHubGlossaryPage(BasePage):
    template = "pages/knowledge_glossary_page.html"

    introduction = RichTextField(blank=True)

    content_panels = Page.content_panels + [
        FieldPanel("introduction")
    ]

    # "Citizen Generated Data [CGD]", or an all-caps "(API)"
    ABBREVIATION = re.compile(r"^(?P<name>.+?)\s*(?:\[(?P<bracket>[^\]]+)\]|\((?P<paren>[A-Z][A-Za-z0-9&-]*[A-Z])\))$")

    def get_terms(self):
        return Term.objects.filter(live=True)

    def get_terms_by_letter(self):
        """Terms grouped by initial, with the abbreviation split from the name.

        The anchor is the slug of the full term, as linked by the term tooltips."""
        groups = {}
        for term in self.get_terms():
            match = self.ABBREVIATION.match(term.term.strip())
            name = match["name"] if match else term.term.strip()
            groups.setdefault(name[0].upper(), []).append({
                "name": name,
                "abbreviation": (match["bracket"] or match["paren"]).strip() if match else "",
                "anchor": slugify(term.term),
                "definition": term.definition,
            })
        return sorted(groups.items())

    def get_context(self, request, *args, **kwargs):
        context = super().get_context(request, *args, **kwargs)
        context["terms_by_letter"] = self.get_terms_by_letter()
        context["initials"] = [initial for initial, _ in context["terms_by_letter"]]
        context["term_count"] = sum(len(terms) for _, terms in context["terms_by_letter"])
        context["alphabet"] = string.ascii_uppercase
        return context

    # The table of contents only lists entries for pages displaying a body
    display_body = True

    @property
    def table_of_contents(self):
        return [(term["name"], term["anchor"])
            for _, terms in self.get_terms_by_letter() for term in terms]

    class Meta:
        verbose_name = "glossary page"


class KnowledgeHubPolicyAnalysisPage(BasePage):
    template = "pages/knowledge_policy_analysis_page.html"

    introduction = RichTextField(blank=True, help_text="Shown in the banner, above the policies.")
    explanation_title = models.CharField(max_length=255, default="How to read this analysis")
    filters_note = RichTextField(
        blank=True,
        features=["bold", "italic", "link", "ul", "ol", "term"],
    )
    legend_intro = models.CharField(max_length=255, blank=True)

    content_panels = Page.content_panels + [
        FieldPanel("introduction"),
        MultiFieldPanel(
            [
                FieldPanel("explanation_title", heading="Title"),
                FieldPanel("filters_note", heading="Description"),
                FieldPanel("legend_intro", heading="Legend introduction"),
            ],
            heading="Explanation",
            help_text="Collapsible section below the filters. The description is followed by the legend of the "
            "contribution levels, edited in Snippets > Policy contribution levels.",
        ),
    ]

    # Topic filter value for cross-cutting policies
    CROSS_CUTTING = "cross-cutting"

    def get_filters(self, request):
        year = request.GET.get("year", "")
        policy_type = request.GET.get("policy_type", "")
        return {
            "jurisdiction": request.GET.get("jurisdiction") or None,
            "topic": request.GET.get("topic") or None,
            "year": int(year) if year.isdigit() else None,
            "language": request.GET.get("language") or None,
            "policy_type": int(policy_type) if policy_type.isdigit() else None,
        }

    def apply_filters(self, queryset, jurisdiction=None, topic=None, year=None, language=None, policy_type=None):
        if jurisdiction:
            queryset = queryset.filter(jurisdiction=jurisdiction)

        if topic == self.CROSS_CUTTING:
            queryset = queryset.filter(cross_cutting=True)
        elif topic:
            queryset = queryset.filter(topics__slug=topic)

        if year:
            queryset = queryset.filter(adoption_year=year)

        if language:
            queryset = queryset.filter(official_texts__language__code=language)

        if policy_type:
            queryset = queryset.filter(policy_type_id=policy_type)

        return queryset.distinct()

    def get_context(self, request, *args, **kwargs):
        context = super().get_context(request, *args, **kwargs)

        base_queryset = (
            PolicySnippet.objects
            .filter(show_on_policy_analysis_page=True)
            .select_related("policy_type")
            .prefetch_related("topics", "official_texts__language", "assessments", "policies__page")
            .order_by(models.F("adoption_year").desc(nulls_last=True), "title")
        )

        filters = self.get_filters(request)

        def filtered_without(key):
            # Options for each filter are computed with every other filter applied
            return self.apply_filters(
                base_queryset, **{k: v for k, v in filters.items() if k != key}
            )

        queryset = self.apply_filters(base_queryset, **filters)

        without_topic = filtered_without("topic")
        context["jurisdictions"] = (
            filtered_without("jurisdiction")
            .exclude(jurisdiction="")
            .order_by("jurisdiction")
            .values_list("jurisdiction", flat=True)
            .distinct()
        )
        context["topics"] = (
            ArticleTopic.objects.filter(policies__in=without_topic)
            .values("title", "slug")
            .distinct()
            .order_by("title")
        )
        context["has_cross_cutting"] = without_topic.filter(cross_cutting=True).exists()
        context["years"] = (
            filtered_without("year")
            .exclude(adoption_year=None)
            .order_by("-adoption_year")
            .values_list("adoption_year", flat=True)
            .distinct()
        )
        context["languages"] = (
            LanguageSnippet.objects.filter(policy_texts__policy__in=filtered_without("language"))
            .values("name", "code")
            .distinct()
            .order_by("name")
        )
        context["policy_types"] = (
            PolicyTypeSnippet.objects.filter(policy_type__in=filtered_without("policy_type"))
            .values("pk", "title")
            .distinct()
            .order_by("title")
        )

        context["filters"] = filters
        context["has_filters"] = any(filters.values())
        context["cross_cutting"] = self.CROSS_CUTTING
        context["contribution_levels"] = get_policy_contribution_levels()

        paginator, page, _object_list, is_paginated = FilterableListingMixin.paginate_queryset(
            self, queryset, request
        )
        context["paginator"] = paginator
        context["paginator_page"] = page
        context["is_paginated"] = is_paginated

        return context

    class Meta:
        verbose_name = "policy analysis page"


class KnowledgeHubSearchPage(FilterableListingMixin, BasePage):
    template = "pages/search_view.html"


    appear_in_search_results = models.BooleanField(
        default=False,
        help_text="Make this page available for indexing by search engines.",
    )

    @override
    def base_queryset(self):
        return KnowledgeArticlePage.objects.live().filter(
            locale=self.locale)

    class Meta:
        verbose_name = "search page"


class KnowledgeHubCasePage(ArticlePage, ClusterableModel):

    template = "pages/knowledge_case_page.html"
    display_table_of_contents = models.BooleanField(default=True)
    display_body = models.BooleanField(default=False)
    display_summary = models.BooleanField(
        default=True,
        help_text="Show the introduction as the \"Summary\" section, below the case issue box.",
    )
    display_date = models.BooleanField(default=False)
    parent_page_types = ["knowledgeplatform.KnowledgeHubCaseListingPage"]
    tags = ClusterTaggableManager(through=KnowledgeCaseTag, blank=True)
    search_keywords = models.TextField(blank=True)

    scope = models.ForeignKey(
        "utils.CaseScopeSnippet",
        on_delete=models.deletion.PROTECT,
        related_name="cases",
    )

    case_issue = RichTextField(
        blank=True, features=["bold", "italic", "link"]
    )

    cgd_intro = RichTextField(
        blank=True, features=["bold", "italic", "link"]
    )

    section_images = StreamField(
        [("image", PositionedImageBlock())],
        blank=True,
        help_text="Additional images shown after the chosen section of the page. "
        "Images sharing a position are shown in the order listed here.",
    )

    location = models.CharField(max_length=250, blank=True, null=True)
    location_label = models.CharField(
        max_length=255,
        blank=True,
        help_text="Place name. Used both to search/geocode the pin on the map and shown publicly on the page",
    )
    location_zoom = models.SmallIntegerField(blank=True, null=True, default=9)

    promote_panels = ArticlePage.promote_panels + [
        FieldPanel('tags')
    ]

    settings_panels = ArticlePage.settings_panels + [
        FieldPanel("search_keywords"),
        MultiFieldPanel(
            [
                FieldPanel("display_date"),
                FieldPanel("display_table_of_contents"),
                FieldPanel("display_body"),
                FieldPanel("display_summary"),
            ],
            heading="Display options",
        ),
    ]

    content_panels = ArticlePage.content_panels[0:1] +\
        ArticlePage.content_panels[4:-1] + [
        FieldPanel("section_images"),
        InlinePanel("footnotes", label="Footnotes"),
        MultiFieldPanel(
            [
                InlinePanel(
                    "page_related_pages",
                    label="Pages",
                ),
            ],
            heading="Related pages (in the knowledge platform)",
        ),
    ]

    # Custom list of panels. We'll put this in an ObjectList later.
    metadata_panels = [
        ArticlePage.content_panels[3],
        FieldPanel("scope"),
        FieldPanel("case_issue"),
        InlinePanel("policies",
            label="Case policies"),
        InlinePanel("contacts",
            label="Case contacts"),
        MultiFieldPanel(
            [
                InlinePanel(
                    "attached_resources",
                    label="Attachments",
                ),
            ],
            heading="Attached resources",
            help_text="Press coverage, academic articles, etc."
        ),
        MultiFieldPanel(
            [
                InlinePanel(
                    "stakeholders",
                    label="Stakeholders",
                ),
            ],
            heading="Case stakeholders",
        ),
        MultiFieldPanel(
            [
                FieldPanel("cgd_intro", heading="CGD introductory text"),
                InlinePanel("attached_datasets"),
            ],
            heading="Citizen Generated Data",
        ),
        MultiFieldPanel(
            [
                GeoAddressPanel("location_label", geocoder=geocoders.NOMINATIM),
                LeafletPanel("location", address_field="location_label", zoom_field="location_zoom"),
            ],
            heading="Location",
        )
    ]

    # This is where all the tabs are created
    edit_handler = TabbedInterface(
        [
            ObjectList(content_panels, heading='Content'),
            # This is our custom banner_panels. It's just a list, how easy!
            ObjectList(metadata_panels, heading="Case Metadata"),
            ObjectList(promote_panels, heading='Promote'),
            ObjectList(settings_panels, heading='Settings'),
        ]
    )

    search_fields = ArticlePage.search_fields + [
        index.SearchField("search_keywords"),
        index.SearchField("body"),
        index.SearchField("introduction"),
        index.SearchField("title"),
        index.SearchField("cgd_intro")
    ]

    def full_clean(self, *args, **kwargs):
        # We don't use the singular "author" association, but it's defined as non-null
        # on the superclass, so we default it to something sensible here.
        if not self.author_id:
                self.author = AuthorSnippet.objects.get_or_create(title="more4nature")[0]
        super().full_clean(*args, **kwargs)

    @property
    def table_of_contents(self):
        return table_of_contents_array(self.body)

    @property
    def section_images_by_position(self):
        images = {}
        for block in self.section_images:
            images.setdefault(block.value["position"], []).append(block)
        return images

    @property
    def location_struct(self):
        if not self.location:
            return None
        return geosgeometry_str_to_struct(self.location)

    @property
    def page_contacts(self):
        return (
            CaseContact.objects.filter(page_id=self.pk)
            .select_related("contact__image")
            .prefetch_related("contact__persons")
        )

    @property
    def page_policies(self):
        return CasePolicy.objects.filter(page_id=self.pk)

    @property
    def page_attached_resources(self):
        return KnowledgeCaseAttachedResource.objects.filter(page_id=self.pk)

    @property
    def page_attached_datasets(self):
        return KnowledgeCaseAttachedDataset.objects.filter(page_id=self.pk)

    @property
    def card_summary(self):
        """Plain text of the case issue for the case cards, or of the introduction if there is no issue."""
        if self.case_issue:
            return BeautifulSoup(expand_db_html(self.case_issue), "html.parser").get_text(" ", strip=True)
        return self.plain_introduction

    @property
    def has_summary_section(self):
        """The introduction is shown as the "Summary" section, below the case issue box."""
        return self.display_summary and bool(self.introduction)

    @property
    def page_stakeholders(self):
        return KnowledgeCaseStakeholder.objects.filter(page_id=self.pk)

    @property
    def has_real_translations(self):
        return (
            self.get_translations()
            .live()
            .filter(alias_of__isnull=True)
            .exists()
        )

    # TODO - Do we want this to be linked too
    @property
    def topic_page(self):
        return (
            KnowledgeHubTopicPage.objects
            .live()
            .public()
            .filter(topic_id=self.topic.id)
            .filter(locale=self.locale)
        )

    class Meta:
        verbose_name = "case page"


class KnowledgeHubCaseListingPage(NewsListingPage):

    template = "pages/knowledge_case_listing_page.html"

    subpage_types = ["knowledgeplatform.KnowledgeHubCasePage"]
    max_count = None

    image = StreamField(
        [("image", CaptionedImageBlock())],
        blank=True,
        max_num=1,
    )

    content_panels = (
        NewsListingPage.content_panels
        + [
            FieldPanel("image"),
        ]
    )

    def paginate_queryset(self, queryset, request):
        """Paginate the queryset."""
        page_number = request.GET.get("page", 1)
        paginator = Paginator(queryset, settings.DEFAULT_PER_PAGE)
        try:
            page = paginator.page(page_number)
        except PageNotAnInteger:
            page = paginator.page(1)
        except EmptyPage:
            page = paginator.page(paginator.num_pages)
        return (paginator, page, page.object_list, page.has_other_pages())

    def get_context(self, request, *args, **kwargs):
        # Skip NewsListingPage.get_context, which is hardcoded to query ArticlePage.
        context = super(NewsListingPage, self).get_context(request, *args, **kwargs)

        base_queryset = (
            KnowledgeHubCasePage.objects.child_of(self)
            .live()
            .public()
            .filter(locale=self.locale)
            .select_related("scope", "topic")
            .order_by("title")
        )

        matching_scope = request.GET.get("scope")
        queryset = base_queryset
        if matching_scope:
            queryset = queryset.filter(scope__slug=matching_scope)

        scopes = (
            CaseScopeSnippet.objects.filter(cases__in=base_queryset)
            .values("title", "slug")
            .distinct()
            .order_by("title")
        )

        cases_geojson = []
        for case in queryset:
            location_struct = case.location_struct
            if not location_struct:
                continue
            cases_geojson.append({
                "id": case.id,
                "title": case.title,
                "url": case.url,
                "lat": float(location_struct["y"]),
                "lng": float(location_struct["x"]),
                "location_label": case.location_label,
                "scope": case.scope.title if case.scope_id else None,
                "topic": {
                    "title": case.topic.title,
                    "color": case.topic.color_hex,
                } if case.topic_id else None,
            })

        paginator, page, _object_list, is_paginated = self.paginate_queryset(
            queryset, request
        )

        context["cases"] = page
        context["paginator"] = paginator
        context["paginator_page"] = page
        context["is_paginated"] = is_paginated
        context["cases_geojson"] = json.dumps(cases_geojson)
        context["scopes"] = scopes
        context["matching_scope"] = matching_scope

        return context

    class Meta:
        verbose_name = "case listing page"

