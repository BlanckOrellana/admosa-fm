from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("audit", "0001_initial"),
    ]

    operations = [
        migrations.RunSQL(
            sql="""
            CREATE FUNCTION audit_auditevent_append_only()
            RETURNS trigger AS $$
            BEGIN
                RAISE EXCEPTION 'audit events are append-only';
            END;
            $$ LANGUAGE plpgsql;

            CREATE TRIGGER audit_auditevent_append_only_trigger
            BEFORE UPDATE OR DELETE ON audit_auditevent
            FOR EACH ROW EXECUTE FUNCTION audit_auditevent_append_only();
            """,
            reverse_sql="""
            DROP TRIGGER IF EXISTS audit_auditevent_append_only_trigger
                ON audit_auditevent;
            DROP FUNCTION IF EXISTS audit_auditevent_append_only();
            """,
        ),
    ]
