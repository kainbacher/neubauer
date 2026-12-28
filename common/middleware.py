from django.conf import settings
from django.http import Http404
from django.views.defaults import page_not_found


class HiddenPageMiddleware:
    """Answer 404 instead of the login redirect for "login required" CMS pages.

    django CMS 5 without versioning has no unpublished pages. Pages that
    should stay offline are marked "login required" (page settings); visitors
    then see the same 404 as for an unpublished page in django CMS 3, while
    logged-in editors can still open and edit them.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if (
            response.status_code == 302
            and not request.user.is_authenticated
            and response.get('Location', '').startswith(settings.LOGIN_URL)
        ):
            page = getattr(request, 'current_page', None)
            if page and page.login_required:
                return page_not_found(request, Http404())
        return response
