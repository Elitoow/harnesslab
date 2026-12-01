import csv
from dataclasses import replace
from pathlib import Path
import re
import tempfile
import unittest
from xml.etree import ElementTree as ET

from harnesslab import render
from harnesslab.schema import load_document, validate_document


DEMO = Path(__file__).resolve().parents[1] / "examples" / "synthetic-demo.json"
SVG = "{http://www.w3.org/2000/svg}"
WARNING = "SYNTHETIC DEMONSTRATION — NOT FOR VEHICLE USE"


class RenderTests(unittest.TestCase):
    def setUp(self):
        self.document = load_document(DEMO)
        self.output = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_svg_is_well_formed_and_contains_warning(self):
        path = self.output / "diagram.svg"
        render.render_svg(self.document, path)

        root = ET.parse(path).getroot()
        self.assertEqual(root.tag, f"{SVG}svg")
        self.assertEqual((root.get("width"), root.get("height")), ("420mm", "297mm"))
        labels = [element.text for element in root.iter(f"{SVG}text")]
        self.assertIn(WARNING, labels)
        for label in (
            "Pebble Arch", "Amber Wing", "A1", "A2", "A3", "A4", "A5", "B1", "B2",
            "B3", "B4", "B5", "Lantern Feed", "Lantern Return", "Blink Pattern",
            "Spare Pattern", "Dim Request", "Âmbar Blink", "Auxiliary Command", "Empty Position",
            "Open", "Pending", "Not documented", "Absent",
        ):
            with self.subTest(label=label):
                self.assertIn(label, labels)
        self.assertEqual(len(list(root.iter(f"{SVG}path"))), 3)

    def test_svg_escapes_untrusted_label_and_has_no_external_refs(self):
        label = '<image href="https://example.invalid/image"/>& <script>alert(0)</script>\r«é»'
        document = validate_document({
            "schema_version": 1, "title": label, "modules": [], "nets": [],
        })
        path = self.output / "diagram.svg"
        render.render_svg(document, path)

        root = ET.parse(path).getroot()
        self.assertIn(label, [element.text for element in root.iter(f"{SVG}text")])
        self.assertIn("«é»".encode(), path.read_bytes())
        self.assertNotIn(b"<!DOCTYPE", path.read_bytes())
        for node in root.iter():
            self.assertIn(node.tag.removeprefix(SVG), {"svg", "g", "text", "rect", "path", "circle"})
            for name, value in node.attrib.items():
                self.assertNotIn(name.rsplit("}", 1)[-1], {"href", "src"})
                self.assertNotIn("url(", value)

    def test_large_diagrams_report_single_page_legibility_warning(self):
        raw = {
            "schema_version": 1,
            "title": "Fictional dense test",
            "modules": [{
                "id": "dense",
                "label": "Fictional Dense Module",
                "connectors": [{
                    "id": f"connector-{index}",
                    "label": f"Fictional Connector {index}",
                    "pins": [{
                        "number": str(pin), "label": "Fictional Spare",
                        "category": "generic", "status": "open",
                    } for pin in range(1, 21)],
                } for index in range(1, 13)],
            }],
            "nets": [],
        }
        document = validate_document(raw)
        warnings = render.legibility_warnings(document)
        self.assertEqual(len(warnings), 1)
        self.assertIn("single landscape A3 page", warnings[0])

    def test_sparse_diagram_has_no_legibility_warning(self):
        self.assertEqual(render.legibility_warnings(self.document), ())

    def test_svg_routes_end_at_terminals_without_overlapping_other_nets(self):
        feed, return_net, signal = self.document.nets
        crossed = replace(self.document, nets=(
            replace(feed, endpoints=(feed.endpoints[0], signal.endpoints[1])),
            return_net,
            replace(signal, endpoints=(signal.endpoints[0], feed.endpoints[1])),
        ))
        path = self.output / "diagram.svg"
        render.render_svg(crossed, path)

        root = ET.parse(path).getroot()
        all_segments = [_segments(route) for route in root.iter(f"{SVG}path")]
        for index, segments in enumerate(all_segments):
            for other in all_segments[index + 1:]:
                for x1, y1, x2, y2 in segments:
                    for x3, y3, x4, y4 in other:
                        if y1 == y2 == y3 == y4:
                            overlap_end = min(max(x1, x2), max(x3, x4))
                            overlap_start = max(min(x1, x2), min(x3, x4))
                            self.assertLessEqual(overlap_end, overlap_start)
        terminals = {
            (round(float(node.get("cx")), 4), round(float(node.get("cy")), 4))
            for node in root.iter(f"{SVG}circle")
        }
        pin_ends = {
            (x1, y1) for segments in all_segments for x1, y1, _, y2 in segments if y1 == y2
        }
        self.assertEqual(len(pin_ends), 6)
        self.assertEqual(terminals, pin_ends)

    def test_pdf_is_one_page_with_warning(self):
        path = self.output / "diagram.pdf"
        render.render_pdf(self.document, path)

        pdf = path.read_bytes()
        self.assertTrue(pdf.startswith(b"%PDF-"))
        self.assertEqual(len(re.findall(rb"/Type\s*/Page\b", pdf)), 1)
        media_box = re.search(rb"/MediaBox\s*\[\s*0\s+0\s+([\d.]+)\s+([\d.]+)\s*\]", pdf)
        self.assertIsNotNone(media_box)
        self.assertAlmostEqual(float(media_box[1]), 1190.55, places=2)
        self.assertAlmostEqual(float(media_box[2]), 841.89, places=2)
        self.assertIn(rb"(SYNTHETIC DEMONSTRATION \227 NOT FOR VEHICLE USE) Tj", pdf)
        self.assertIn(rb"(\302mbar Blink) Tj", pdf)

    def test_pdf_escapes_unsupported_unicode_readably(self):
        document = _unicode_document()
        pdf = self.output / "unicode.pdf"
        svg = self.output / "unicode.svg"
        pins = self.output / "unicode.csv"

        render.render_pdf(document, pdf)
        render.render_svg(document, svg)
        render.export_pin_csv(document, pins)

        self.assertIn(rb"(Caf\351 [U+738B] [U+0416] [U+1F600]) Tj", pdf.read_bytes())
        self.assertIn("Café 王 Ж 😀", svg.read_text(encoding="utf-8"))
        with pins.open(encoding="utf-8", newline="") as stream:
            self.assertEqual(next(csv.DictReader(stream))["label"], "Café 王 Ж 😀")

    def test_dense_branches_do_not_look_connected_to_other_routes(self):
        path = self.output / "dense.svg"
        render.render_svg(_dense_document(), path)

        root = ET.parse(path).getroot()
        unrelated, branch = root.findall(f"{SVG}path")
        x1, track, x2, _ = next(
            segment for segment in _segments(unrelated) if segment[0] > segment[2]
        )
        lane, _, _, _ = next(
            segment for segment in _segments(branch) if segment[0] == segment[2]
        )
        junction, = [
            marker for marker in root.findall(f"{SVG}circle")
            if round(float(marker.get("cx")), 4) == lane
        ]
        self.assertLess(x2, lane)
        self.assertLess(lane, x1)
        clearance = abs(float(junction.get("cy")) - track)
        ink_reach = float(junction.get("r")) + float(unrelated.get("stroke-width")) / 2
        self.assertLess(ink_reach, clearance)

    def test_dense_unrelated_terminals_have_positive_clearance(self):
        path = self.output / "dense-terminals.svg"
        render.render_svg(_dense_document(other_right=10, branch_right=20, pin_count=160), path)

        root = ET.parse(path).getroot()
        markers = root.findall(f"{SVG}circle")
        left_edge = min(float(marker.get("cx")) for marker in markers)
        terminals = sorted(
            (marker for marker in markers if float(marker.get("cx")) == left_edge),
            key=lambda marker: float(marker.get("cy")),
        )
        self.assertEqual(len(terminals), 3)
        first, second = terminals[1:]
        self.assertNotEqual(first.get("fill"), second.get("fill"))
        center_gap = float(second.get("cy")) - float(first.get("cy"))
        self.assertLess(float(first.get("r")) + float(second.get("r")), center_gap)

    def test_csv_has_all_pins_and_unicode(self):
        path = self.output / "pins.csv"
        render.export_pin_csv(self.document, path)

        with path.open(encoding="utf-8", newline="") as stream:
            table = list(csv.reader(stream))
        self.assertEqual(table, [
            ["module", "connector", "pin", "label", "category", "status", "net_id"],
            ["pebble-hub", "arch", "A1", "Lantern Feed", "supply", "connected", "lantern-feed"],
            ["pebble-hub", "arch", "A2", "Lantern Return", "return", "connected", "lantern-return"],
            ["pebble-hub", "arch", "A3", "Blink Pattern", "signal", "connected", "blink-pattern"],
            ["pebble-hub", "arch", "A4", "Spare Pattern", "signal", "open", ""],
            ["pebble-hub", "arch", "A5", "Dim Request", "control", "pending", ""],
            ["moth-panel", "wing", "B1", "Lantern Feed", "supply", "connected", "lantern-feed"],
            ["moth-panel", "wing", "B2", "Lantern Return", "return", "connected", "lantern-return"],
            ["moth-panel", "wing", "B3", "Âmbar Blink", "signal", "connected", "blink-pattern"],
            ["moth-panel", "wing", "B4", "Auxiliary Command", "control", "not_documented", ""],
            ["moth-panel", "wing", "B5", "Empty Position", "control", "absent", ""],
        ])

    def test_csv_neutralizes_formula_leading_values(self):
        labels = ["=1+1", "+1", "-1", "@name", '\tLead', '\r\nLead', "  =1", "＝1", 'Plain, "quoted"']
        pins = [
            {"number": f"+{index}", "label": label, "category": "signal", "status": "open"}
            for index, label in enumerate(labels)
        ]
        document = validate_document({
            "schema_version": 1,
            "title": "Fictional fields",
            "modules": [{
                "id": "=module", "label": "Module",
                "connectors": [{"id": "@connector", "label": "Connector", "pins": pins}],
            }],
            "nets": [],
        })
        path = self.output / "pins.csv"
        render.export_pin_csv(document, path)

        with path.open(encoding="utf-8", newline="") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual([row["label"] for row in rows], [
            "'=1+1", "'+1", "'-1", "'@name", "'\tLead", "'\r\nLead", "'  =1", "'＝1", 'Plain, "quoted"',
        ])
        self.assertEqual(
            (rows[0]["module"], rows[0]["connector"], rows[0]["pin"]),
            ("'=module", "'@connector", "'+0"),
        )

    def test_outputs_work_in_directory_with_spaces(self):
        directory = self.output / "output with spaces"
        directory.mkdir()
        self._generate(directory)

        self.assertEqual({path.name for path in directory.iterdir()}, {
            "diagram.svg", "diagram.pdf", "pin table.csv",
        })
        self.assertTrue(all(path.stat().st_size > 0 for path in directory.iterdir()))

    def test_generation_is_repeatable(self):
        first = self.output / "first"
        second = self.output / "second"
        first.mkdir()
        second.mkdir()
        self._generate(first)
        self._generate(second)

        for path in first.iterdir():
            with self.subTest(format=path.suffix):
                self.assertEqual(path.read_bytes(), (second / path.name).read_bytes())

    def _generate(self, directory):
        render.render_svg(self.document, directory / "diagram.svg")
        render.render_pdf(self.document, directory / "diagram.pdf")
        render.export_pin_csv(self.document, directory / "pin table.csv")


