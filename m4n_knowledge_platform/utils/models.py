from io import BytesIO
from bs4 import BeautifulSoup
from django.core.exceptions import FieldDoesNotExist, ValidationError
from django.core.files.images import ImageFile
from django import forms
from django.contrib.staticfiles.finders import find
from django.core.validators import RegexValidator
from django.db import IntegrityError, models, router, transaction
from django.db.models import QuerySet
from django.utils.decorators import method_decorator
from django.utils.functional import cached_property
from django.utils.text import slugify
from modelcluster.fields import ParentalKey, ParentalManyToManyField
from modelcluster.models import ClusterableModel
from willow.image import Image as WillowImage

from wagtail.admin.panels import FieldPanel, InlinePanel, MultiFieldPanel
from wagtail.contrib.settings.models import BaseSiteSetting, BaseGenericSetting, register_setting
from wagtail.fields import RichTextField
from wagtail.models import Orderable, Page, TranslatableMixin
from wagtail.rich_text import expand_db_html
from wagtail.snippets.models import register_snippet


from m4n_knowledge_platform.images.models import CustomImage
from m4n_knowledge_platform.utils.cache import get_default_cache_control_decorator
from m4n_knowledge_platform.utils.context_helpers import get_newsletter_context
from m4n_knowledge_platform.utils.query import order_by_pk_position

# Related pages
class PageRelatedPage(Orderable):
    parent = ParentalKey(Page, related_name="page_related_pages")
    page_id: int
    page = models.ForeignKey(
        "wagtailcore.Page",
        on_delete=models.CASCADE,
        related_name="+",
    )

    panels = [FieldPanel("page")]


