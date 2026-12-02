from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [("core", "0002_recovery_code")]

    operations = [
        migrations.AddField(
            model_name="shopsettings",
            name="register_failed_attempts",
            field=models.PositiveIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="shopsettings",
            name="register_locked_until",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
