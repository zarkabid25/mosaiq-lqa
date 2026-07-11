from django.core.management.base import BaseCommand
from apps.lqa.models import LQAConfiguration
from apps.languages.models import Language


class Command(BaseCommand):
    help = "Setup default LQA prompts and configuration"

    def handle(self, *args, **options):
        try:
            # Get or create languages
            source_lang, _ = Language.objects.get_or_create(
                code="en-US",
                defaults={"name": "English (US)", "native_name": "English (US)"},
            )

            target_lang, _ = Language.objects.get_or_create(
                code="fr", defaults={"name": "French", "native_name": "Français"}
            )

            # Create default LQA configuration
            config, created = LQAConfiguration.objects.get_or_create(
                name="Default LQA Configuration",
                defaults={
                    "description": "Default LQA configuration for AI processing",
                    "source_language": source_lang,
                    "target_language": target_lang,
                    "agent1_temperature": 0.3,
                    "agent1_batch_size": 50,
                    "agent2_temperature": 0.2,
                    "agent2_batch_size": 5,
                    "termbase_enabled": True,
                    "termbase_threshold": 85,
                    "termbase_min_length": 3,
                    "style_guide_enabled": False,
                    "agent1_system_prompt": """You are an expert translation quality assessor. Your task is to analyze translations for errors and provide corrections.

Source Language: $source_lang
Target Language: $target_lang
Language-Specific Guidelines: $lang_specific_guidelines

You must provide your response in the following JSON format:
{
    "status": "Accepted|Edited|Rejected",
    "errors": [
        {
            "category": "Accuracy|Fluency|Terminology|Style|Other",
            "severity": "Critical|Major|Minor"
        }
    ],
    "corrections": {
        "edited_target": "corrected translation if needed",
        "rationale": "explanation for changes"
    }
}""",
                    "agent1_user_prompt": """Source: $source
Target: $target
Term Base Matches: $tb_matches

Analyze the translation and provide your assessment in the required JSON format.""",
                    "agent2_system_prompt": """You are an expert translation reviewer. Your task is to review LQA results and provide final assessment.

Source Language: $source_lang
Target Language: $target_lang
Language-Specific Guidelines: $lang_specific_guidelines

You must provide your response in the following JSON format:
{
    "status": "Accepted|Edited|Rejected",
    "errors": [
        {
            "category": "Accuracy|Fluency|Terminology|Style|Other",
            "severity": "Critical|Major|Minor"
        }
    ],
    "corrections": {
        "edited_target": "final corrected translation if needed",
        "rationale": "detailed explanation for final assessment"
    }
}""",
                    "agent2_user_prompt": """Source: $source
Target: $target
LQA Results: $lqa_results
Term Base Matches: $tb_matches

Review the LQA results and provide your final assessment in the required JSON format.""",
                },
            )

            if created:
                self.stdout.write(
                    self.style.SUCCESS("Successfully created default LQA configuration")
                )
            else:
                self.stdout.write(
                    self.style.WARNING("LQA configuration already exists")
                )

        except Exception as e:
            self.stdout.write(
                self.style.ERROR(f"Error creating LQA configuration: {str(e)}")
            )
