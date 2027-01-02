from django.db import migrations


class Migration(migrations.Migration):
    """The tables of the version before the reports. Nothing reads or writes them any more."""

    dependencies = [
        ("core", "0009_report_version_message"),
        ("workers", "0003_forget_analysis"),
    ]

    operations = [
        migrations.DeleteModel(name="ChartSpec"),
        migrations.DeleteModel(name="Insight"),
        migrations.DeleteModel(name="Message"),
        migrations.DeleteModel(name="Conversation"),
        migrations.DeleteModel(name="Analysis"),
        migrations.DeleteModel(name="UploadedFile"),
        migrations.DeleteModel(name="ProductInterest"),
    ]
