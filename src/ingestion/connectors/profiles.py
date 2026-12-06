from .base import IngestConnector


PROFILES = IngestConnector(
    "profiles",
    {f"case-{index}.json": ("profile", False) for index in range(1, 5)},
    extra_schema="profile",
)
