"""Prepare a django CMS 3.11 database for the django CMS 5 migrations.

django CMS 3 keeps two copies of every published page: the draft and the
public (live) version. django CMS 4/5 have a single page per tree node, and
their migrations simply drop the publisher fields. This command therefore
has to run with the new code base *before* `manage.py migrate`. It works on
the old schema with raw SQL:

1. Write the unpublished draft changes to a report (they are discarded).
2. Point every foreign key that targets a draft page to its public page,
   and every CMS 3 alias that targets a draft plugin to its public copy.
3. Delete the draft pages with their titles, placeholders and plugins.
4. Turn the public pages into the single remaining pages. Of unpublished
   pages the draft is kept instead (their public copy is stale or empty) and
   marked "login required": django CMS 5 without versioning has no
   unpublished state, so this hides them from visitors, menus and sitemap.
5. Keep the public version of every static placeholder with content and
   remember it in the table cms5_static_placeholder; cms5_convert_aliases
   turns these into static aliases. Empty static placeholders are deleted.

Afterwards run `manage.py migrate` and `manage.py cms5_convert_aliases`.
"""
import os
from collections import defaultdict

from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

# Plugin tables with a text worth keeping in the report of discarded drafts.
REPORT_TEXT_COLUMNS = {
    'TextPlugin': ('djangocms_text_ckeditor_text', 'body'),
    'BadgePlugin': ('badge_badge', 'subtitle'),
    'LinkPlugin': ('djangocms_link_link', 'name'),
}


class Rollback(Exception):
    pass


