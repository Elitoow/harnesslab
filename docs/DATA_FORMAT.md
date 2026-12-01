# HarnessLab JSON format

Use a UTF-8 JSON object. All fields in the table are required. Strings must contain a non-whitespace character and use characters allowed by XML 1.0. Identifiers and pin numbers are matched as exact strings, including case and any leading zeroes.

| Object | Required fields |
| --- | --- |
| Document | `schema_version` (integer `1`), `title` (string), `modules` (module array), `nets` (net array) |
| Module | `id`, `label`, `connectors` (connector array) |
| Connector | `id`, `label`, `pins` (pin array) |
| Pin | `number` (string), `label`, `category`, `status` |
| Net | `id`, `label`, `category`, `endpoints` (endpoint array); optional `category_exception` explanation |
| Endpoint | `module_id`, `connector_id`, `pin_number` |

Unless specified otherwise, fields in the table are strings. Extra fields are ignored. Duplicate keys in any JSON object, including objects in ignored metadata, are rejected before schema validation. Module and net IDs must each be unique within the document. Connector IDs are unique within a module and pin numbers are unique within a connector. Every endpoint references a declared module, connector, and pin. A net requires at least two distinct endpoints. A `connected` pin must be in exactly one net. Other pin states have no net membership.

Pin and net categories may be `supply`, `return`, `signal`, `control`, `generic`, or `unknown`. Specific categories (`supply`, `return`, `signal`, `control`) on a net and all connected pins must match. When specific categories diverge, add a non-empty `category_exception` to that net to retain the supplied data and produce an explicit diagnostic. An exception is not interpreted as correctness. `generic` and `unknown` are retained unchanged and produce an indeterminate consistency diagnostic. This check is metadata consistency only; it does not determine electrical compatibility. Categories describe how to label and color the diagram, not physical wire colors. Connections follow the declared endpoint lists.

| Pin status | Meaning |
| --- | --- |
| `connected` | The input gives an explicit net for the pin. |
| `open` | The pin is declared open. |
| `pending` | The connection is pending. |
| `not_documented` | The connection state lacks documentation. |
| `absent` | The position is declared to have no pin. |

The [synthetic example](../examples/synthetic-demo.json) shows all statuses. CSV follows module, connector, and pin declaration order and has one row for each declared pin. Its header is `module,connector,pin,label,category,status,net_id`. The `module` and `connector` columns contain IDs, and `net_id` is empty for pins outside nets. CSV quotes all fields and prepends an apostrophe to values that could be interpreted as spreadsheet formulas. Use JSON when reading canonical labels or connection data back into another tool.
