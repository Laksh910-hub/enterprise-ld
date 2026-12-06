from .base import IngestConnector


SCHEDULE = IngestConnector("schedule", {"feed.json": ("schedule", True)})
