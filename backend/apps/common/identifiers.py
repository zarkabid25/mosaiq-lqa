"""Public identifier and slug generation for Client / Project / Job.

`uuid` is a short (8-char base62) opaque identifier exposed alongside the
integer primary key. `slug` is a human-readable derivation of an entity's name
with the uuid always appended (`{slug-of-name}-{uuid}`), so each slug is
unique by construction.
"""

from django.db import IntegrityError
from django.utils.text import slugify
from nanoid import generate as nanoid_generate

BASE62_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
UUID_LENGTH = 8
SLUG_MAX_LENGTH = 120
SLUG_BASE_MAX_LENGTH = SLUG_MAX_LENGTH - UUID_LENGTH - 1  # leave room for "-<uuid>"
UUID_MAX_ATTEMPTS = 5


def generate_uuid() -> str:
    """Return a fresh 8-char base62 nanoid. ~218 trillion combinations."""
    return nanoid_generate(BASE62_ALPHABET, UUID_LENGTH)


def _unfiltered_manager(model_cls):
    """Return a manager that includes soft-deleted rows.

    Models with the SoftDeleteModel pattern expose `all_objects`; others
    (e.g. CustomUser) only have a default `objects` manager — which doesn't
    soft-delete-filter anyway, so falling back to `_default_manager` is safe.
    """
    return getattr(model_cls, "all_objects", None) or model_cls._default_manager


def _base_slug(source: str) -> str:
    candidate = slugify(source or "") or "item"
    return candidate[:SLUG_BASE_MAX_LENGTH]


def generate_unique_slug(source: str, uuid: str) -> str:
    """Return `{slugified-source}-{uuid}`. Globally unique because uuid is unique."""
    return f"{_base_slug(source)}-{uuid}"


def assign_uuid_if_missing(instance) -> None:
    """Populate `instance.uuid` in place if currently empty. Retries on rare collisions."""
    if instance.uuid:
        return
    model_cls = type(instance)
    manager = _unfiltered_manager(model_cls)
    for _ in range(UUID_MAX_ATTEMPTS):
        candidate = generate_uuid()
        if not manager.filter(uuid=candidate).exists():
            instance.uuid = candidate
            return
    raise IntegrityError(
        f"Failed to generate unique uuid for {model_cls.__name__} after "
        f"{UUID_MAX_ATTEMPTS} attempts"
    )


def assign_slug_if_missing(instance, source: str) -> None:
    """Populate `instance.slug` in place if currently empty. Requires `uuid` already set."""
    if instance.slug:
        return
    if not instance.uuid:
        raise IntegrityError("uuid must be assigned before slug can be generated")
    instance.slug = generate_unique_slug(source, instance.uuid)