# Generic social fields abstract class to add social image/text to any new content type easily.
class SocialFields(models.Model):
    social_image = models.ForeignKey(
        "images.CustomImage",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    social_text = models.CharField(max_length=255, blank=True)

    class Meta:
        abstract = True

    promote_panels = [
        MultiFieldPanel(
            [FieldPanel("social_image"), FieldPanel("social_text")],
            "Social networks",
        )
    ]


# Generic listing fields abstract class to add listing image/text to any new content type easily.
class ListingFields(models.Model):
    listing_image = models.ForeignKey(
        "images.CustomImage",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        help_text="Choose the image you wish to be displayed when this page appears in listings",
    )
    listing_title = models.CharField(
        max_length=255,
        blank=True,
        help_text="Override the page title used when this page appears in listings",
    )
    listing_summary = models.CharField(
        max_length=255,
        blank=True,
        help_text="The text summary used when this page appears in listings. It's also used as "
        "the description for search engines if the 'Meta description' field above is not defined.",
    )

    class Meta:
        abstract = True

    promote_panels = [
        MultiFieldPanel(
            [
                FieldPanel("listing_image"),
                FieldPanel("listing_title"),
                FieldPanel("listing_summary"),
            ],
            "Listing information",
        )
    ]


# Shorter title for the breadcrumbs, for pages with long titles
class BreadcrumbFields(models.Model):
    breadcrumb_title = models.CharField(
        max_length=255,
        blank=True,
        help_text="Shorter title shown in the breadcrumbs, eg. 'Home'. If left blank, the listing title or the page title is used.",
    )

    class Meta:
        abstract = True

    promote_panels = [
        FieldPanel("breadcrumb_title"),
    ]

@register_snippet
class AuthorSnippet(models.Model):
    title = models.CharField(blank=False, max_length=255)
    image = models.ForeignKey(
        "images.CustomImage",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    url = models.URLField(
        blank=True,
        help_text="Author website",
    )

    def __str__(self):
        return self.title

    class Meta:
        verbose_name = "author"
        verbose_name_plural = "authors"


@register_snippet
class CaseContactSnippet(ClusterableModel):
    """A case contact, typically an institution, with any number of contact persons."""
    title = models.CharField(
        blank=False,
        max_length=255)
    image = models.ForeignKey(
        "images.CustomImage",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    email = models.EmailField(
        blank=True,
        help_text="Contact email",
    )
    url = models.URLField(
        blank=True,
        help_text="Contact website",
    )

    panels = [
        FieldPanel("title"),
        FieldPanel("image"),
        FieldPanel("email"),
        FieldPanel("url"),
        InlinePanel("persons", label="Contact persons"),
    ]

    def __str__(self):
        return self.title

    class Meta:
        verbose_name = "case contact"
        verbose_name_plural = "case contacts"


class CaseContactPerson(Orderable):
    contact = ParentalKey(
        "utils.CaseContactSnippet",
        on_delete=models.CASCADE,
        related_name="persons",
    )
    name = models.CharField(max_length=255)
    email = models.EmailField(
        blank=True,
        help_text="Person email",
    )
    url = models.URLField(
        blank=True,
        help_text="Institutional profile URL",
    )

    panels = [
        FieldPanel("name"),
        FieldPanel("email"),
        FieldPanel("url"),
    ]

    def __str__(self):
        return self.name


@register_snippet
class PolicyTypeSnippet(models.Model):
    title = models.CharField(blank=False, max_length=255)
    description = models.CharField(blank=False, max_length=225)

    def __str__(self):
        return self.title

    class Meta:
        verbose_name = "policy type"
        verbose_name_plural = "policy types"


# How a policy positions CCLA/CGD for a compliance pillar. Descriptions are shown as tooltips.
POLICY_CONTRIBUTION_LEVELS = {
    "encourages": {
        "label": "Explicitly encourages",
        "description": "The policy explicitly promotes, requires or creates a role for citizen actions or citizen-generated data in this compliance pillar.",
    },
    "mentions": {
        "label": "Mentions",
        "description": "The policy mentions or allows citizen actions or citizen-generated data in this compliance pillar, without actively encouraging them.",
    },
    "silent": {
        "label": "No explicit role",
        "description": "The policy neither mentions nor rules out citizen actions or citizen-generated data in this compliance pillar.",
    },
    "limits": {
        "label": "Implicitly limits",
        "description": "The policy does not exclude citizen actions or citizen-generated data, but its requirements make their use in this compliance pillar difficult.",
    },
    "restricts": {
        "label": "Explicitly restricts",
        "description": "The policy explicitly excludes or restricts citizen actions or citizen-generated data in this compliance pillar.",
    },
}

POLICY_CONTRIBUTION_CHOICES = [(key, level["label"]) for key, level in POLICY_CONTRIBUTION_LEVELS.items()]

POLICY_CONTRIBUTION_COLORS = {
    "encourages": "#1b5e20",
    "mentions": "#d7efb4",
    "silent": "#fbe58a",
    "limits": "#fbc48f",
    "restricts": "#8e1414",
}


def contribution_icon_color(background):
    """White on dark backgrounds, a darker shade of the background on light ones."""
    red, green, blue = (int(background[i:i + 2], 16) for i in (1, 3, 5))
    if 0.299 * red + 0.587 * green + 0.114 * blue < 140:
        return "#ffffff"
    return "#{:02x}{:02x}{:02x}".format(*(round(channel * 0.4) for channel in (red, green, blue)))


@register_snippet
class PolicyContributionLevelSnippet(models.Model):
    level = models.CharField(
        max_length=20,
        choices=POLICY_CONTRIBUTION_CHOICES,
        unique=True,
        help_text="Assessments with this contribution are shown with the colour, title and description below.",
    )
    title = models.CharField(max_length=255)
    description = models.TextField()
    color = models.CharField(
        max_length=7,
        validators=[RegexValidator(r"^#[0-9a-fA-F]{6}$", "Enter the colour as #rrggbb, eg #1b5e20.")],
        help_text="Background of the badge, as #rrggbb. The symbol is white on dark colours and a darker shade on light ones.",
    )

    panels = [
        FieldPanel("level"),
        FieldPanel("title"),
        FieldPanel("description"),
        FieldPanel("color"),
    ]

    class Meta:
        verbose_name = "policy contribution level"
        verbose_name_plural = "policy contribution levels"

    def __str__(self):
        return self.title


def get_policy_contribution_levels():
    """Title, description and colours of each contribution level, from its snippet or the defaults."""
    snippets = {snippet.level: snippet for snippet in PolicyContributionLevelSnippet.objects.all()}
    levels = {}
    for key, default in POLICY_CONTRIBUTION_LEVELS.items():
        snippet = snippets.get(key)
        color = snippet.color if snippet else POLICY_CONTRIBUTION_COLORS[key]
        levels[key] = {
            "label": snippet.title if snippet else default["label"],
            "description": snippet.description if snippet else default["description"],
            "color": color,
            "icon_color": contribution_icon_color(color),
        }
    return levels


@register_snippet
class PolicySnippet(ClusterableModel):
    title = models.CharField("Policy name", blank=False, max_length=255)

    url = models.URLField(
        blank=True,
        help_text="URL to policy text",
    )

    slug = models.SlugField(blank=False,
        max_length=255)

    policy_type = models.ForeignKey(
        'PolicyTypeSnippet',
        on_delete=models.CASCADE,
        related_name='policy_type',
    )

    adoption_year = models.PositiveSmallIntegerField("Year of adoption", null=True, blank=True)

    jurisdiction = models.CharField(
        blank=True,
        max_length=255,
        help_text="Where the policy applies, eg. EU",
    )

    authorities = models.CharField(
        blank=True,
        max_length=255,
        help_text="Authorities involved in the creation of the policy, eg. European Parliament and Council",
    )

    topics = ParentalManyToManyField(
        "utils.ArticleTopic",
        blank=True,
        related_name="policies",
        verbose_name="Thematic areas",
    )

    cross_cutting = models.BooleanField(
        default=False,
        help_text="Cross-cutting instruments, eg. on transparency, public participation or access to justice",
    )

    summary = RichTextField(blank=True, features=["bold", "italic", "link"])

    show_on_policy_analysis_page = models.BooleanField(
        default=False,
        help_text="List this policy on the policy analysis page. It is still shown in the cases that address it.",
    )

    panels = [
        FieldPanel("title"),
        FieldPanel("slug"),
        FieldPanel("show_on_policy_analysis_page"),
        FieldPanel("policy_type"),
        FieldPanel("adoption_year"),
        FieldPanel("jurisdiction"),
        FieldPanel("authorities"),
        FieldPanel("topics", widget=forms.CheckboxSelectMultiple),
        FieldPanel("cross_cutting"),
        FieldPanel("summary"),
        FieldPanel("url"),
        InlinePanel("official_texts", label="Official texts"),
        InlinePanel("assessments", label="Assessments"),
    ]

    class Meta:
        verbose_name = "policy"
        verbose_name_plural = "policies"

    def __str__(self):
        return self.title

    @property
    def live_cases(self):
        """Live case pages that address this policy."""
        return [
            case_policy.page for case_policy in self.policies.all()
            if case_policy.page.live
        ]


class PolicyOfficialText(Orderable):
    policy = ParentalKey(
        "utils.PolicySnippet",
        on_delete=models.CASCADE,
        related_name="official_texts",
    )
    language = models.ForeignKey(
        "utils.LanguageSnippet",
        on_delete=models.PROTECT,
        related_name="policy_texts",
    )
    url = models.URLField()

    panels = [
        FieldPanel("language"),
        FieldPanel("url"),
    ]

    def __str__(self):
        return self.language.name


class PolicyAssessment(Orderable):
    """A collapsible section of the policy analysis, eg. 'CCLA in compliance promotion'."""
    policy = ParentalKey(
        "utils.PolicySnippet",
        on_delete=models.CASCADE,
        related_name="assessments",
    )
    title = models.CharField(max_length=255)
    contribution = models.CharField(
        max_length=20,
        choices=POLICY_CONTRIBUTION_CHOICES,
        default="silent",
    )
    body = RichTextField(blank=True, features=["bold", "italic", "link", "ol", "ul"])

    panels = [
        FieldPanel("title"),
        FieldPanel("contribution"),
        FieldPanel("body"),
    ]

    def __str__(self):
        return self.title

@register_snippet
class LanguageSnippet(TranslatableMixin, models.Model):
    name = models.CharField(blank=False, max_length=100)
    code = models.CharField(blank=False, max_length=20)

    class Meta(TranslatableMixin.Meta):
        verbose_name = "language"
        verbose_name_plural = "languages"
        # Codes are unique per locale, since translations copy the code across
        unique_together = [("translation_key", "locale"), ("code", "locale")]

    def __str__(self):
        return self.name

@register_snippet
class CaseScopeSnippet(models.Model):
    title = models.CharField(blank=False, max_length=255)
    slug = models.SlugField(blank=False, max_length=255)

    def __str__(self):
        return self.title

    class Meta:
        verbose_name = "case scope"
        verbose_name_plural = "case scopes"



@register_snippet
class ArticleTopic(TranslatableMixin, models.Model):
    title = models.CharField(blank=False, max_length=255)
    slug = models.SlugField(blank=False, max_length=255)
    color_hex = models.CharField(null=True,
        blank=True,
        max_length=10,
        help_text="The background color for the topic links, expressed as any valid css colour string (eg #ff0000 or rgb(1, 2, 3))"
    )

    icon = models.ForeignKey(
        "images.CustomImage",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if self._state.adding and not self.slug:
            self.slug = self.slugify(self.title)
            using = kwargs.get("using") or router.db_for_write(
                type(self), instance=self
            )
            # Make sure we write to the same db for all attempted writes,
            # with a multi-master setup, theoretically we could try to
            # write and rollback on different DBs
            kwargs["using"] = using
            # Be opportunistic and try to save the tag, this should work for
            # most cases ;)
            try:
                with transaction.atomic(using=using):
                    res = super().save(*args, **kwargs)
                return res
            except IntegrityError:
                pass
            # Now try to find existing slugs with similar titles
            slugs = set(
                type(self)
                ._default_manager.filter(slug__startswith=self.slug)
                .values_list("slug", flat=True)
            )
            i = 1
            while True:
                slug = self.slugify(self.title, i)
                if slug not in slugs:
                    self.slug = slug
                    # We purposely ignore concurrency issues here for now.
                    # (That is, till we found a nice solution...)
                    return super().save(*args, **kwargs)
                i += 1
        else:
            return super().save(*args, **kwargs)

    def slugify(self, title, i=None):
        title = slugify(title, allow_unicode=True)

        if i is not None:
            title += "_%d" % i
        return title

    class Meta(TranslatableMixin.Meta):
        verbose_name = "topic"
        verbose_name_plural = "topics"



@register_snippet
class Statistic(models.Model):
    statistic = models.CharField(blank=False, max_length=12)
    description = models.CharField(blank=False, max_length=225)

    panels = [
        FieldPanel("statistic"),
        FieldPanel("description"),
    ]

    def __str__(self):
        return self.statistic

@register_setting
class FundingSettings(BaseGenericSetting):

    eu_image = models.ForeignKey(
        "images.CustomImage",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    eu_description = models.CharField(max_length=255, blank=True)

    ukri_image = models.ForeignKey(
        "images.CustomImage",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    ukri_description = models.CharField(max_length=255, blank=True)

    additional_text = RichTextField(blank=True, features=["bold", "italic", "link"])

    panels = [
        MultiFieldPanel(
            [
                FieldPanel("eu_description"),
                FieldPanel("eu_image"),
            ],
            heading="EU Funding settings",
        ),
        MultiFieldPanel(
            [
                FieldPanel("ukri_description",),
                FieldPanel("ukri_image",),
            ],
            heading="UKRI Funding settings",
        ),
        FieldPanel("additional_text")
    ]

@register_setting
class SocialMediaSettings(BaseGenericSetting):
    twitter_handle = models.URLField(
        blank=True,
        help_text="Twitter url",
    )
    bluesky_handle = models.URLField(
        blank=True,
        help_text="Bluesky url",
    )
    youtube_handle = models.URLField(
        blank=True,
        help_text="YouTube url",
    )
    linkedin_handle = models.URLField(
        blank=True,
        help_text="Linkedin url"
    )
    facebook_app_id = models.URLField(
        blank=True,
        help_text="Facebook url"
    )
    instagram_handle = models.URLField(
        blank=True,
        help_text="Instagram url",
    )
    tiktok_handle = models.URLField(
        blank=True,
        help_text="Your TikTok username, e.g. katyperry",
    )
    default_sharing_text = models.CharField(
        max_length=255,
        blank=True,
        help_text="Default sharing text to use if social text has not been set on a page.",
    )
    default_sharing_image = models.ForeignKey(
        "images.CustomImage",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        help_text="Image shown when sharing a page that has no image of its own. It is cropped to 1200x630.",
    )

    panels = [
        MultiFieldPanel(
            [
                FieldPanel("twitter_handle"),
                FieldPanel("bluesky_handle"),
                FieldPanel("youtube_handle"),
                FieldPanel("linkedin_handle"),
                FieldPanel("facebook_app_id"),
                FieldPanel("instagram_handle"),
                FieldPanel("tiktok_handle"),
            ],
            "Accounts",
        ),
        MultiFieldPanel(
            [
                FieldPanel("default_sharing_text"),
                FieldPanel("default_sharing_image"),
            ],
            "Link previews",
        ),
    ]

@register_setting
class NewsletterSettings(BaseGenericSetting):

    newsletter_mailchimp_api_key = models.CharField(
        blank=True,
        max_length=255,
    )

    newsletter_mailchimp_audience_id = models.CharField(
        blank=True,
        max_length=255,
    )

    panels = [
        MultiFieldPanel(
            [
                FieldPanel("newsletter_mailchimp_api_key",),
                FieldPanel("newsletter_mailchimp_audience_id",),
            ],
            heading="Mailchimp Newsletter Signup",
            help_text="Use this in case you have a Mailchimp account"
        ),
    ]

@register_setting
class SystemMessagesSettings(BaseSiteSetting):
    class Meta:
        verbose_name = "system messages"

    title_404 = models.CharField("Title", max_length=255, default="Page not found")
    body_404 = RichTextField(
        "Text",
        default="<p>You may be trying to find a page that doesn&rsquo;t exist or has been moved.</p>",
    )

    placeholder_image = models.ForeignKey(
        "images.CustomImage",
        null=True,
        blank=False,
        on_delete=models.SET_NULL,
        related_name="+",
        help_text="Choose the image you wish to be displayed as a placeholder image.",
    )

    footer_newsletter_signup_title = models.CharField(
        blank=False,
        null=False,
        default="Sign up for our newsletter",
        max_length=120,
    )

    footer_newsletter_signup_description = models.CharField(
        blank=True,
        max_length=255,
    )

    footer_newsletter_signup_link = models.URLField(
        blank=True,
        null=True,
        help_text="Link to the newsletter signup form. If left blank, the signup CTA will not be displayed.",
    )

    panels = [
        MultiFieldPanel(
            [
                FieldPanel("title_404"),
                FieldPanel("body_404"),
            ],
            heading="404 page",
        ),
        FieldPanel("placeholder_image",),
        MultiFieldPanel(
            [
                FieldPanel("footer_newsletter_signup_title",),
                FieldPanel("footer_newsletter_signup_description",),
                FieldPanel("footer_newsletter_signup_link",),
            ],
            heading="Standard Newsletter Signup",
        )
    ]

    def get_placeholder_image(self):
        """
        """
        if self.placeholder_image:
            return self.placeholder_image

        # Get the absolute path to the image file
        absolute_path = find('images/placeholder-image.webp')
        if absolute_path:
            with open(absolute_path, 'rb') as f:
                image_bytes = f.read()

            img_file = ImageFile(BytesIO(image_bytes), name="Placeholder Image")
            im = WillowImage.open(img_file)
            width, height = im.get_size()

            new_default_image = CustomImage(title="Placeholder Image", file=img_file, width=width, height=height)
            new_default_image.save()
            new_default_image.tags.add("placeholder")

            self.placeholder_image = new_default_image
            self.save()  # Save to persist new image as placeholder
            return self.placeholder_image
        raise ValidationError("No placeholder image found. Please upload a placeholder image.")


# Apply default cache headers on this page model's serve method.
@method_decorator(get_default_cache_control_decorator(), name="serve")
class BasePage(SocialFields, ListingFields, BreadcrumbFields, Page):
    show_in_menus_default = True

    appear_in_search_results = models.BooleanField(
        default=True,
        help_text="Make this page available for indexing by search engines."
        "If unchecked, the page will no longer be indexed by search engines.",
    )

    class Meta:
        abstract = True

    promote_panels = (
        Page.promote_panels
        + BreadcrumbFields.promote_panels
        + SocialFields.promote_panels
        + ListingFields.promote_panels
        + [
            FieldPanel("appear_in_search_results"),
        ]
    )

    def get_sitemap_urls(self, request=None):
        if not self.appear_in_search_results:
            return []
        return super().get_sitemap_urls(request)

    @cached_property
    def related_pages(self) -> QuerySet:
        """
        Return a `PageQuerySet` of items related to this page via the
        `PageRelatedPage` through model, and are suitable for display.
        The result is ordered to match that specified by editors using
        the 'page_related_pages' `InlinePanel`. In previews, draft pages
        are included so editors can link drafts to each other.
        """

        # NOTE: avoiding values_list() here for compatibility with preview
        # See: https://github.com/wagtail/django-modelcluster/issues/30
        ordered_page_pks = tuple(item.page_id for item in self.page_related_pages.all())
        pages = Page.objects.public().specific()
        if not getattr(self, "_is_preview", False):
            pages = pages.live()
        return order_by_pk_position(
            pages,
            pks=ordered_page_pks,
            exclude_non_matches=True,
        )

    @property
    def plain_introduction(self):
        """
        This property returns a plain text representation of a model's 'introduction' field.

        If 'introduction' is a RichTextField, the method uses BeautifulSoup to filter and parse
        the rich text content, returning the plain text. If 'introduction' is a standard TextField
        or if it doesn't exist, the method returns the original text or an empty string.

        Returns:
            str: Plain text representation of the 'introduction' field or none if the field
            doesn't exist or is blank.
        """
        try:
            introduction_field = self._meta.get_field("introduction")
        except FieldDoesNotExist:
            pass
        else:
            introduction_value = getattr(self, "introduction", None)
            if introduction_value:
                if isinstance(introduction_field, RichTextField):
                    soup = BeautifulSoup(expand_db_html(introduction_value), "html.parser")
                    return soup.text
                else:
                    return introduction_value

    def serve_preview(self, request, *args, **kwargs):
        self._is_preview = True
        return super().serve_preview(request, *args, **kwargs)

    def get_context(self, request):
        context = super().get_context(request)
        context.update(get_newsletter_context(request))
        return context


BasePage._meta.get_field("seo_title").verbose_name = "Title tag"
BasePage._meta.get_field("search_description").verbose_name = "Meta description"
