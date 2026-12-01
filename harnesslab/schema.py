"""Load and validate HarnessLab schema version 1."""

from dataclasses import dataclass
import json
from pathlib import Path
import re
from typing import Iterator


class SchemaError(ValueError):
    """A document could not be read, decoded, or validated."""


@dataclass(frozen=True)
class Pin:
    number: str
    label: str
    category: str
    status: str


@dataclass(frozen=True)
class Connector:
    id: str
    label: str
    pins: tuple[Pin, ...]


@dataclass(frozen=True)
class Module:
    id: str
    label: str
    connectors: tuple[Connector, ...]


@dataclass(frozen=True)
class Endpoint:
    module_id: str
    connector_id: str
    pin_number: str


@dataclass(frozen=True)
class Net:
    id: str
    label: str
    category: str
    endpoints: tuple[Endpoint, ...]
    category_exception: str | None = None


@dataclass(frozen=True)
class DiagramDocument:
    schema_version: int
    title: str
    modules: tuple[Module, ...]
    nets: tuple[Net, ...]
    diagnostics: tuple[str, ...] = ()


_CATEGORIES = ("supply", "return", "signal", "control", "generic", "unknown")
_GENERIC_CATEGORIES = frozenset(("generic", "unknown"))
_PIN_STATES = ("connected", "open", "pending", "not_documented", "absent")
_TYPE_NAMES = {int: "an integer", list: "an array", str: "a non-empty string"}
# Complement of XML 1.0 Fifth Edition's Char production.
_INVALID_XML_CHAR = re.compile(r"[\x00-\x08\x0B\x0C\x0E-\x1F\uD800-\uDFFF\uFFFE\uFFFF]")


def _object(raw: object, path: str) -> dict[str, object]:
    if not isinstance(raw, dict):
        raise SchemaError(f"{path}: expected an object")
    return raw


def _field[T](record: dict[str, object], path: str, key: str, expected: type[T]) -> T:
    field_path = f"{path}.{key}"
    if key not in record:
        raise SchemaError(f"{field_path}: required field is missing")
    value = record[key]
    if not isinstance(value, expected) or (expected is int and isinstance(value, bool)):
        raise SchemaError(f"{field_path}: expected {_TYPE_NAMES[expected]}")
    if isinstance(value, str):
        invalid = _INVALID_XML_CHAR.search(value)
        if invalid:
            raise SchemaError(
                f"{field_path}: XML 1.0 forbids character U+{ord(invalid[0]):04X}"
            )
        if not value.strip():
            raise SchemaError(f"{field_path}: expected a non-empty string")
    return value


def _choice(
    record: dict[str, object], path: str, key: str, choices: tuple[str, ...]
) -> str:
    value = _field(record, path, key, str)
    if value not in choices:
        raise SchemaError(f"{path}.{key}: expected one of {', '.join(choices)}")
    return value


def _records(
    record: dict[str, object], path: str, key: str
) -> Iterator[tuple[dict[str, object], str]]:
    for index, item in enumerate(_field(record, path, key, list)):
        item_path = f"{path}.{key}[{index}]"
        yield _object(item, item_path), item_path


def _unique_field(
    record: dict[str, object], path: str, key: str, seen: set[str]
) -> str:
    value = _field(record, path, key, str)
    if value in seen:
        raise SchemaError(f"{path}.{key}: duplicate {key} {value!r}")
    seen.add(value)
    return value


def _parse_modules(root: dict[str, object]) -> tuple[Module, ...]:
    modules = []
    module_ids: set[str] = set()
    for module, module_path in _records(root, "$", "modules"):
        module_id = _unique_field(module, module_path, "id", module_ids)
        module_label = _field(module, module_path, "label", str)
        connectors = []
        connector_ids: set[str] = set()
        for connector, connector_path in _records(module, module_path, "connectors"):
            connector_id = _unique_field(connector, connector_path, "id", connector_ids)
            connector_label = _field(connector, connector_path, "label", str)
            pins = []
            pin_numbers: set[str] = set()
            for pin, pin_path in _records(connector, connector_path, "pins"):
                pins.append(
                    Pin(
                        number=_unique_field(pin, pin_path, "number", pin_numbers),
                        label=_field(pin, pin_path, "label", str),
                        category=_choice(pin, pin_path, "category", _CATEGORIES),
                        status=_choice(pin, pin_path, "status", _PIN_STATES),
                    )
                )
            connectors.append(Connector(connector_id, connector_label, tuple(pins)))
        modules.append(Module(module_id, module_label, tuple(connectors)))
    return tuple(modules)


