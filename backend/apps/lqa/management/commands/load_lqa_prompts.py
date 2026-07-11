from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import transaction
from django.conf import settings

from apps.lqa.models import Prompt
from apps.lqa.services.prompt_service import PromptService


class Command(BaseCommand):
    help = (
        "Seed default LQA prompts from files into the Prompt model. "
        "Only creates rows that are missing — never overwrites existing prompt "
        "content, so admin-edited or migrated prompts are preserved across "
        "deployments. The Prompt DB table is the source of truth."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--prompts-dir",
            dest="prompts_dir",
            default=None,
            help="Custom directory containing prompt text files. Defaults to apps/lqa/prompts.",
        )

    def handle(self, *args, **options):
        prompts_dir = options.get("prompts_dir")
        prompts_path = (
            Path(prompts_dir)
            if prompts_dir
            else Path(settings.BASE_DIR) / "apps" / "lqa" / "prompts"
        )

        if not prompts_path.exists():
            self.stderr.write(
                self.style.ERROR(f"Prompts directory not found: {prompts_path}")
            )
            return

        prompt_specs = [
            {
                "filename": "system_agent_1.txt",
                "name": "system_agent_1",
                "title": "LQA System Prompt (Agent 1)",
                "prompt_type": "system",
                "category": "lqa",
                "description": "System prompt used for Agent 1 error detection.",
            },
            {
                "filename": "user_agent_1.txt",
                "name": "user_agent_1",
                "title": "LQA User Prompt (Agent 1)",
                "prompt_type": "user",
                "category": "lqa",
                "description": "User prompt template for Agent 1 error detection.",
            },
            {
                "filename": "system_agent_2.txt",
                "name": "system_agent_2",
                "title": "LQA System Prompt (Agent 2)",
                "prompt_type": "system",
                "category": "lqa",
                "description": "System prompt used for Agent 2 review pass.",
            },
            {
                "filename": "user_agent_2.txt",
                "name": "user_agent_2",
                "title": "LQA User Prompt (Agent 2)",
                "prompt_type": "user",
                "category": "lqa",
                "description": "User prompt template for Agent 2 review pass.",
            },
            {
                "filename": "system_sg_summary.txt",
                "name": "system_sg_summary",
                "title": "System Prompt (Style Guide Summary)",
                "prompt_type": "system",
                "category": "style_guide",
                "description": "System prompt for summarizing style guides.",
            },
        ]

        created = 0
        preserved = 0
        missing_files = []

        with transaction.atomic():
            for spec in prompt_specs:
                file_path = prompts_path / spec["filename"]
                if not file_path.exists():
                    missing_files.append(str(file_path))
                    continue

                # Guard against clobbering admin-edited or migrated prompts.
                # Use all_objects so soft-deleted rows also count as "exists"
                # and we don't hit a UNIQUE(name) error trying to recreate them.
                if Prompt.all_objects.filter(name=spec["name"]).exists():
                    preserved += 1
                    continue

                content = file_path.read_text(encoding="utf-8").strip()

                Prompt.objects.create(
                    name=spec["name"],
                    title=spec["title"],
                    prompt_type=spec["prompt_type"],
                    category=spec["category"],
                    content=content,
                    description=spec["description"],
                    is_active=True,
                )
                created += 1

        # Clear Redis cache so workers pick up fresh prompts immediately.
        PromptService.clear_cache()
        self.stdout.write("Cleared prompt cache in Redis.")

        if created:
            self.stdout.write(
                self.style.SUCCESS(f"Created {created} prompt(s) from placeholder files.")
            )
        if preserved:
            self.stdout.write(
                f"Preserved {preserved} existing prompt(s) — DB is the source of truth."
            )

        if missing_files:
            self.stdout.write(
                self.style.ERROR(
                    "Missing prompt files:\n  " + "\n  ".join(missing_files)
                )
            )
        elif not created and not preserved:
            self.stdout.write("No prompts loaded or preserved.")
