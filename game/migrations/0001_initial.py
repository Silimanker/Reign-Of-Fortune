

import django.db.models.deletion
import django.utils.timezone
from decimal import Decimal
from django.db import migrations, models

class Migration(migrations.Migration):

    initial = True

    dependencies = [
    ]

    operations = [
        migrations.CreateModel(
            name='Player',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(default='Cultivator', max_length=60)),
                ('spirit_stones', models.DecimalField(decimal_places=2, default=Decimal('5000.00'), max_digits=12)),
                ('fortune_favor', models.PositiveSmallIntegerField(default=0)),
                ('charm_active', models.BooleanField(default=False)),
                ('free_spins', models.PositiveSmallIntegerField(default=0)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
            ],
            options={
                'ordering': ['-created_at'],
            },
        ),
        migrations.CreateModel(
            name='GameRound',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('mode_slug', models.CharField(max_length=40)),
                ('mode_name', models.CharField(max_length=60)),
                ('bet_type', models.CharField(max_length=16)),
                ('selection', models.CharField(max_length=32)),
                ('selection_label', models.CharField(max_length=60)),
                ('stake', models.DecimalField(decimal_places=2, max_digits=12)),
                ('multiplier', models.DecimalField(decimal_places=2, default=Decimal('0'), max_digits=8)),
                ('payout', models.DecimalField(decimal_places=2, default=Decimal('0'), max_digits=12)),
                ('bonus_multiplier', models.DecimalField(decimal_places=2, default=Decimal('1'), max_digits=4)),
                ('result_key', models.CharField(max_length=40)),
                ('result_name', models.CharField(max_length=60)),
                ('landed_deg', models.FloatField(default=0.0)),
                ('is_free', models.BooleanField(default=False)),
                ('is_win', models.BooleanField(default=False)),
                ('feature', models.CharField(blank=True, max_length=40)),
                ('created_at', models.DateTimeField(default=django.utils.timezone.now)),
                ('player', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='rounds', to='game.player')),
            ],
            options={
                'ordering': ['-created_at'],
            },
        ),
        migrations.CreateModel(
            name='Transaction',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('kind', models.CharField(choices=[('topup', 'Top-Up'), ('cashout', 'Cashout'), ('stake', 'Stake'), ('win', 'Win'), ('bonus', 'Bonus'), ('adjust', 'Adjustment')], max_length=12)),
                ('status', models.CharField(choices=[('done', 'Completed'), ('pending', 'Pending')], default='done', max_length=12)),
                ('amount', models.DecimalField(decimal_places=2, max_digits=12)),
                ('balance_after', models.DecimalField(decimal_places=2, max_digits=12)),
                ('note', models.CharField(blank=True, max_length=140)),
                ('created_at', models.DateTimeField(default=django.utils.timezone.now)),
                ('player', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='transactions', to='game.player')),
            ],
            options={
                'ordering': ['-created_at'],
            },
        ),
    ]
