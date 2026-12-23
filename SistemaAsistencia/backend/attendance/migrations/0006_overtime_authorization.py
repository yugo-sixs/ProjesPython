from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("attendance", "0005_repair_employee_department"),
    ]

    operations = [
        migrations.AlterField(
            model_name="employee",
            name="role_type",
            field=models.CharField(
                choices=[
                    ("WORKER", "Trabajador"),
                    ("RH", "RH"),
                    ("MANAGER", "Jefe"),
                    ("SUPERVISOR", "Supervisor"),
                ],
                default="WORKER",
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="attendance",
            name="overtime_authorized",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="attendance",
            name="overtime_authorized_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="attendance",
            name="overtime_authorized_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="authorized_overtimes",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
    ]
