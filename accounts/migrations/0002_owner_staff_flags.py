from django.db import migrations


def mark_owners(apps, schema_editor):
    """Owners created by the first-run setup before this update could not open /admin/."""
    User = apps.get_model("accounts", "User")
    User.objects.filter(role="owner").update(is_staff=True, is_superuser=True)


class Migration(migrations.Migration):

    dependencies = [("accounts", "0001_initial")]

    operations = [migrations.RunPython(mark_owners, migrations.RunPython.noop)]
