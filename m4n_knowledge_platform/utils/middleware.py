from django.conf import settings
from django.http import HttpResponsePermanentRedirect


class CanonicalHostRedirectMiddleware:
    """Redirects requests to the hosts in REDIRECT_HOSTS to CANONICAL_HOST, keeping the path and query."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if settings.CANONICAL_HOST and request.get_host().split(":")[0].lower() in settings.REDIRECT_HOSTS:
            return HttpResponsePermanentRedirect(f"https://{settings.CANONICAL_HOST}{request.get_full_path()}")
        return self.get_response(request)