def _parse_nets(
    root: dict[str, object], modules: tuple[Module, ...]
) -> tuple[tuple[Net, ...], tuple[str, ...]]:
    module_ids = {module.id for module in modules}
    connector_ids: set[tuple[str, str]] = set()
    pins_by_endpoint: dict[Endpoint, tuple[Pin, str]] = {}
    for module_index, module in enumerate(modules):
        for connector_index, connector in enumerate(module.connectors):
            connector_ids.add((module.id, connector.id))
            for pin_index, pin in enumerate(connector.pins):
                path = f"$.modules[{module_index}].connectors[{connector_index}].pins[{pin_index}]"
                pins_by_endpoint[Endpoint(module.id, connector.id, pin.number)] = (pin, path)

    nets = []
    diagnostics = []
    net_ids: set[str] = set()
    assigned: set[Endpoint] = set()
    for net, net_path in _records(root, "$", "nets"):
        net_id = _unique_field(net, net_path, "id", net_ids)
        net_label = _field(net, net_path, "label", str)
        category = _choice(net, net_path, "category", _CATEGORIES)
        category_exception = net.get("category_exception")
        if category_exception is not None:
            if not isinstance(category_exception, str) or not category_exception.strip():
                raise SchemaError(
                    f"{net_path}.category_exception: expected a non-empty string"
                )
        endpoints = []
        seen: set[Endpoint] = set()
        for record, path in _records(net, net_path, "endpoints"):
            endpoint = Endpoint(
                module_id=_field(record, path, "module_id", str),
                connector_id=_field(record, path, "connector_id", str),
                pin_number=_field(record, path, "pin_number", str),
            )
            if endpoint.module_id not in module_ids:
                raise SchemaError(f"{path}.module_id: unknown module {endpoint.module_id!r}")
            if (endpoint.module_id, endpoint.connector_id) not in connector_ids:
                raise SchemaError(
                    f"{path}.connector_id: unknown connector {endpoint.connector_id!r}"
                )
            if endpoint not in pins_by_endpoint:
                raise SchemaError(f"{path}.pin_number: unknown pin {endpoint.pin_number!r}")
            if endpoint in seen:
                raise SchemaError(f"{path}: duplicate endpoint")
            if endpoint in assigned:
                raise SchemaError(f"{path}: endpoint already assigned to another net")

            pin, _ = pins_by_endpoint[endpoint]
            if pin.status != "connected":
                raise SchemaError(f"{path}: expected a connected pin, found {pin.status!r}")
            seen.add(endpoint)
            endpoints.append(endpoint)

        if len(endpoints) < 2:
            raise SchemaError(f"{net_path}.endpoints: expected at least two unique endpoints")
        assigned.update(seen)
        endpoint_categories = {pins_by_endpoint[endpoint][0].category for endpoint in endpoints}
        specific_pin_categories = endpoint_categories - _GENERIC_CATEGORIES
        category_diverges = (
            category not in _GENERIC_CATEGORIES
            and any(pin_category != category for pin_category in specific_pin_categories)
        ) or len(specific_pin_categories) > 1
        has_generic = category in _GENERIC_CATEGORIES or bool(
            endpoint_categories & _GENERIC_CATEGORIES
        )
        if category_diverges:
            if not category_exception:
                raise SchemaError(
                    f"{net_path}.category: differs from connected pin categories; "
                    "add a non-empty category_exception to document the discrepancy"
                )
            diagnostics.append(
                f"{net_path}: documented category exception for {net_id!r}: "
                f"{category_exception.strip()}"
            )
        elif category_exception:
            raise SchemaError(
                f"{net_path}.category_exception: only valid when specific categories diverge"
            )
        if has_generic:
            diagnostics.append(
                f"{net_path}: category consistency is indeterminate for {net_id!r} "
                "because a generic or unknown category is present"
            )
        nets.append(Net(net_id, net_label, category, tuple(endpoints), category_exception))

    for endpoint, (pin, path) in pins_by_endpoint.items():
        if pin.status == "connected" and endpoint not in assigned:
            raise SchemaError(f"{path}.status: connected pin must belong to exactly one net")
    return tuple(nets), tuple(diagnostics)


def validate_document(raw: object) -> DiagramDocument:
    """Validate a decoded JSON value and preserve its declaration order."""
    root = _object(raw, "$")
    version = _field(root, "$", "schema_version", int)
    if version != 1:
        raise SchemaError(f"$.schema_version: unsupported version {version}; expected 1")
    title = _field(root, "$", "title", str)
    modules = _parse_modules(root)
    nets, diagnostics = _parse_nets(root, modules)
    return DiagramDocument(version, title, modules, nets, diagnostics)


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"{value!r} is not a JSON value")


class _DuplicateJSONKey(ValueError):
    """A JSON object repeats a key before schema interpretation."""


def _object_without_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    record: dict[str, object] = {}
    for key, value in pairs:
        if key in record:
            raise _DuplicateJSONKey(f"duplicate JSON object key {key!r}")
        record[key] = value
    return record


def load_document(path: Path) -> DiagramDocument:
    """Read a UTF-8 JSON file and validate its document."""
    try:
        source = path.read_text(encoding="utf-8")
    except OSError as error:
        raise SchemaError(f"{path}: could not read file: {error.strerror}") from error
    except UnicodeDecodeError as error:
        raise SchemaError(f"{path}: could not decode UTF-8: {error.reason}") from error

    try:
        raw = json.loads(
            source,
            parse_constant=_reject_json_constant,
            object_pairs_hook=_object_without_duplicate_keys,
        )
    except json.JSONDecodeError as error:
        raise SchemaError(
            f"{path}: invalid JSON at line {error.lineno}, column {error.colno}: {error.msg}"
        ) from error
    except (ValueError, RecursionError) as error:
        raise SchemaError(f"{path}: invalid JSON: {error}") from error

    try:
        return validate_document(raw)
    except SchemaError as error:
        raise SchemaError(f"{path}: {error}") from error
