from django.db import models
from modelcluster.models import ClusterableModel
from wagtail import blocks
from wagtail.admin.panels import FieldPanel, MultiFieldPanel
from wagtail.contrib.settings.models import BaseSiteSetting, register_setting
from wagtail.fields import StreamField
from wagtail.snippets.blocks import SnippetChooserBlock

from m4n_knowledge_platform.utils.blocks import ExternalLinkBlock, InternalLinkBlock, LinkStreamBlock
from m4n_knowledge_platform.knowledgeplatform.models import KnowledgeHubSearchPage

@register_setting(icon="list-ul")
class NavigationSettings(BaseSiteSetting, ClusterableModel):
    primary_navigation = StreamField(
        [
            ("link", InternalLinkBlock(label="Internal link")),
            ("external_link", ExternalLinkBlock(label="External link")),
        ],
        blank=True,
        help_text="Main site navigation. External links open in a new tab and are marked with an arrow.",

    )
    footer_navigation = StreamField(
        [("link_section", blocks.StructBlock([
                ("section_heading", blocks.CharBlock()),
                ("links", LinkStreamBlock(
                    label = "Links",
                    max_num = None
                )),
            ]))
        ],
        blank=True,
    )

    search_page = models.ForeignKey(
        KnowledgeHubSearchPage,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    panels = [
        FieldPanel("primary_navigation"),
        FieldPanel("footer_navigation"),
        FieldPanel("search_page"),
    ]
