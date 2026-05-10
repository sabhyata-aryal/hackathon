from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('reports', '0002_scanresult_ai_detection'),
    ]

    operations = [
        migrations.AlterField(
            model_name='report',
            name='file',
            field=models.FileField(blank=True, null=True, upload_to='reports/'),
        ),
    ]
