from .base import IngestConnector


ADHOC = IngestConnector(
    "adhoc",
    {
        "kt-notes-e1001.json": ("adhoc", False),
        "meeting-notes-e1001.json": ("adhoc", False),
        "poc-guide-e3012.json": ("adhoc", False),
    },
    extra_schema="adhoc",
)
