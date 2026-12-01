from dataclasses import FrozenInstanceError
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from harnesslab.schema import SchemaError, load_document, validate_document


def sample_document():
    return {
        "schema_version": 1,
        "title": "Fictional test document",
        "modules": [
            {
                "id": "sender",
                "label": "Test Sender",
                "connectors": [
                    {
                        "id": "port",
                        "label": "Test Port",
                        "pins": [
                            {
                                "number": "A1",
                                "label": "Test Output",
                                "category": "signal",
                                "status": "connected",
                            },
                            {
                                "number": "2",
                                "label": "Test Spare",
                                "category": "control",
                                "status": "open",
                            },
                        ],
                    },
                ],
            },
            {
                "id": "receiver",
                "label": "Test Receiver",
                "connectors": [
                    {
                        "id": "port",
                        "label": "Test Port",
                        "pins": [
                            {
                                "number": "A1",
                                "label": "Test Input",
                                "category": "signal",
                                "status": "connected",
                            },
                        ],
                    },
                ],
            },
        ],
        "nets": [
            {
                "id": "test",
                "label": "Test Link",
                "category": "signal",
                "endpoints": [
                    {"module_id": "sender", "connector_id": "port", "pin_number": "A1"},
                    {"module_id": "receiver", "connector_id": "port", "pin_number": "A1"},
                ],
            },
        ],
    }


