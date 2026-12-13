from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('SARC', '0012_alter_reservasalagenérica_sala'),
    ]

    operations = [
        migrations.AddField(
            model_name='reservasalagenérica',
            name='anexo',
            field=models.FileField(blank=True, null=True, upload_to='reservas_salas/%Y/%m/', verbose_name='Anexo'),
        ),
    ]
