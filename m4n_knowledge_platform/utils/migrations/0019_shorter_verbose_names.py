from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('utils', '0018_policy_analysis'),
    ]

    operations = [
        migrations.AlterModelOptions(
            name='authorsnippet',
            options={'verbose_name': 'author', 'verbose_name_plural': 'authors'},
        ),
        migrations.AlterModelOptions(
            name='casecontactsnippet',
            options={'verbose_name': 'case contact', 'verbose_name_plural': 'case contacts'},
        ),
        migrations.AlterModelOptions(
            name='policytypesnippet',
            options={'verbose_name': 'policy type', 'verbose_name_plural': 'policy types'},
        ),
        migrations.AlterModelOptions(
            name='languagesnippet',
            options={'verbose_name': 'language', 'verbose_name_plural': 'languages'},
        ),
        migrations.AlterModelOptions(
            name='casescopesnippet',
            options={'verbose_name': 'case scope', 'verbose_name_plural': 'case scopes'},
        ),
        migrations.AlterModelOptions(
            name='articletopic',
            options={'verbose_name': 'topic', 'verbose_name_plural': 'topics'},
        ),
    ]
