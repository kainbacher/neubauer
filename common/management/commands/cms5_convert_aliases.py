"""Finish the django CMS 5 upgrade after `manage.py migrate` (see cms5_prepare).

1. Convert the CMS 3 static placeholders kept by cms5_prepare (table
   cms5_static_placeholder) to static aliases with the same code, used in the
   templates with {% static_alias "code" %}.
2. Convert the CMS 3 alias plugins (table cms_aliaspluginmodel, left behind
   by the migrations) to djangocms-alias: every aliased plugin is moved with
   its children into a new Alias and replaced by an Alias plugin in place;
   the old alias plugins become Alias plugins pointing to it.
3. Delete plugins whose type no longer exists or that have no data row.
4. Drop the obsolete tables cms_aliaspluginmodel, cms_placeholderreference
   and cms5_static_placeholder.
"""
from django.contrib.sites.models import Site
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from cms.models import CMSPlugin, Placeholder
from cms.plugin_pool import plugin_pool
from djangocms_alias.constants import DEFAULT_STATIC_ALIAS_CATEGORY_NAME
from djangocms_alias.models import Alias, AliasContent, AliasPlugin, Category

CATEGORY_NAME = 'Inhalte'
OBSOLETE_TABLES = ('cms_aliaspluginmodel', 'cms_placeholderreference', 'cms5_static_placeholder')


class Rollback(Exception):
    pass


class Command(BaseCommand):
    help = 'Convert CMS 3 alias plugins to djangocms-alias and clean up after migrating to django CMS 5.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--name', help='Name of the alias (only if all CMS 3 aliases share one target). '
                           'Default: the title of the aliased plugin, else of the page it is on.',
        )
        parser.add_argument('--dry-run', action='store_true', help='Roll back all changes at the end.')

    def handle(self, *args, name, dry_run, **options):
        self.name = name
        with connection.cursor() as cursor:
            page_columns = {col.name for col in connection.introspection.get_table_description(cursor, 'cms_page')}
        if 'publisher_is_draft' in page_columns:
            raise CommandError('The database is not migrated yet: run cms5_prepare and migrate first.')
        try:
            with transaction.atomic():
                self.convert_static_placeholders()
                self.convert_aliases()
                self.delete_broken_plugins()
                if dry_run:
                    raise Rollback
        except Rollback:
            self.stdout.write(self.style.WARNING('Dry run: all changes rolled back.'))
            return
        # Outside the transaction: Postgres refuses DROP TABLE while deferred FK checks are pending.
        with connection.cursor() as cursor:
            for table in OBSOLETE_TABLES:
                if table in connection.introspection.table_names(cursor):
                    cursor.execute('DROP TABLE %s' % table)
                    self.stdout.write('  dropped table %s' % table)
        self.stdout.write(self.style.SUCCESS('Done.'))

    def convert_static_placeholders(self):
        if 'cms5_static_placeholder' not in connection.introspection.table_names():
            self.stdout.write('No table cms5_static_placeholder, no static placeholders to convert.')
            return
        with connection.cursor() as cursor:
            cursor.execute('SELECT code, placeholder_id FROM cms5_static_placeholder ORDER BY code')
            rows = cursor.fetchall()
            cursor.execute('DELETE FROM cms5_static_placeholder')
        for code, placeholder_id in rows:
            old = Placeholder.objects.get(pk=placeholder_id)
            alias, _ = Alias.objects.get_or_create(
                static_code=code, site=None,
                defaults={'category': self.category(None, DEFAULT_STATIC_ALIAS_CATEGORY_NAME),
                          'creation_method': Alias.CREATION_BY_TEMPLATE},
            )
            count = 0
            for language in sorted(set(old.cmsplugin_set.values_list('language', flat=True))):
                content = alias.contents.filter(language=language).first()
                if content is None:
                    content = AliasContent.objects.create(alias=alias, name=code, language=language)
                if content.placeholder.cmsplugin_set.exists():
                    raise CommandError('Static alias %s (%s) already has content.' % (code, language))
                count += old.cmsplugin_set.filter(language=language).update(placeholder=content.placeholder)
            old.delete()
            self.stdout.write('  static alias "%s": %d plugins moved' % (code, count))

    def convert_aliases(self):
        if 'cms_aliaspluginmodel' not in connection.introspection.table_names():
            self.stdout.write('No CMS 3 alias table, nothing to convert.')
            return
        with connection.cursor() as cursor:
            cursor.execute('SELECT cmsplugin_ptr_id, plugin_id, alias_placeholder_id FROM cms_aliaspluginmodel')
            rows = cursor.fetchall()
            if any(placeholder_id for _, _, placeholder_id in rows):
                raise CommandError('Placeholder aliases are not supported.')
            # Remove the old rows first: they reference the plugins that get moved.
            cursor.execute('DELETE FROM cms_aliaspluginmodel')

        targets = {}
        for alias_plugin_id, target_id, _ in rows:
            targets.setdefault(target_id, []).append(alias_plugin_id)
        if self.name and len(targets) > 1:
            raise CommandError('--name needs exactly one alias target, found %d.' % len(targets))
        site = Site.objects.get_current()
        for target_id, alias_plugin_ids in targets.items():
            target = CMSPlugin.objects.get(pk=target_id)
            source = target.placeholder.source
            page_title = getattr(source, 'title', str(source))
            instance = target.get_plugin_instance()[0]
            alias_name = self.name or getattr(instance, 'title', None) or page_title
            alias = Alias.objects.create(category=self.category(target.language), site=site)
            content = AliasContent.objects.create(alias=alias, name=alias_name, language=target.language)
            subtree = 1 + len(target._get_descendants_ids())
            new_plugin = content.populate(replaced_plugin=target)
            with connection.cursor() as cursor:
                for plugin_id in alias_plugin_ids:
                    cursor.execute(
                        'INSERT INTO djangocms_alias_aliasplugin (cmsplugin_ptr_id, alias_id, template) '
                        'VALUES (%s, %s, %s)',
                        [plugin_id, alias.pk, 'default'],
                    )
                cursor.execute("UPDATE cms_cmsplugin SET plugin_type = 'Alias' WHERE id = ANY(%s)", [alias_plugin_ids])
            assert AliasPlugin.objects.filter(alias=alias).count() == len(alias_plugin_ids) + 1
            self.stdout.write(
                '  alias "%s": %d plugins moved from "%s" (replaced by alias plugin %s), %d alias plugins converted'
                % (alias_name, subtree, page_title, new_plugin.pk, len(alias_plugin_ids))
            )

    def category(self, language, name=CATEGORY_NAME):
        category = Category.objects.filter(translations__name=name).first()
        if category is None:
            category = Category()
            if language:
                category.set_current_language(language)
            category.name = name
            category.save()
        return category

    def delete_broken_plugins(self):
        known = {plugin.__name__ for plugin in plugin_pool.get_all_plugins()}
        for plugin in CMSPlugin.objects.order_by('-pk'):
            if plugin.plugin_type not in known:
                reason = 'unknown plugin type'
            elif plugin.get_plugin_instance()[0] is None:
                reason = 'no plugin data'
            else:
                continue
            self.stdout.write('  deleted %s #%s on %s (%s)' % (
                plugin.plugin_type, plugin.pk, plugin.placeholder.source if plugin.placeholder else '-', reason))
            plugin.delete()
