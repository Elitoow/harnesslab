"""Render validated HarnessLab documents to SVG, PDF, and CSV."""

import csv
from dataclasses import dataclass, field
from itertools import pairwise
from pathlib import Path
from xml.etree import ElementTree as ET

from reportlab.lib.pagesizes import A3, landscape
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

from .schema import Connector, DiagramDocument, Endpoint, Module


WARNING = "SYNTHETIC DEMONSTRATION — NOT FOR VEHICLE USE"
_SVG = "http://www.w3.org/2000/svg"
_WIDTH, _HEIGHT = landscape(A3)
_MARGIN = 36
_LEGIBILITY_SCALE_WARNING = 0.70
_CONNECTOR_WIDTH = 346
_TERMINAL_INSET = 6
_MARKER_RADIUS = 2.4
_ROUTE_WIDTH = 1.6
_INK = "#142334"
_MUTED = "#42546A"
_COLORS = {
    "supply": "#9D2F25",
    "return": "#46576B",
    "signal": "#126689",
    "control": "#6C3B90",
    "generic": "#6B7280",
    "unknown": "#9CA3AF",
}
_STATES = {
    "connected": "Connected",
    "open": "Open",
    "pending": "Pending",
    "not_documented": "Not documented",
    "absent": "Absent",
}
_FORMULA_PREFIXES = ("=", "+", "-", "@", "＝", "＋", "－", "＠")
_WIN_ANSI = frozenset(bytes((*range(32, 127), *range(128, 256))).decode("cp1252", errors="ignore"))
_PDF_WHITESPACE = str.maketrans("\t\n\r", "   ")


type _Point = tuple[float, float]
type _Segment = tuple[_Point, _Point]


@dataclass(frozen=True)
class _Text:
    x: float
    y: float
    value: str
    size: float
    color: str
    bold: bool

    @property
    def font(self) -> str:
        return "Helvetica-Bold" if self.bold else "Helvetica"


@dataclass(frozen=True)
class _Rect:
    x: float
    y: float
    width: float
    height: float
    color: str


@dataclass(frozen=True)
class _Route:
    segments: tuple[_Segment, ...]
    markers: tuple[_Point, ...]
    color: str


@dataclass
class _Layout:
    for_pdf: bool
    texts: list[_Text] = field(default_factory=list)
    rectangles: list[_Rect] = field(default_factory=list)
    routes: list[_Route] = field(default_factory=list)
    scale: float = 1.0
    route_width: float = _ROUTE_WIDTH
    marker_radius: float = _MARKER_RADIUS

    def text(
        self, x: float, y: float, value: str, size: float, width: float,
        *, color: str = _INK, bold: bool = False,
    ) -> None:
        if self.for_pdf:
            value = _pdf_text(value)
        font = "Helvetica-Bold" if bold else "Helvetica"
        # Leave room for the SVG viewer's sans-serif substitution as well.
        measured = stringWidth(value, font, size)
        if measured > width * 0.93:
            size *= width * 0.93 / measured
        self.texts.append(_Text(x, y, value, size, color, bold))


def _pdf_text(value: str) -> str:
    return "".join(
        character if character in _WIN_ANSI else f"[U+{ord(character):04X}]"
        for character in value.translate(_PDF_WHITESPACE)
    )


def _connectors(document: DiagramDocument) -> list[tuple[Module, Connector]]:
    return [(module, connector) for module in document.modules for connector in module.connectors]


