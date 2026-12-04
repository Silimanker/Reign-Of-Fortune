

from django.db import migrations, models

class Migration(migrations.Migration):

    dependencies = [
        ('game', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='gameround',
            name='cascade_count',
            field=models.PositiveSmallIntegerField(default=0),
        ),
        migrations.AddField(
            model_name='gameround',
            name='feature_outcome',
            field=models.JSONField(blank=True, default=dict),
        ),
        migrations.AddField(
            model_name='gameround',
            name='free_spins_won',
            field=models.PositiveSmallIntegerField(default=0),
        ),
    ]
