from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('knowledgeplatform', '0044_policy_analysis'),
    ]

    operations = [
        migrations.AlterModelOptions(
            name='knowledgearticlelicense',
            options={'verbose_name': 'license', 'verbose_name_plural': 'licenses'},
        ),
        migrations.AlterModelOptions(
            name='knowledgearticleformat',
            options={'verbose_name': 'article format', 'verbose_name_plural': 'article formats'},
        ),
        migrations.AlterModelOptions(
            name='knowledgearticlecompliance',
            options={'verbose_name': 'compliance type', 'verbose_name_plural': 'compliance types'},
        ),
        migrations.AlterModelOptions(
            name='knowledgearticlecapacitymodalitysnippet',
            options={'verbose_name': 'capacity modality', 'verbose_name_plural': 'capacity modalities'},
        ),
        migrations.AlterModelOptions(
            name='knowledgearticlecapacitytagsnippet',
            options={'verbose_name': 'capacity tag', 'verbose_name_plural': 'capacity tags'},
        ),
        migrations.AlterModelOptions(
            name='knowledgehublistingpage',
            options={'verbose_name': 'article listing page'},
        ),
        migrations.AlterModelOptions(
            name='knowledgehubtopicpage',
            options={'verbose_name': 'topic page'},
        ),
        migrations.AlterModelOptions(
            name='knowledgehubhomepage',
            options={'verbose_name': 'hub home page'},
        ),
        migrations.AlterModelOptions(
            name='knowledgehubglossarypage',
            options={'verbose_name': 'glossary page'},
        ),
        migrations.AlterModelOptions(
            name='knowledgehubpolicyanalysispage',
            options={'verbose_name': 'policy analysis page'},
        ),
        migrations.AlterModelOptions(
            name='knowledgehubsearchpage',
            options={'verbose_name': 'search page'},
        ),
        migrations.AlterModelOptions(
            name='knowledgehubcasepage',
            options={'verbose_name': 'case page'},
        ),
        migrations.AlterModelOptions(
            name='knowledgehubcaselistingpage',
            options={'verbose_name': 'case listing page'},
        ),
    ]
