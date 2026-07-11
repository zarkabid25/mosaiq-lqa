import psycopg2

from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Migrate Prompt data from local database to production database"

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Show what would be migrated without actually migrating",
        )
        parser.add_argument(
            "--skip-existing",
            action="store_true",
            help="Skip prompts that already exist in production (by name)",
        )
        parser.add_argument(
            "--update-existing",
            action="store_true",
            help="Update existing prompts in production with local data",
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        skip_existing = options["skip_existing"]
        update_existing = options["update_existing"]

        # Local database configuration
        local_db_config = {
            "dbname": "mosaiq",
            "user": "jhon",
            "password": "ahmed",
            "host": "127.0.0.1",
            "port": "5432",
        }

        # Production database configuration
        prod_db_url = "postgres://mosaiqlqa_mosaiqlqa_usr:JWhrkPqR6C81248xS2vZb0Ud@krk-sw-proxyintVIP-p.argostranslations.com:5432/mosaiqlqa?sslmode=require"

        self.stdout.write(self.style.WARNING("\n" + "=" * 80))
        self.stdout.write(
            self.style.WARNING("PROMPT MIGRATION: Local DB → Production DB")
        )
        self.stdout.write(self.style.WARNING("=" * 80 + "\n"))

        if dry_run:
            self.stdout.write(
                self.style.NOTICE("🔍 DRY RUN MODE - No changes will be made\n")
            )

        try:
            # Connect to local database
            self.stdout.write("Connecting to local database...")
            local_conn = psycopg2.connect(**local_db_config)
            local_cursor = local_conn.cursor()

            # Connect to production database
            self.stdout.write("Connecting to production database...")
            prod_conn = psycopg2.connect(prod_db_url)
            prod_cursor = prod_conn.cursor()

            # Fetch all prompts from local database
            local_cursor.execute(
                """
                SELECT
                    id, name, title, prompt_type, category, content,
                    description, is_active, created_by_id, updated_by_id,
                    created_at, updated_at, is_deleted, deleted_at
                FROM lqa_prompts
                WHERE is_deleted = FALSE
                ORDER BY name
            """
            )

            local_prompts = local_cursor.fetchall()
            total_prompts = len(local_prompts)

            self.stdout.write(
                self.style.SUCCESS(
                    f"\n✓ Found {total_prompts} prompts in local database\n"
                )
            )

            if total_prompts == 0:
                self.stdout.write(
                    self.style.WARNING("No prompts to migrate. Exiting.")
                )
                return

            # Get existing prompt names in production
            prod_cursor.execute("SELECT name FROM lqa_prompts")
            existing_prod_names = {row[0] for row in prod_cursor.fetchall()}

            self.stdout.write(
                self.style.NOTICE(
                    f"📊 {len(existing_prod_names)} prompts already exist in production\n"
                )
            )

            # Statistics
            stats = {
                "new": 0,
                "updated": 0,
                "skipped": 0,
                "errors": 0,
            }

            # Process each prompt
            for prompt_data in local_prompts:
                (
                    local_id,
                    name,
                    title,
                    prompt_type,
                    category,
                    content,
                    description,
                    is_active,
                    created_by_id,
                    updated_by_id,
                    created_at,
                    updated_at,
                    is_deleted,
                    deleted_at,
                ) = prompt_data

                prompt_exists = name in existing_prod_names

                try:
                    if prompt_exists:
                        if skip_existing:
                            self.stdout.write(
                                self.style.NOTICE(f"⊘ Skipping existing: {name}")
                            )
                            stats["skipped"] += 1
                            continue
                        elif update_existing:
                            if not dry_run:
                                prod_cursor.execute(
                                    """
                                    UPDATE lqa_prompts
                                    SET
                                        title = %s,
                                        prompt_type = %s,
                                        category = %s,
                                        content = %s,
                                        description = %s,
                                        is_active = %s,
                                        updated_at = CURRENT_TIMESTAMP
                                    WHERE name = %s
                                """,
                                    (
                                        title,
                                        prompt_type,
                                        category,
                                        content,
                                        description,
                                        is_active,
                                        name,
                                    ),
                                )
                            self.stdout.write(
                                self.style.SUCCESS(f"↻ Updated: {name}")
                            )
                            stats["updated"] += 1
                        else:
                            self.stdout.write(
                                self.style.WARNING(
                                    f"⚠ Already exists (use --update-existing or --skip-existing): {name}"
                                )
                            )
                            stats["skipped"] += 1
                    else:
                        # Insert new prompt
                        if not dry_run:
                            prod_cursor.execute(
                                """
                                INSERT INTO lqa_prompts
                                    (name, title, prompt_type, category, content,
                                     description, is_active, created_at, updated_at,
                                     is_deleted, deleted_at, created_by_id, updated_by_id)
                                VALUES
                                    (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                            """,
                                (
                                    name,
                                    title,
                                    prompt_type,
                                    category,
                                    content,
                                    description,
                                    is_active,
                                    created_at,
                                    updated_at,
                                    is_deleted,
                                    deleted_at,
                                    created_by_id,
                                    updated_by_id,
                                ),
                            )
                        self.stdout.write(
                            self.style.SUCCESS(f"✓ Added new: {name}")
                        )
                        stats["new"] += 1

                except Exception as e:
                    self.stdout.write(
                        self.style.ERROR(f"✗ Error processing {name}: {str(e)}")
                    )
                    stats["errors"] += 1

            # Commit changes if not dry run
            if not dry_run and stats["errors"] == 0:
                prod_conn.commit()
                self.stdout.write(
                    self.style.SUCCESS("\n✓ Changes committed to production database")
                )
            elif not dry_run and stats["errors"] > 0:
                prod_conn.rollback()
                self.stdout.write(
                    self.style.ERROR(
                        "\n✗ Errors occurred - rolling back all changes"
                    )
                )
            else:
                self.stdout.write(
                    self.style.NOTICE(
                        "\n🔍 Dry run complete - no changes made"
                    )
                )

            # Print summary
            self.stdout.write(self.style.WARNING("\n" + "=" * 80))
            self.stdout.write(self.style.WARNING("MIGRATION SUMMARY"))
            self.stdout.write(self.style.WARNING("=" * 80))
            self.stdout.write(f"New prompts:      {stats['new']}")
            self.stdout.write(f"Updated prompts:  {stats['updated']}")
            self.stdout.write(f"Skipped prompts:  {stats['skipped']}")
            self.stdout.write(f"Errors:           {stats['errors']}")
            self.stdout.write(self.style.WARNING("=" * 80 + "\n"))

            # Close connections
            local_cursor.close()
            local_conn.close()
            prod_cursor.close()
            prod_conn.close()

            if stats["errors"] == 0:
                self.stdout.write(
                    self.style.SUCCESS("✓ Migration completed successfully!")
                )
            else:
                self.stdout.write(
                    self.style.ERROR(
                        "✗ Migration completed with errors - please review"
                    )
                )

        except psycopg2.Error as e:
            self.stdout.write(self.style.ERROR(f"\n✗ Database error: {str(e)}"))
            raise
        except Exception as e:
            self.stdout.write(self.style.ERROR(f"\n✗ Unexpected error: {str(e)}"))
            raise
