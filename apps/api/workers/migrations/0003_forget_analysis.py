import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    """Jobs stop pointing to the analyses of the first version.

    The column stays in the table, empty. Migrations run before the new version takes the traffic,
    and the version before this one still writes that column: without it, every job would fail until
    the deploy ends, and after a rollback. Once no version that uses it can come back, a migration
    may drop it: ALTER TABLE workers_job DROP COLUMN analysis_id.
    """

    dependencies = [
        ("core", "0009_report_version_message"),
        ("workers", "0002_alter_job_user"),
    ]

    operations = [
        # They hold what the AI wrote about an analysis that is going away.
        migrations.RunSQL(
            "DELETE FROM workers_job WHERE analysis_id IS NOT NULL", migrations.RunSQL.noop
        ),
        migrations.AlterField(
            model_name="job",
            name="analysis",
            field=models.ForeignKey(
                blank=True,
                null=True,
                db_constraint=False,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="jobs",
                to="core.analysis",
            ),
        ),
        migrations.SeparateDatabaseAndState(
            state_operations=[migrations.RemoveField(model_name="job", name="analysis")],
        ),
    ]
