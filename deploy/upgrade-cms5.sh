#!/bin/bash
# One-time upgrade of the live site (s7.wservices.ch) to Django 5.2 / django CMS 5.1 on Python 3.11.
# Run on the server as beautyparlour:
#   deploy/upgrade-cms5.sh prepare    # no downtime: fetch code, build the new virtualenv
#   deploy/upgrade-cms5.sh cutover    # downtime: backup, migrate the database, switch gunicorn
#   deploy/upgrade-cms5.sh rollback   # back to the old code, database dump and virtualenv
set -euo pipefail

PROJECT=$HOME/neubauer
BRANCH=master
OLD_COMMIT=9dafd6f                                   # live code before the upgrade
OLD_VENV=$HOME/.virtualenvs/django-neubauer  # Python 3.9
NEW_VENV=$HOME/.virtualenvs/django-neubauer-cms5
INIT=$HOME/init/neubauer
DB=beautyparlour_neubauer
DB_USER=beautyparlour
BACKUP_DIR=$PROJECT/maintenance
STAMP_FILE=$BACKUP_DIR/cms5-upgrade-backup.txt

cd "$PROJECT"
manage() { "$NEW_VENV/bin/python" manage.py "$@"; }

prepare() {
    git fetch origin
    if [ ! -x "$NEW_VENV/bin/python" ]; then
        python3.11 -m venv "$NEW_VENV"
    fi
    "$NEW_VENV/bin/pip" install --upgrade pip
    git show "origin/$BRANCH:requirements.txt" > /tmp/neubauer-requirements.txt
    "$NEW_VENV/bin/pip" install -r /tmp/neubauer-requirements.txt
    echo "New virtualenv ready: $NEW_VENV"
}

cutover() {
    test -x "$NEW_VENV/bin/gunicorn" || { echo "Run prepare first."; exit 1; }
    mkdir -p "$BACKUP_DIR"
    "$INIT" stop
    sleep 3  # gunicorn needs a moment; an immediate start aborts with "is running"
    dump=$BACKUP_DIR/$DB-before-cms5-$(date +%Y%m%d-%H%M).dump
    pg_dump -Fc --no-owner --no-acl -U "$DB_USER" "$DB" > "$dump"
    cp "$INIT" "$INIT.py39"
    echo "$dump" > "$STAMP_FILE"
    echo "Database backup: $dump"

    trap 'echo "FAILED - the site is stopped. Fix the problem and rerun, or run: $0 rollback"' ERR
    git checkout "$BRANCH"
    git pull --ff-only origin "$BRANCH"
    manage check
    manage cms5_prepare
    manage migrate --noinput
    manage cms5_convert_aliases
    manage collectstatic --noinput

    sed -i "s|^DAEMON=.*|DAEMON=$NEW_VENV/bin/gunicorn|" "$INIT"
    "$INIT" start
    echo "Done. Check the site; on problems run: $0 rollback"
}

rollback() {
    dump=$(cat "$STAMP_FILE")
    "$INIT" stop || true
    sleep 3
    git checkout "$OLD_COMMIT"
    # Drop every table (the new CMS 5 tables as well), then restore the dump.
    psql -U "$DB_USER" -d "$DB" -Atc \
        "SELECT 'DROP TABLE IF EXISTS \"' || tablename || '\" CASCADE;' FROM pg_tables
         WHERE schemaname = 'public' AND tableowner = current_user" | PGOPTIONS="-c client_min_messages=warning" psql -U "$DB_USER" -d "$DB" -q
    pg_restore --no-owner --no-acl -U "$DB_USER" -d "$DB" "$dump"
    cp "$INIT.py39" "$INIT"
    "$INIT" start
    echo "Rolled back to $OLD_COMMIT with database $dump (detached HEAD, git checkout master later)."
}

case "${1:-}" in
    prepare) prepare ;;
    cutover) cutover ;;
    rollback) rollback ;;
    *) echo "Usage: $0 prepare|cutover|rollback"; exit 1 ;;
esac
