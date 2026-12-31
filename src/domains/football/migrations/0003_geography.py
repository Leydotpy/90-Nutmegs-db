from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("football", "0002_integrity")]

    operations = [
        migrations.AlterField(
            model_name="competition",
            name="region",
            field=models.ForeignKey(
                "football.region", on_delete=models.PROTECT, related_name="competitions",
                null=True, blank=True,
            ),
        ),
        migrations.AddField(
            model_name="competition",
            name="country",
            field=models.ForeignKey(
                "football.country", on_delete=models.PROTECT, related_name="competitions",
                null=True, blank=True,
            ),
        ),
        migrations.AddConstraint(
            model_name="competition",
            constraint=models.CheckConstraint(
                condition=models.Q(country__isnull=False, region__isnull=True)
                | models.Q(country__isnull=True, region__isnull=False),
                name="football_competition_scope",
            ),
        ),
        migrations.AddField(
            model_name="team",
            name="league",
            field=models.ForeignKey(
                "football.competition", on_delete=models.PROTECT, related_name="teams",
                null=True, blank=True,
            ),
        ),
        migrations.AddConstraint(
            model_name="team",
            constraint=models.CheckConstraint(
                condition=models.Q(league__isnull=True) | models.Q(side="club"),
                name="football_club_league",
            ),
        ),
        migrations.RunSQL(
            migrations.RunSQL.noop,
            """
            DO $$
            BEGIN
                IF EXISTS (SELECT FROM football_entity) THEN
                    RAISE EXCEPTION 'Preserve populated football tables';
                END IF;
            END $$;
            """,
        ),
    ]