class SchemaTests(unittest.TestCase):
    def assert_invalid(self, raw, path, detail):
        with self.assertRaises(SchemaError) as error:
            validate_document(raw)
        self.assertIn(path, str(error.exception))
        self.assertIn(detail, str(error.exception))

    def test_rejects_missing_required_field_with_path(self):
        raw = sample_document()
        del raw["modules"][0]["connectors"][0]["pins"][0]["label"]
        self.assert_invalid(raw, "$.modules[0].connectors[0].pins[0].label", "required")

    def test_rejects_wrong_type_and_unsupported_schema(self):
        for value, detail in [(True, "integer"), ("1", "integer"), (2, "unsupported")]:
            with self.subTest(value=value):
                raw = sample_document()
                raw["schema_version"] = value
                self.assert_invalid(raw, "$.schema_version", detail)
        raw = sample_document()
        raw["modules"] = {"id": "sender"}
        self.assert_invalid(raw, "$.modules", "array")
        self.assert_invalid([], "$", "object")

    def test_rejects_duplicate_module_connector_pin_and_endpoint(self):
        cases = [
            (("modules",), "$.modules[2].id"),
            (("modules", 0, "connectors"), "$.modules[0].connectors[1].id"),
            (
                ("modules", 0, "connectors", 0, "pins"),
                "$.modules[0].connectors[0].pins[2].number",
            ),
            (("nets", 0, "endpoints"), "$.nets[0].endpoints[2]"),
        ]
        for keys, path in cases:
            with self.subTest(path=path):
                raw = sample_document()
                items = raw
                for key in keys:
                    items = items[key]
                items.append(items[0].copy())
                self.assert_invalid(raw, path, "duplicate")

    def test_rejects_duplicate_net_ids(self):
        raw = sample_document()
        sender_pins = raw["modules"][0]["connectors"][0]["pins"]
        sender_pins[1]["status"] = "connected"
        receiver_pins = raw["modules"][1]["connectors"][0]["pins"]
        receiver_pins.append({**receiver_pins[0], "number": "2"})
        raw["nets"].append({
            **raw["nets"][0],
            "endpoints": [
                {"module_id": "sender", "connector_id": "port", "pin_number": "2"},
                {"module_id": "receiver", "connector_id": "port", "pin_number": "2"},
            ],
        })
        self.assert_invalid(raw, "$.nets[1].id", "duplicate")

    def test_rejects_xml_1_0_forbidden_characters_with_path(self):
        for character in ("\x00", "\x0c", "\x1f", "\ud800", "\udfff", "\ufffe", "\uffff"):
            with self.subTest(code_point=ord(character)):
                raw = sample_document()
                raw["title"] = f"Invalid {character}"
                self.assert_invalid(raw, "$.title", "XML 1.0")

        raw = sample_document()
        raw["modules"][0]["connectors"][0]["pins"][0]["label"] = "\x0c"
        self.assert_invalid(raw, "$.modules[0].connectors[0].pins[0].label", "XML 1.0")

        raw = sample_document()
        raw["nets"][0]["endpoints"][0]["pin_number"] = "A1\ud800"
        self.assert_invalid(raw, "$.nets[0].endpoints[0].pin_number", "XML 1.0")

    def test_preserves_legal_xml_1_0_characters(self):
        raw = sample_document()
        raw["title"] = "Âmbar & <pebble>\t\n\r\U0001f311"
        self.assertEqual(validate_document(raw).title, raw["title"])

    def test_rejects_unknown_endpoint(self):
        for field in ("module_id", "connector_id", "pin_number"):
            with self.subTest(field=field):
                raw = sample_document()
                raw["nets"][0]["endpoints"][0][field] = "unknown"
                self.assert_invalid(raw, f"$.nets[0].endpoints[0].{field}", "unknown")

    def test_rejects_net_with_fewer_than_two_endpoints(self):
        raw = sample_document()
        raw["nets"][0]["endpoints"].pop()
        self.assert_invalid(raw, "$.nets[0].endpoints", "at least two")

    def test_connected_state_matches_net_membership(self):
        for state in ("open", "pending", "not_documented", "absent"):
            with self.subTest(state=state):
                raw = sample_document()
                raw["modules"][0]["connectors"][0]["pins"][0]["status"] = state
                self.assert_invalid(raw, "$.nets[0].endpoints[0]", "connected")

        raw = sample_document()
        raw["nets"] = []
        self.assert_invalid(
            raw, "$.modules[0].connectors[0].pins[0].status", "exactly one net"
        )

        raw = sample_document()
        raw["nets"].append({**raw["nets"][0], "id": "second"})
        self.assert_invalid(raw, "$.nets[1].endpoints[0]", "already assigned")

    def test_rejects_invalid_enums_and_pin_identifier_types(self):
        for field, value, detail in [
            ("category", "other", "supply"),
            ("status", "unknown", "not_documented"),
            ("number", 1, "string"),
            ("number", " ", "string"),
        ]:
            with self.subTest(field=field, value=value):
                raw = sample_document()
                raw["modules"][0]["connectors"][0]["pins"][0][field] = value
                self.assert_invalid(raw, f"$.modules[0].connectors[0].pins[0].{field}", detail)

        raw = sample_document()
        raw["nets"][0]["category"] = "unknown"
        document = validate_document(raw)
        self.assertTrue(any("indeterminate" in item for item in document.diagnostics))
        raw["nets"][0]["category"] = "signal"
        raw["nets"][0]["endpoints"][0]["pin_number"] = 1
        self.assert_invalid(raw, "$.nets[0].endpoints[0].pin_number", "string")

    def test_ignores_metadata_and_preserves_source_order(self):
        raw = sample_document()
        raw["description"] = "Custom document metadata"
        raw["modules"][0]["metadata"] = {"anything": True}
        document = validate_document(raw)
        self.assertEqual(document, validate_document(sample_document()))
        self.assertEqual(tuple(module.id for module in document.modules), ("sender", "receiver"))
        pins = document.modules[0].connectors[0].pins
        self.assertEqual(tuple(pin.number for pin in pins), ("A1", "2"))
        self.assertIsInstance(document.nets[0].endpoints, tuple)
        with self.assertRaises(FrozenInstanceError):
            document.title = "Changed"
        with self.assertRaises(FrozenInstanceError):
            pins[0].label = "Changed"

    def test_accepts_synthetic_document(self):
        path = Path(__file__).resolve().parents[1] / "examples" / "synthetic-demo.json"
        document = load_document(path)
        self.assertEqual(document.schema_version, 1)
        self.assertIn("SYNTHETIC DEMONSTRATION — NOT FOR VEHICLE USE", document.title)
        self.assertEqual(len(document.modules), 2)
        self.assertTrue(document.nets)

    def test_load_document_reports_file_errors(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "invalid input.json"
            with self.assertRaises(SchemaError) as error:
                load_document(path)
            self.assertIn(str(path), str(error.exception))

            cases = [(b"\xff", "UTF-8"), (b'{"invalid"', "line 1"), (b"NaN", "JSON")]
            for content, detail in cases:
                with self.subTest(content=content):
                    path.write_bytes(content)
                    with self.assertRaises(SchemaError) as error:
                        load_document(path)
                    self.assertIn(str(path), str(error.exception))
                    self.assertIn(detail, str(error.exception))

    def test_load_document_rejects_duplicate_keys_at_every_nesting_level(self):
        raw = sample_document()
        raw["metadata"] = {"anything": True}
        source = json.dumps(raw, separators=(",", ":"))
        replacements = [
            ('"schema_version":1', '"schema_version":1,"schema_version":1'),
            ('"id":"sender"', '"id":"sender","id":"overwritten"'),
            ('"id":"port"', '"id":"port","id":"overwritten"'),
            ('"number":"A1"', '"number":"A1","number":"overwritten"'),
            ('"id":"test"', '"id":"test","id":"overwritten"'),
            ('"module_id":"sender"', '"module_id":"sender","module_id":"overwritten"'),
            ('"metadata":{"anything":true}', '"metadata":{"anything":true,"anything":false}'),
        ]
        with TemporaryDirectory() as directory:
            path = Path(directory) / "duplicate.json"
            for needle, duplicate in replacements:
                with self.subTest(key=needle):
                    malformed = source.replace(needle, duplicate, 1)
                    path.write_text(malformed, encoding="utf-8")
                    with self.assertRaises(SchemaError) as error:
                        load_document(path)
                    self.assertIn("duplicate JSON object key", str(error.exception))

    def test_category_consistency_and_explicit_exceptions(self):
        raw = sample_document()
        raw["modules"][1]["connectors"][0]["pins"][0]["category"] = "control"
        self.assert_invalid(raw, "$.nets[0].category", "differs")

        raw["nets"][0]["category_exception"] = "Fictional mixed category for test."
        document = validate_document(raw)
        self.assertTrue(any("documented category exception" in item for item in document.diagnostics))

        raw["modules"][1]["connectors"][0]["pins"][0]["category"] = "signal"
        self.assert_invalid(raw, "$.nets[0].category_exception", "only valid")

    def test_generic_and_unknown_categories_are_indeterminate_not_rewritten(self):
        for category in ("generic", "unknown"):
            with self.subTest(category=category):
                raw = sample_document()
                raw["modules"][1]["connectors"][0]["pins"][0]["category"] = category
                document = validate_document(raw)
                self.assertEqual(document.modules[1].connectors[0].pins[0].category, category)
                self.assertTrue(any("indeterminate" in item for item in document.diagnostics))
