# -*- coding: utf-8 -*-
import os
from os import path

# import re
# import pprint
from django.utils.translation import gettext_lazy as _


BASE_DIR = path.dirname(path.abspath(__file__))

SITE_NAME = "neubauer"
SITE_ID = 1

SITE_ROOT = os.path.dirname(os.path.realpath(__file__))
gettext = lambda s: s

DATE_FORMAT = "d.m.Y"
DATETIME_FORMAT = "d.m.Y H:i:s"
FIXTURE_DIRS = "fixtures"

ADMINS = (("Roland Kainbacher", "roland@kainbacher.io"),)

MANAGERS = ADMINS

SEND_BROKEN_LINK_EMAILS = False

THUMBNAIL_BASEDIR = "thumbs"
THUMBNAIL_QUALITY = 95
# THUMBNAIL_EXTENSION = 'png'
THUMBNAIL_PROCESSORS = (
    "easy_thumbnails.processors.colorspace",
    "easy_thumbnails.processors.autocrop",
    # 'easy_thumbnails.processors.scale_and_crop',
    "filer.thumbnail_processors.scale_and_crop_with_subject_location",
    "easy_thumbnails.processors.filters",
    # 'main.processors.blur_processor',
)
THUMBNAIL_ALIASES = {
    "": {
        "image_name": {
            "size": (600, 0),
            "crop": "True",
            "upscale": "True",
        },
    },
}

TIME_ZONE = "Europe/Vienna"
LANGUAGE_CODE = "de"
WEEK_START_DAY = 1
LANGUAGES = (
    ("de", gettext("DE")),
    # ('en', gettext('EN')),
    # ('fr', gettext('FR')),
)
USE_I18N = True

# Keep 32-bit integer primary keys for existing tables.
DEFAULT_AUTO_FIELD = "django.db.models.AutoField"
# USE_TZ = True


MEDIA_ROOT = BASE_DIR + "/../public/media/"
MEDIA_URL = "/media/"

STATIC_ROOT = BASE_DIR + "/../public/static/"
STATIC_URL = "/static/"

STATICFILES_FINDERS = (
    "django.contrib.staticfiles.finders.FileSystemFinder",
    "django.contrib.staticfiles.finders.AppDirectoriesFinder",
    "compressor.finders.CompressorFinder",
)

STATICFILES_DIRS = (os.path.join(BASE_DIR, "static"),)

MIDDLEWARE = (
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.contrib.sites.middleware.CurrentSiteMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "cms.middleware.language.LanguageCookieMiddleware",
    "cms.middleware.user.CurrentUserMiddleware",
    "cms.middleware.page.CurrentPageMiddleware",
    "cms.middleware.utils.ApphookReloadMiddleware",
    "cms.middleware.toolbar.ToolbarMiddleware",
    "common.middleware.HiddenPageMiddleware",
)

ROOT_URLCONF = "neubauer.urls"

IP_PATH = SITE_ROOT + "/data/"

INSTALLED_APPS = (
    "djangocms_admin_style",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.humanize",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.sites",
    "django.contrib.sitemaps",
    "django.contrib.staticfiles",
    "django.contrib.messages",
    "django_extensions",
    "compressor",
    "djangocms_text",
    "mptt",
    "cms",
    "treebeard",
    "menus",
    "sekizai",
    "parler",
    "django_recaptcha",
    "filer",
    "easy_thumbnails",
    "common",
    "column",
    "spacer",
    "djangocms_link",
    "djangocms_picture",
    "djangocms_alias",
    "hero",
    "card",
    "contact",
    "badge",
    "mailform",
    "team",
    "formappointment",
    "infobox",
    "gallery",
    # 'djangocms_googlemap',
    # 'djangocms_inherit',
    # 'djangocms_snippet',
)

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [
            os.path.join(BASE_DIR, "templates"),
        ],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.contrib.auth.context_processors.auth",
                "django.template.context_processors.debug",
                "django.template.context_processors.i18n",
                "django.template.context_processors.media",
                "django.template.context_processors.request",
                "django.template.context_processors.static",
                "django.template.context_processors.tz",
                "django.contrib.messages.context_processors.messages",
                "cms.context_processors.cms_settings",
                "sekizai.context_processors.sekizai",
            ],
        },
    },
]

