from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [("core", "0001_initial")]

    operations = [
        migrations.AddField(
            model_name="shopsettings",
            name="recovery_code_hash",
            field=models.CharField(blank=True, default="", max_length=128),
        ),
        migrations.AddField(
            model_name="shopsettings",
            name="recovery_failed_attempts",
            field=models.PositiveIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="shopsettings",
            name="recovery_locked_until",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