def _segments(route):
    return [tuple(map(float, match)) for match in re.findall(
        r"M ([\d.]+) ([\d.]+) L ([\d.]+) ([\d.]+)", route.get("d")
    )]


def _unicode_document():
    return validate_document({
        "schema_version": 1,
        "title": "Unicode proof",
        "modules": [{
            "id": "sample",
            "label": "Sample",
            "connectors": [{
                "id": "port",
                "label": "Port",
                "pins": [{
                    "number": "1", "label": "Café 王 Ж 😀", "category": "signal", "status": "open",
                }],
            }],
        }],
        "nets": [],
    })


def _dense_document(other_right=1, branch_right=3, pin_count=120):
    def connector(identifier, connected):
        return {
            "id": identifier,
            "label": identifier,
            "pins": [
                {
                    "number": str(number), "label": f"Pin {number}", "category": "generic",
                    "status": "connected" if number in connected else "open",
                }
                for number in range(pin_count)
            ],
        }

    def endpoint(connector_id, number):
        return {"module_id": "sample", "connector_id": connector_id, "pin_number": str(number)}

    return validate_document({
        "schema_version": 1,
        "title": "Dense branch proof",
        "modules": [{
            "id": "sample",
            "label": "Sample",
            "connectors": [
                connector("left", {0, 1, 2}), connector("right", {other_right, branch_right}),
            ],
        }],
        "nets": [
            {
                "id": "other", "label": "Other", "category": "return",
                "endpoints": [endpoint("left", 2), endpoint("right", other_right)],
            },
            {
                "id": "branch", "label": "Branch", "category": "supply",
                "endpoints": [
                    endpoint("left", 0), endpoint("left", 1), endpoint("right", branch_right),
                ],
            },
        ],
    })