PROJECT_DIR = os.path.abspath(os.path.dirname(__file__))

# common non-application specific translations for Caruso project.
LOCALE_PATHS = (PROJECT_DIR + "/locale",)

# CMS
CMS_TEMPLATES = (("standard.html", "Template Standard"),)

CMS_PLACEHOLDER_CONF = {
    "content": {
        "name": gettext("Content"),
    },
    "footer_column_1": {
        "name": gettext("Footer Column 1"),
    },
    "footer_column_2": {
        "name": gettext("Footer Column 2"),
    },
    "footer_column_3": {
        "name": gettext("Footer Column 3"),
    },
    "footer_column_4": {
        "name": gettext("Footer Column 4"),
    },
    "footer_column_5": {
        "name": gettext("Footer Column 5"),
    },
    "footer_line": {
        "name": gettext("Footer Line"),
    },
}

CMS_CONFIRM_VERSION4 = True
# Frontend toolbar login via ?edit, as in django CMS 3 (CMS 5 default: ?toolbar_on)
CMS_TOOLBAR_URL__ENABLE = "edit"
# The CMS toolbar opens admin pages in iframes (sideframe, modals); Django's default is DENY.
X_FRAME_OPTIONS = "SAMEORIGIN"
# "Login required" CMS pages (the former unpublished pages) answer 404 for visitors,
# see common.middleware.HiddenPageMiddleware.
LOGIN_URL = "/admin/login/"
# CMS_PERMISSION = True

CMS_LANGUAGES = {
    1: [
        {
            "code": "de",
            "name": gettext("Deutsch"),
            "public": True,
        },
        # {
        #     'code': 'en',
        #     'name': gettext('English'),
        #     # 'fallbacks': ['en'],
        #     'public': True,
        #     # 'hide_untranslated': True,
        #     # 'redirect_on_fallback':False,
        # },
    ],
    "default": {
        # 'fallbacks': ['en'],
        # 'redirect_on_fallback': True,
        "public": False,
        "hide_untranslated": True,
    },
}

DJANGOCMS_LINK_TEMPLATES = [
    ("button", _("Button")),
]

# Text plugin (djangocms-text): keep classes used by existing content (prehaeder, lead, ...).
TEXT_ADDITIONAL_ATTRIBUTES = {"*": {"class", "style"}}

TEXT_EDITOR_SETTINGS = {
    # Styles from the former CKEditor "Styles" menu, used by existing content.
    "inlineStyles": [
        {"name": "Pre Header", "element": "span", "attributes": {"class": "prehaeder"}},
        {"name": "Span: Überschrift 1", "element": "span", "attributes": {"class": "h1"}},
        {"name": "Span: Überschrift 2", "element": "span", "attributes": {"class": "h2"}},
        {"name": "Span: Überschrift 3", "element": "span", "attributes": {"class": "h3"}},
        {"name": "Text groß", "element": "span", "attributes": {"class": "lead"}},
        {"name": "Text klein", "element": "span", "attributes": {"class": "small"}},
    ],
}

# Third-party SCSS formerly installed via bower now lives in
# neubauer/static/vendor/ (bootstrap 5.0.1, css-hamburgers 1.2.1).

# wieder aktivieren
TEST_RUNNER = "django.test.runner.DiscoverRunner"

WSGI_APPLICATION = "neubauer.wsgi.application"

FORCE_SCRIPT_NAME = ""

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# TLS ends at the hosting front proxy, so Django sees plain http behind it and
# would reject the browser's https Origin header on every POST (login, forms).
CSRF_TRUSTED_ORIGINS = [
    "https://www.dr-neubauer.at",
    "https://dr-neubauer.at",
]

from .settings_local import *

if DEBUG:
    # Cookies ignore the port: other local Django projects on localhost would
    # overwrite "sessionid" and log you out here. Live keeps the default names.
    SESSION_COOKIE_NAME = "neubauer_sessionid"
    CSRF_COOKIE_NAME = "neubauer_csrftoken"
