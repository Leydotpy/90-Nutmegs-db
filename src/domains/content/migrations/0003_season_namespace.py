from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("content", "0002_catalogue_guards")]

    operations = [
        migrations.AddConstraint(
            model_name="season",
            constraint=models.UniqueConstraint(fields=["show", "slug"], name="season_slug"),
        ),
        migrations.AlterField(
            model_name="season",
            name="slug",
            field=models.SlugField(max_length=128),
        ),
        migrations.AddConstraint(
            model_name="season",
            constraint=models.CheckConstraint(
                condition=models.Q(position__gt=0)
                & (models.Q(number__isnull=True) | models.Q(number__gt=0)),
                name="season_ordinals",
            ),
        ),
        # Reverse before undoing the namespace. Otherwise a later refusal to drop the
        # catalogue could leave the running application with a different URL policy.
        migrations.RunSQL(
            migrations.RunSQL.noop,
            """
            DO $$
            BEGIN
                IF EXISTS (SELECT FROM content_show) OR EXISTS (SELECT FROM content_editorialtopic)
                   OR EXISTS (SELECT FROM content_publicationrevision) THEN
                    RAISE EXCEPTION 'Preserve populated catalogue and editorial evidence';
                END IF;
            END $$;
            """,
        ),
    ]
