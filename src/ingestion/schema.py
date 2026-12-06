from pathlib import Path

import yaml
from jsonschema import Draft202012Validator


SCHEMA_FILE = Path(__file__).resolve().parents[2] / "configs" / "schemas.yaml"


class Schemas:
    def __init__(self):
        self.document = yaml.safe_load(SCHEMA_FILE.read_text(encoding="utf-8"))
        self.definitions = self.document["$defs"]

    def validate(self, name, record):
        schema = {**self.document, "$ref": f"#/$defs/{name}"}
        Draft202012Validator(schema, format_checker=Draft202012Validator.FORMAT_CHECKER).validate(record)

    def arrow_schema(self, name, omitted=()):
        import pyarrow as pa

        def arrow_type(spec, path):
            if "$ref" in spec:
                return arrow_type(self.definitions[spec["$ref"].split("/")[-1]], path)
            kind = spec.get("type", "string")  # enum-only fields are strings
            if isinstance(kind, list):
                kind = next(item for item in kind if item != "null")
            if kind == "object":
                return pa.struct([
                    (key, arrow_type(child, path + (key,)))
                    for key, child in spec["properties"].items()
                    if path + (key,) not in omitted
                ])
            if kind == "array":
                return pa.list_(arrow_type(spec["items"], path))
            return {
                "string": pa.string, "integer": pa.int64, "number": pa.float64, "boolean": pa.bool_,
            }[kind]()

        return pa.schema(list(arrow_type(self.definitions[name], ())))
