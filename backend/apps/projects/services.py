from apps.projects.models import Project


class ProjectService:

    @staticmethod
    def get_project_with_all_data(project_id: int):
        try:
            project = (
                Project.objects
                .select_related("user", "client__client", "deleted_by")
                .prefetch_related("source_languages", "target_languages")
                .get(id=project_id)
            )
        except Project.DoesNotExist:
            return None

        return project
