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
    ]
