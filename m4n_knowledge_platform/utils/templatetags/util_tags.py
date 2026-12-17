import html
import re
from typing import Optional

from django import template
from django.template.defaultfilters import slugify
from django.utils.html import escape, format_html, strip_tags
from django.utils.safestring import mark_safe
from django.utils.text import Truncator
from django.db.models import Model
from django.http.request import QueryDict
from wagtail.rich_text import expand_db_html

register = template.Library()

MODE_ADD = "__add"
MODE_REMOVE = "__remove"
MODE_TOGGLE = "__toggle"


@register.simple_tag
def format_heading_id(text, id) -> str:
    """Generate Unique IDs for page headings"""

    # Join slugified text and truncated ID
    if id != "":
        # Get the first 8 characters of the ID
        truncated_id = id[:8]
        formatted_text = f"{slugify(text)}-{truncated_id}"
    else:
        formatted_text = f"{slugify(text)}"

    return formatted_text

# Table of contents
@register.filter(name="table_of_contents_array")
def table_of_contents_array(streamfield_content):
    h2_blocks = [(block.value['heading'],
        format_heading_id(block.value['heading'], block.id))
        for block in streamfield_content if block.block_type == "section"]

    return h2_blocks

@register.simple_tag(takes_context=True)
def query_transform(context, **kwargs):
    query = context["request"].GET.copy()

    for k, v in kwargs.items():
        if v is None:
            query.pop(k, None)
        else:
            query[k] = v

    return query.urlencode()

@register.simple_tag(takes_context=True)
def querystring_modify(
    context, base=None, remove_blanks=False, remove_utm=True, **kwargs
):
    """
    Renders a URL and IRI encoded querystring (e.g. "q=Hello%20World&amp;category=1") that is safe to include in links.
    The querystring for the current request (``request.GET``) is used as a base by default, or an alternative
    ``QueryDict``, ``dict`` or querystring value can be provided as the first argument. The base value can be modified
    by providing any number of additional key/value pairs. ``None`` values are discounted automatically, and blank
    values can be optionally discounted by specifying ``remove_blanks=True``.

    When specifying key/value pairs, any keys that do not already exist in the base value will be added, and those
    that do will have their value replaced. Specifying a value of ``None`` for an existing item will result in it being
    discounted. For example, if the querystring for the current request were "foo=ORIGINALFOOVAL&bar=ORIGINALBARVAL",
    but you wanted to:

    * Change the value of "foo" to "NEWFOOVAL"
    * Remove "bar"
    * Add a new "baz" item with the value `1`

    You could do so using the following:

    ```


    ```

    The output of the above would be "?foo=NEWFOOVAL&amp;baz=1".

    Values can be strings, booleans, integers or references to other variables in the current context.
    For example, if the tag were being used to generate pagination links, where the page number
    was a variable named ``page_num``, you could reference that value like so:

    ```


    ```

    You can also specify more than one value for a key by providing an iterable as a value. For example, if the context
    contained a variable ``tag_list``, which was list of 'tag' values (```['tag1', 'tag2', 'tag3']```), you include all
    of those values by referencing the list value. For example:

    ```


    ```

    The output of the above would be "?tags=tag1&amp;tags=tag2&amp;tags=tag3" (plus whatever other values were in the
    base value).

    And finally, if there are potentially multiple values for a specific parameter,
    and you only want to add or remove a single one, you can add '__add' or '__remove'
    to the variable name in your list of modifier kwargs.

    For example, if the querystring was "tags=tag1&amp;tags=tag2&amp;tags=tag3", and you wanted to remove 'tag2', you
    could do:

    ```


    ```

    Which would output: "?tags=tag1&amp;tags=tag3"

    Or, if you wanted to add a new 'tagNew' value to that same parameter, you could do:

    ```


    ```

    Which would output: "?tags=tag1&amp;tags=tag2&amp;tags=tag3&amp;tags=tagNew"

    Similarly, if you're unsure whether the value is present or not, and would like to remove it if it is,
    or add it if it is not, you can also use the '__toggle' option. For example:

    ```


    ```

    You can add as many modifiers to the same tag as you need to, with any
    combination of modifiers at once. For example, the following is perfectly valid:

    ```


    ```

    Modifiers always fail gracefully if the value you're trying to add is already
    present, or a value you're trying to remove is not, or the named parameter isn't
    present at all.
    """
    querydict = get_base_querydict(context, base)
    for key, value in kwargs.items():

        if isinstance(value, Model):
            value = str(value.pk)
        elif not hasattr(value, "__iter__"):
            value = str(value)

        if key.endswith(MODE_TOGGLE):
            key = key[: -len(MODE_TOGGLE)]
            values = set(querydict.getlist(key))  # type:ignore reportGeneralTypeIssues
            if value in values:
                values.remove(value)
            else:
                values.add(value)
                querydict.setlist(key, list(values))

        elif key.endswith(MODE_ADD):
            key = key[: -len(MODE_ADD)]
            values = set(querydict.getlist(key))  # type:ignore reportGeneralTypeIssues
            if value not in values:
                values.add(value)
                querydict.setlist(key, list(values))

        elif key.endswith(MODE_REMOVE):
            key = key[: -len(MODE_REMOVE)]
            values = set(querydict.getlist(key))  # type:ignore reportGeneralTypeIssues
            if value in values:
                values.remove(value)
                assert hasattr(querydict, "set_list")
                querydict.setlist(key, list(values))

        elif value is None:
            querydict.pop(key, None)
        else:
            if isinstance(value, (str, bytes)):
                querydict[key] = value
            elif hasattr(value, "__iter__") and hasattr(querydict, "setlist"):
                querydict.setlist(key, list(value))

    clean_querydict(querydict, remove_blanks, remove_utm)

    return f"?{querydict.urlencode()}"


