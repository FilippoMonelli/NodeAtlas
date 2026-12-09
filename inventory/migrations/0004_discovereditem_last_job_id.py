"""
The inventory stops depending on the scan app: the last scan that saw a discovered item is a plain id
(last_job_id) instead of a foreign key to scanning.ScanJob. The squashed 0001 already describes it that way; this
step removes the foreign key (and its index) from databases created before, keeping the column and its values.
On a new database there is nothing to remove.
"""

from django.db import migrations

TABLE = "inventory_discovereditem"
COLUMN = "last_job_id"


def drop_scan_job_key(apps, schema_editor):
    model = apps.get_model("inventory", "DiscoveredItem")
    connection = schema_editor.connection
    with connection.cursor() as cursor:
        constraints = connection.introspection.get_constraints(cursor, TABLE)
    keys = [name for name, c in constraints.items() if c["columns"] == [COLUMN] and c["foreign_key"]]
    indexes = [name for name, c in constraints.items()
               if c["columns"] == [COLUMN] and c["index"] and not c["foreign_key"] and not c["primary_key"]]
    if not keys and not indexes:
        return
    if connection.vendor == "sqlite":
        # SQLite cannot drop a constraint: the table is rebuilt from the model as it is now (no key, no index).
        schema_editor._remake_table(model)
        return
    for name in keys:
        schema_editor.execute(schema_editor._delete_fk_sql(model, name))
    for name in indexes:
        schema_editor.execute(schema_editor._delete_index_sql(model, name))


class Migration(migrations.Migration):

    dependencies = [
        ("inventory", "0001_squashed_0003_host_agents"),
    ]

    operations = [
        migrations.RunPython(drop_scan_job_key, migrations.RunPython.noop),
    ]