class Command(BaseCommand):
    help = 'Prepare the django CMS 3 database for the django CMS 5 migrations (run before migrate).'

    def add_arguments(self, parser):
        parser.add_argument(
            '--report', default='maintenance/cms5-upgrade/cms3-unpublished-drafts.txt',
            help='File for the discarded unpublished draft changes.',
        )
        parser.add_argument('--dry-run', action='store_true', help='Roll back all changes at the end.')

    def handle(self, *args, report, dry_run, **options):
        self.cursor = connection.cursor()
        if 'publisher_is_draft' not in self.columns('cms_page'):
            raise CommandError('cms_page has no publisher_is_draft column: the database is already migrated.')
        try:
            with transaction.atomic():
                self.prepare(report)
                if dry_run:
                    raise Rollback
        except Rollback:
            self.stdout.write(self.style.WARNING('Dry run: all changes rolled back.'))
        else:
            self.stdout.write(self.style.SUCCESS('Done. Next: manage.py migrate, then manage.py cms5_convert_aliases.'))

    # Helpers

    def columns(self, table):
        return {col.name for col in connection.introspection.get_table_description(self.cursor, table)}

    def query(self, sql, params=None):
        self.cursor.execute(sql, params or [])
        return self.cursor.fetchall()

    def foreign_keys_to(self, table):
        """(table, column, referenced column) for every foreign key that references `table`."""
        return self.query(
            """
            SELECT cl.relname, a.attname, ra.attname
            FROM pg_constraint c
            JOIN pg_class cl ON cl.oid = c.conrelid
            JOIN pg_class ref ON ref.oid = c.confrelid
            JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = c.conkey[1]
            JOIN pg_attribute ra ON ra.attrelid = c.confrelid AND ra.attnum = c.confkey[1]
            WHERE c.contype = 'f' AND ref.relname = %s
            """,
            [table],
        )

    def delete_where(self, table, column, values):
        """Delete rows of `table` with `column` in `values`, and recursively every row that references them."""
        if not values:
            return 0
        for ref_table, ref_column, referenced in self.foreign_keys_to(table):
            if (ref_table, ref_column) == (table, column):
                continue
            keys = [row[0] for row in self.query(
                'SELECT %s FROM %s WHERE %s = ANY(%%s)' % (referenced, table, column), [values]
            )]
            self.delete_where(ref_table, ref_column, keys)
        self.cursor.execute('DELETE FROM %s WHERE %s = ANY(%%s)' % (table, column), [values])
        return self.cursor.rowcount

    def log(self, message):
        self.stdout.write('  ' + message)

    # Steps

    def prepare(self, report):
        # Maps every page that gets deleted to the copy that is kept.
        pairs = dict(self.query(
            'SELECT id, publisher_public_id FROM cms_page WHERE publisher_is_draft AND publisher_public_id IS NOT NULL'
        ))
        if not pairs:
            raise CommandError('No published draft/public page pairs found: nothing to prepare.')
        # Without versioning every page is visible in django CMS 5: hide the unpublished ones behind a login.
        unpublished = self.query(
            """
            SELECT p.id, p.publisher_public_id, min(t.title) FROM cms_page p JOIN cms_title t ON t.page_id = p.id
            WHERE p.publisher_is_draft AND (
                p.publisher_public_id IS NULL
                OR NOT EXISTS (SELECT 1 FROM cms_title pt WHERE pt.page_id = p.publisher_public_id AND pt.published)
            )
            GROUP BY p.id, p.publisher_public_id ORDER BY 3
            """
        )
        hidden = []
        for draft_id, public_id, title in unpublished:
            hidden.append((draft_id, title))
            if public_id:
                # Keep the draft: delete the public copy instead.
                del pairs[draft_id]
                pairs[public_id] = draft_id
        drafts = list(pairs)
        self.stdout.write('%d draft/public page pairs, %d of them unpublished' % (len(pairs), len(unpublished)))

        self.write_report(report, drafts)
        draft_placeholders = [row[0] for row in self.query(
            'SELECT placeholder_id FROM cms_page_placeholders WHERE page_id = ANY(%s)', [drafts]
        )]
        draft_plugins = [row[0] for row in self.query(
            'SELECT id FROM cms_cmsplugin WHERE placeholder_id = ANY(%s)', [draft_placeholders]
        )]
        self.repoint_page_references(pairs)
        self.repoint_aliases(pairs, draft_plugins, draft_placeholders)
        self.delete_drafts(drafts, draft_placeholders, draft_plugins)
        self.keep_static_placeholders()
        if hidden:
            self.cursor.execute('UPDATE cms_page SET login_required = true WHERE id = ANY(%s)', [[row[0] for row in hidden]])
            self.log('%d unpublished pages kept as "login required": %s' % (
                len(hidden), ', '.join(row[1] for row in hidden)))

        remaining = self.query(
            'SELECT count(*), count(DISTINCT node_id), count(*) FILTER (WHERE NOT publisher_is_draft) FROM cms_page'
        )[0]
        assert remaining[0] == remaining[1] and not remaining[2], remaining
        # Check the deferred foreign keys now, so that a dry run finds violations as well.
        self.cursor.execute('SET CONSTRAINTS ALL IMMEDIATE')
        self.stdout.write('%d pages left, one per tree node' % remaining[0])

    def write_report(self, report, deleted_pages):
        dirty = self.query(
            """
            SELECT t.page_id, t.title, t.path FROM cms_title t
            WHERE t.publisher_is_draft AND t.publisher_state <> 0 AND t.page_id = ANY(%s) ORDER BY t.path
            """,
            [deleted_pages],
        )
        os.makedirs(os.path.dirname(report) or '.', exist_ok=True)
        with open(report, 'w') as fh:
            fh.write('Unpublished draft changes discarded during the django CMS 5 upgrade.\n')
            fh.write('The live version of each page was kept. Draft content below.\n\n')
            for page_id, title, path in dirty:
                fh.write('=' * 80 + '\n%s  (/%s)\n\n' % (title, path))
                plugins = self.query(
                    """
                    SELECT c.id, c.plugin_type, c.depth, ph.slot FROM cms_cmsplugin c
                    JOIN cms_placeholder ph ON ph.id = c.placeholder_id
                    JOIN cms_page_placeholders pp ON pp.placeholder_id = ph.id
                    WHERE pp.page_id = %s ORDER BY ph.slot, c.path
                    """,
                    [page_id],
                )
                for plugin_id, plugin_type, depth, slot in plugins:
                    indent = '  ' * (depth - 1)
                    fh.write('%s[%s] %s #%s\n' % (indent, slot, plugin_type, plugin_id))
                    if plugin_type in REPORT_TEXT_COLUMNS:
                        table, column = REPORT_TEXT_COLUMNS[plugin_type]
                        for (text,) in self.query(
                            'SELECT %s FROM %s WHERE cmsplugin_ptr_id = %%s' % (column, table), [plugin_id]
                        ):
                            if text:
                                fh.write('%s    %s\n' % (indent, text))
                fh.write('\n')
        self.log('report with %d unpublished drafts: %s' % (len(dirty), report))

    def repoint_page_references(self, pairs):
        handled = {('cms_page', 'publisher_public_id'), ('cms_title', 'page_id'), ('cms_page_placeholders', 'page_id')}
        for table, column, _ in self.foreign_keys_to('cms_page'):
            if (table, column) in handled:
                continue
            count = 0
            for draft_id, public_id in pairs.items():
                self.cursor.execute(
                    'UPDATE %s SET %s = %%s WHERE %s = %%s' % (table, column, column), [public_id, draft_id]
                )
                count += self.cursor.rowcount
            if count:
                self.log('%s.%s: %d references moved to the public page' % (table, column, count))

    def plugin_keys(self, page_ids):
        """Map (page, slot, positions of ancestors and self) -> plugin id for the given pages."""
        rows = self.query(
            """
            SELECT c.id, c.parent_id, c.position, c.plugin_type, ph.slot, pp.page_id FROM cms_cmsplugin c
            JOIN cms_placeholder ph ON ph.id = c.placeholder_id
            JOIN cms_page_placeholders pp ON pp.placeholder_id = ph.id
            WHERE pp.page_id = ANY(%s)
            """,
            [list(page_ids)],
        )
        by_id = {row[0]: row for row in rows}

        def chain(plugin_id):
            _, parent_id, position, plugin_type, _, _ = by_id[plugin_id]
            return (chain(parent_id) if parent_id else ()) + ((position, plugin_type),)

        return {plugin_id: (row[5], row[4], chain(plugin_id)) for plugin_id, row in by_id.items()}

    def repoint_aliases(self, pairs, draft_plugins, draft_placeholders):
        if 'cms_aliaspluginmodel' not in connection.introspection.table_names(self.cursor):
            return
        aliases = self.query('SELECT cmsplugin_ptr_id, plugin_id, alias_placeholder_id FROM cms_aliaspluginmodel')
        if any(placeholder_id for _, _, placeholder_id in aliases):
            raise CommandError('Placeholder aliases are not supported by cms5_convert_aliases.')
        draft_keys = self.plugin_keys(pairs.keys())
        public_by_key = {
            key: plugin_id for plugin_id, key in self.plugin_keys(pairs.values()).items()
        }
        moved = 0
        for alias_id, target_id, _ in aliases:
            if alias_id in draft_plugins or target_id not in draft_keys:
                continue
            page_id, slot, positions = draft_keys[target_id]
            public_target = public_by_key.get((pairs[page_id], slot, positions))
            if public_target is None:
                raise CommandError('Alias %s: no public copy of target plugin %s.' % (alias_id, target_id))
            self.cursor.execute(
                'UPDATE cms_aliaspluginmodel SET plugin_id = %s WHERE cmsplugin_ptr_id = %s', [public_target, alias_id]
            )
            moved += 1
        if moved:
            self.log('%d alias plugins now target the public plugin copy' % moved)

    def delete_drafts(self, drafts, draft_placeholders, draft_plugins):
        # Plugins with their subclass rows and everything else that hangs on them.
        self.delete_where('cms_cmsplugin', 'id', draft_plugins)
        self.log('%d draft plugins deleted' % len(draft_plugins))
        self.cursor.execute('DELETE FROM cms_page_placeholders WHERE page_id = ANY(%s)', [drafts])
        self.cursor.execute('DELETE FROM cms_placeholder WHERE id = ANY(%s)', [draft_placeholders])
        self.log('%d draft placeholders deleted' % self.cursor.rowcount)
        self.cursor.execute('UPDATE cms_title SET publisher_public_id = NULL')
        self.cursor.execute('DELETE FROM cms_title WHERE page_id = ANY(%s)', [drafts])
        self.cursor.execute('UPDATE cms_page SET publisher_public_id = NULL')
        self.cursor.execute('DELETE FROM cms_page WHERE id = ANY(%s)', [drafts])
        self.log('%d page copies deleted' % self.cursor.rowcount)
        self.cursor.execute('UPDATE cms_page SET publisher_is_draft = true')
        self.cursor.execute('UPDATE cms_title SET publisher_is_draft = true, publisher_state = 0')

    def keep_static_placeholders(self):
        rows = self.query('SELECT id, code, draft_id, public_id, dirty FROM cms_staticplaceholder ORDER BY code')
        self.cursor.execute('DROP TABLE IF EXISTS cms5_static_placeholder')
        self.cursor.execute('CREATE TABLE cms5_static_placeholder (code varchar(255) PRIMARY KEY, placeholder_id integer NOT NULL)')
        self.cursor.execute('DELETE FROM cms_staticplaceholder')
        kept, obsolete = [], []
        for _, code, draft_id, public_id, dirty in rows:
            obsolete.append(draft_id)
            if dirty:
                self.log('static placeholder %s has unpublished changes, they are discarded' % code)
            if self.query('SELECT 1 FROM cms_cmsplugin WHERE placeholder_id = %s LIMIT 1', [public_id]):
                self.cursor.execute('INSERT INTO cms5_static_placeholder VALUES (%s, %s)', [code, public_id])
                kept.append(code)
            else:
                obsolete.append(public_id)
        obsolete = [placeholder_id for placeholder_id in obsolete if placeholder_id]
        plugins = [row[0] for row in self.query(
            'SELECT id FROM cms_cmsplugin WHERE placeholder_id = ANY(%s)', [obsolete]
        )]
        self.delete_where('cms_cmsplugin', 'id', plugins)
        self.cursor.execute('DELETE FROM cms_placeholder WHERE id = ANY(%s)', [obsolete])
        if rows:
            self.log('%d static placeholders kept for conversion to static aliases: %s' % (len(kept), ', '.join(kept)))
