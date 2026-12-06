from .base import IngestConnector


CATALOGUE = IngestConnector(
    "catalogue",
    {"modules.json": ("module", True), "rubrics.json": ("rubric", True)},
)