def get_base_querydict(context, base):
    if base is None and "request" in context:
        return context["request"].GET.copy()
    if isinstance(base, QueryDict):
        return base.copy()
    if isinstance(base, dict):
        return QueryDict.fromkeys(base, mutable=True)
    if isinstance(base, str):
        return QueryDict(base, mutable=True)
    # request not present or base value unsupported
    return QueryDict("", mutable=True)


def clean_querydict(querydict, remove_blanks=False, remove_utm=True):
    remove_vals: set[Optional[str]] = {None}

    if remove_blanks:
        remove_vals.add("")

    if remove_utm:
        for key in querydict.keys():
            if key.lower().startswith("utm_"):
                querydict.pop(key)

    for key, values in querydict.lists():
        cleaned_values = [v for v in values if v not in remove_vals]
        if cleaned_values:
            querydict.setlist(key, cleaned_values)
        else:
            del querydict[key]

@register.filter
def get_item(mapping, key):
    return mapping.get(key) if mapping else None


@register.filter
def inline_richtext(value):
    # Render the richtext as normal, then collapse all paragraphs into one, separated by spaces.
    if not value:
        return ""
    html = str(expand_db_html(value)).strip()
    html = re.sub(r'</p>\s*<p[^>]*>', ' ', html)
    html = re.sub(r'^<p[^>]*>|</p>$', '', html.strip())
    return mark_safe(html.strip())


# Glossary terms written as "Full name [ACRONYM]"
TERM_ACRONYM_RE = re.compile(r"^(?P<name>.+?)\s*\[(?P<acronym>[^\]]+)\]\s*$")


def load_term_acronyms():
    from wagtailterms.models import Term

    acronyms = {}
    for term in Term.objects.filter(live=True, term__contains="["):
        match = TERM_ACRONYM_RE.match(term.term)
        if match:
            acronyms[match["acronym"]] = format_html(
                '<strong>{}</strong><br><span class="font-normal">{}</span>',
                match["name"],
                html.unescape(strip_tags(term.definition)).strip(),
            )
    return acronyms


def get_term_acronyms(context):
    """Glossary acronyms and their tooltip content, loaded once per request."""
    # Cached on the request, as render_context isn't shared with included templates
    request = context.get("request")
    if request is None:
        return load_term_acronyms()
    if not hasattr(request, "_term_acronyms"):
        request._term_acronyms = load_term_acronyms()
    return request._term_acronyms


@register.simple_tag(takes_context=True)
def term_tooltips(context, text):
    """Escape the text and add a tooltip with the glossary definition to the acronyms in it, eg. CGD."""
    acronyms = get_term_acronyms(context)
    text = escape(text)
    if not acronyms:
        return mark_safe(text)

    pattern = r"\b(" + "|".join(re.escape(acronym) for acronym in sorted(acronyms, key=len, reverse=True)) + r")\b"

    def add_tooltip(match):
        return (
            '<abbr class="no-underline cursor-help border-b border-dotted border-current" tabindex="0" '
            f'data-tippy-content="{escape(acronyms[match[1]])}">{match[1]}</abbr>'
        )

    return mark_safe(re.sub(pattern, add_tooltip, text))


def get_page_social_image(page):
    for name in ("social_image", "listing_image", "hero_image"):
        if image := getattr(page, name, None):
            return image
    # Captioned image StreamField of articles and cases
    stream = getattr(page, "image", None)
    if stream and hasattr(stream, "__iter__") and len(stream):
        return stream[0].value.get("image")
    return None


@register.inclusion_tag("components/social-meta.html", takes_context=True)
def social_meta(context):
    """Open Graph and Twitter card tags of the page, for link previews."""
    from wagtail.models import Site

    from m4n_knowledge_platform.utils.models import SocialMediaSettings

    request = context.get("request")
    page = context.get("page")
    if request is None or not hasattr(page, "title"):
        return {}

    site = Site.find_for_request(request)
    settings = SocialMediaSettings.load(request_or_site=request)
    description = (
        getattr(page, "search_description", "")
        or getattr(page, "social_text", "")
        or getattr(page, "listing_summary", "")
        or Truncator(getattr(page, "plain_introduction", "") or "").words(40)
        or settings.default_sharing_text
    )
    image = get_page_social_image(page) or settings.default_sharing_image
    rendition = image.get_rendition("fill-1200x630|format-jpeg") if image else None

    from m4n_knowledge_platform.news.models import ArticlePage

    return {
        "title": getattr(page, "seo_title", "") or page.title,
        "description": " ".join(description.split()),
        "url": request.build_absolute_uri(request.path),
        "type": "article" if isinstance(page, ArticlePage) else "website",
        "site_name": site.site_name if site else "",
        "image_url": request.build_absolute_uri(rendition.url) if rendition else "",
        "image_width": rendition.width if rendition else None,
        "image_height": rendition.height if rendition else None,
        "image_alt": rendition.alt if rendition else "",
    }
