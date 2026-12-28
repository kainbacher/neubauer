# -*- coding: utf-8 -*-
from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, re_path
from django.contrib import admin
from django.contrib.sitemaps.views import sitemap
from django.views.generic import TemplateView
from cms.sitemaps import CMSSitemap

admin.autodiscover()

urlpatterns = []

sitemaps = {
    'cmspages': CMSSitemap,
    # 'appname': XXSitemap
}

if settings.DEBUG:
    urlpatterns += [
        re_path(r'^500/', TemplateView.as_view(template_name='500.html')),
        re_path(r'^404/', TemplateView.as_view(template_name='404.html')),
        re_path(r'^403/', TemplateView.as_view(template_name='403.html')),
    ]

urlpatterns += [
    re_path(r'^sitemap\.xml$', sitemap, {'sitemaps': sitemaps}, name='django.contrib.sitemaps.views.sitemap'),
    re_path(r'^robots\.txt$', TemplateView.as_view(template_name='robots.txt', content_type='text/plain')),
    re_path(r'^admin/', admin.site.urls),
    re_path(r'^', include('cms.urls')),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