def _layout(document: DiagramDocument, *, for_pdf: bool = False) -> _Layout:
    layout = _Layout(for_pdf)
    width = _WIDTH - 2 * _MARGIN
    layout.rectangles.append(_Rect(0, 0, _WIDTH, _HEIGHT, "#FFFFFF"))
    layout.text(_MARGIN, 52, WARNING, 24, width, bold=True)
    title = document.title if document.title != WARNING else "Harness diagram"
    layout.text(_MARGIN, 84, title, 16, width, color=_MUTED)
    layout.rectangles.append(_Rect(_MARGIN, 103, width, 1, "#CFD8E3"))

    connectors = _connectors(document)
    columns = (connectors[::2], connectors[1::2])
    connector_units = max(
        sum(56 + 23 * len(connector.pins) for _, connector in column) for column in columns
    )
    net_rows = max(1, (len(document.nets) + 2) // 3)
    scale = min(1, (_HEIGHT - 203) / (connector_units + 24 * net_rows))
    layout.scale = scale
    net_numbers = {
        endpoint: number
        for number, net in enumerate(document.nets, 1)
        for endpoint in net.endpoints
    }
    positions: dict[Endpoint, _Point] = {}
    left_edge = _MARGIN + _CONNECTOR_WIDTH
    right_edge = _WIDTH - left_edge
    column_x = (_MARGIN, right_edge)
    terminal_x = (left_edge - _TERMINAL_INSET, right_edge + _TERMINAL_INSET)

    # Opposite columns use different sub-rows so unrelated horizontal routes
    # cannot share a track, even when their pin rows visually align.
    for column, x, terminal, offset in zip(columns, column_x, terminal_x, (-2.75, 2.75)):
        y = 128.0
        for module, connector in column:
            height = (44 + 23 * len(connector.pins)) * scale
            layout.rectangles.append(_Rect(x, y, _CONNECTOR_WIDTH, height, "#F1F5F9"))
            layout.rectangles.append(_Rect(x, y, _CONNECTOR_WIDTH, 41 * scale, "#DDE6EF"))
            layout.text(x + 12, y + 15 * scale, module.label, 10 * scale, 178, color=_MUTED)
            layout.text(x + 12, y + 33 * scale, connector.label, 15 * scale, 191, bold=True)
            address = f"{module.id} / {connector.id}"
            layout.text(x + 205, y + 32 * scale, address, 9 * scale, 123, color=_MUTED)
            for index, pin in enumerate(connector.pins):
                center = y + (54 + 23 * index) * scale
                baseline = center + 3.5 * scale
                endpoint = Endpoint(module.id, connector.id, pin.number)
                positions[endpoint] = (terminal, center + offset * scale)
                layout.rectangles.append(
                    _Rect(x + 12, center - 5 * scale, 3, 10 * scale, _COLORS[pin.category])
                )
                layout.text(x + 22, baseline, pin.number, 11 * scale, 46, bold=True)
                layout.text(x + 70, baseline, pin.label, 11 * scale, 164)
                status = _STATES[pin.status]
                if endpoint in net_numbers:
                    status = f"{status} · N{net_numbers[endpoint]}"
                layout.text(x + 239, baseline, status, 10 * scale, 95, color=_MUTED)
            y += height + 12 * scale

    legend_y = 128 + connector_units * scale + 13
    layout.text(_MARGIN, legend_y, "Nets", 13, width, bold=True)
    if not document.nets:
        layout.text(
            _MARGIN, legend_y + 22 * scale, "No nets declared", 11 * scale, width, color=_MUTED,
        )

    spacing = (right_edge - left_edge) / (len(document.nets) + 1)
    tracks = sorted(positions[endpoint][1] for endpoint in net_numbers)
    track_gap = min((end - start for start, end in pairwise(tracks)), default=spacing)
    clearance = min(track_gap, spacing)
    # Keep gaps both between adjacent markers and between a marker and a stroke.
    layout.route_width = min(_ROUTE_WIDTH, clearance / 3)
    layout.marker_radius = min(_MARKER_RADIUS, clearance / 3)
    for index, net in enumerate(document.nets):
        lane = left_edge + (index + 1) * spacing
        endpoints = sorted(positions[endpoint] for endpoint in net.endpoints)
        top = min(y for _, y in endpoints)
        bottom = max(y for _, y in endpoints)
        segments = [(point, (lane, point[1])) for point in endpoints]
        segments.append(((lane, top), (lane, bottom)))
        junctions = tuple((lane, y) for y in sorted({y for _, y in endpoints if top < y < bottom}))
        color = _COLORS[net.category]
        layout.routes.append(_Route(tuple(segments), (*endpoints, *junctions), color))

        x = _MARGIN + (index % 3) * width / 3
        y = legend_y + (22 + 24 * (index // 3)) * scale
        layout.rectangles.append(_Rect(x, y - 4.5 * scale, 20, 2 * scale, color))
        label = f"N{index + 1}   {net.label} [{net.id}]"
        layout.text(x + 28, y, label, 11 * scale, width / 3 - 38)

    layout.text(
        _MARGIN, _HEIGHT - 36,
        "Colors are diagram conventions only. Routes join at connector pins and marked junctions.",
        10, width, color=_MUTED,
    )
    return layout


def legibility_warnings(document: DiagramDocument) -> tuple[str, ...]:
    """Report when the single-page A3 layout has been reduced substantially."""
    scale = _layout(document).scale
    if scale < _LEGIBILITY_SCALE_WARNING:
        return (
            f"diagram layout scale is {scale:.2f}; labels may be difficult to read "
            "on a single landscape A3 page",
        )
    return ()


def _coordinates(*values: float) -> str:
    return " ".join(f"{value:.4f}" for value in values)


def render_svg(document: DiagramDocument, destination: Path) -> None:
    """Write one landscape A3 SVG with only local drawing elements."""
    layout = _layout(document)
    root = ET.Element("svg", {
        "xmlns": _SVG, "width": "420mm", "height": "297mm",
        "viewBox": _coordinates(0, 0, _WIDTH, _HEIGHT),
        "font-family": "Helvetica, Arial, sans-serif",
    })
    for rect in layout.rectangles:
        ET.SubElement(root, "rect", {
            "x": str(rect.x), "y": str(rect.y), "width": str(rect.width),
            "height": str(rect.height), "fill": rect.color,
        })
    for route in layout.routes:
        path = " ".join(
            f"M {_coordinates(*start)} L {_coordinates(*end)}" for start, end in route.segments
        )
        ET.SubElement(root, "path", {
            "d": path, "fill": "none", "stroke": route.color,
            "stroke-width": str(layout.route_width),
        })
        for x, y in route.markers:
            ET.SubElement(root, "circle", {
                "cx": str(x), "cy": str(y), "r": str(layout.marker_radius), "fill": route.color,
            })
    for item in layout.texts:
        node = ET.SubElement(root, "text", {
            "x": str(item.x), "y": str(item.y), "fill": item.color,
            "font-size": str(item.size), "font-weight": "bold" if item.bold else "normal",
        })
        node.text = item.value
    ET.indent(root)
    encoded = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    # XML parsers normalize literal carriage returns, including those in labels.
    destination.write_bytes(encoded.replace(b"\r", b"&#13;"))


def render_pdf(document: DiagramDocument, destination: Path) -> None:
    """Write one landscape A3 PDF with stable content and metadata."""
    layout = _layout(document, for_pdf=True)
    pdf = Canvas(str(destination), pagesize=(_WIDTH, _HEIGHT), invariant=1, pageCompression=0)
    pdf.setTitle(WARNING)
    pdf.setCreator("HarnessLab")
    for rect in layout.rectangles:
        pdf.setFillColor(rect.color)
        pdf.rect(rect.x, _HEIGHT - rect.y - rect.height, rect.width, rect.height, fill=1, stroke=0)
    pdf.setLineWidth(layout.route_width)
    for route in layout.routes:
        pdf.setStrokeColor(route.color)
        path = pdf.beginPath()
        for (start_x, start_y), (end_x, end_y) in route.segments:
            path.moveTo(start_x, _HEIGHT - start_y)
            path.lineTo(end_x, _HEIGHT - end_y)
        pdf.drawPath(path)
        pdf.setFillColor(route.color)
        for x, y in route.markers:
            pdf.circle(x, _HEIGHT - y, layout.marker_radius, fill=1, stroke=0)
    for item in layout.texts:
        pdf.setFillColor(item.color)
        pdf.setFont(item.font, item.size)
        pdf.drawString(item.x, _HEIGHT - item.y, item.value)
    pdf.showPage()
    pdf.save()


def _csv_text(value: str) -> str:
    if value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(_FORMULA_PREFIXES):
        return "'" + value
    return value


def export_pin_csv(document: DiagramDocument, destination: Path) -> None:
    """Write one UTF-8 CSV row per pin in declaration order."""
    net_ids = {endpoint: net.id for net in document.nets for endpoint in net.endpoints}
    with destination.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, quoting=csv.QUOTE_ALL)
        writer.writerow(("module", "connector", "pin", "label", "category", "status", "net_id"))
        for module, connector in _connectors(document):
            for pin in connector.pins:
                endpoint = Endpoint(module.id, connector.id, pin.number)
                values = (
                    module.id, connector.id, pin.number, pin.label, pin.category, pin.status,
                    net_ids.get(endpoint, ""),
                )
                writer.writerow(map(_csv_text, values))
