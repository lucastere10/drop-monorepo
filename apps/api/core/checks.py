from django.conf import settings
from django.core.checks import Error, register


@register()
def protected_upload_schema_exists(app_configs, **kwargs):
    """Runs on `migrate`, before the deploy: an image without the schema never goes live."""
    if settings.PROTECTED_UPLOAD_SCHEMA.is_file():
        return []
    return [
        Error(
            f"{settings.PROTECTED_UPLOAD_SCHEMA} not found.",
            hint="The Dockerfile must copy contracts/ into the image.",
            id="core.E001",
        )
    ]
