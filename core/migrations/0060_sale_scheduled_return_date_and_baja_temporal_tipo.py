from django.db import migrations, models


def seed_baja_temporal_tipo(apps, schema_editor):
    TipoSolicitud = apps.get_model('core', 'TipoSolicitud')
    TipoSolicitud.objects.get_or_create(
        code='baja_temporal',
        defaults={
            'nombre': 'Baja temporal',
            'descripcion': 'Suspensión temporal del servicio con fecha prevista de retorno.',
            'modo': 'baja_temporal',
            'activo': True,
            'orden': 60,
        },
    )


def unseed_baja_temporal_tipo(apps, schema_editor):
    TipoSolicitud = apps.get_model('core', 'TipoSolicitud')
    # Solo elimina el registro sembrado si no hay ventas asociadas.
    Sale = apps.get_model('core', 'Sale')
    if Sale.objects.filter(requestType='baja_temporal').exists():
        return
    TipoSolicitud.objects.filter(code='baja_temporal', modo='baja_temporal').delete()


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0059_customerequipment'),
    ]

    operations = [
        migrations.AlterField(
            model_name='tiposolicitud',
            name='modo',
            field=models.CharField(
                choices=[
                    ('nuevo', 'Nuevo contrato'),
                    ('retiro', 'Retiro'),
                    ('baja_temporal', 'Baja temporal'),
                    ('cambio_plan', 'Cambio de plan'),
                    ('adicion', 'Adicion'),
                    ('traslado', 'Traslado externo'),
                    ('simple', 'Sin reglas especiales'),
                ],
                default='simple',
                max_length=20,
            ),
        ),
        migrations.AlterField(
            model_name='sale',
            name='status',
            field=models.CharField(
                blank=True,
                choices=[
                    ('contratado', 'Contratado'),
                    ('recontratado', 'Recontratado'),
                    ('cambiado', 'Cambiado'),
                    ('retirado', 'Retirado'),
                    ('baja_temporal', 'Baja temporal'),
                ],
                default=None,
                help_text='Estado comercial derivado del tipo de solicitud; no lo aporta el cliente',
                max_length=20,
                null=True,
            ),
        ),
        migrations.AddField(
            model_name='sale',
            name='scheduled_return_date',
            field=models.DateField(
                blank=True,
                help_text='Fecha prevista de retorno para una baja temporal; solo informativa',
                null=True,
            ),
        ),
        migrations.RunPython(seed_baja_temporal_tipo, unseed_baja_temporal_tipo),
    ]
