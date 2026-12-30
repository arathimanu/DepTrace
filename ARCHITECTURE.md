# DepTrace architecture

This document describes the implementation currently in the repository. For installation and run commands, see [README.md](README.md).

## 1. System architecture

DepTrace has a React single-page frontend, a synchronous FastAPI backend, and Neo4j as its graph store. The backend resolves uploaded requirements with pip, queries OSV over HTTP, and persists project scan data. A separate Python script ingests PyPI package metadata into the ecosystem graph.

```mermaid
flowchart LR
    User[User]
    UI[React pages and Cytoscape.js]
    API[FastAPI app]
    Resolver[dependency_resolver.py]
    Scanner[vulnerability_scanner.py]
    Graph[graph_service.py]
    Explorer[ecosystem_service.py]
    Ingest[pypi_to_neo4j.py]
    PyPI[PyPI JSON API]
    OSV[OSV API]
    DB[(Neo4j Community)]

    User --> UI
    UI <-->|HTTP JSON and multipart upload| API
    API --> Resolver
    API --> Scanner
    API --> Graph
    API --> Explorer
    Resolver -->|pip dry-run report| API
    Scanner <-->|package-version queries| OSV
    Scanner --> DB
    Graph <-->|scan records and graph queries| DB
    Explorer <-->|ecosystem graph queries| DB
    Ingest --> PyPI
    Ingest --> DB
```

### Frontend responsibilities

- `Dashboard.jsx` displays scan history, backend/database health, and statistics.
- `ScanResults.jsx` loads a scan from its URL resolution ID, shows the scan summary and findings, and hosts the project dependency graph and impact analysis.
- `EcosystemExplorer.jsx` searches packages, displays popular packages, and opens reverse-dependency and network views.
- `DependencyGraph.jsx` requests a resolution graph and renders it with Cytoscape.js. The ecosystem network is rendered by `EcosystemGraph.jsx`.
- `services/api.js` uses Axios with base URL `http://127.0.0.1:8000`.

The frontend routes are `/`, `/results/:resolutionId`, and `/ecosystem`. A direct visit or refresh of a results route loads persisted results from FastAPI using the resolution ID.

### Backend responsibilities

- `main.py` defines HTTP routes, validates upload and query inputs, maps service exceptions to HTTP responses, and configures local Vite CORS origins.
- `dependency_resolver.py` invokes pip in a subprocess and converts the JSON report into package and dependency records.
- `graph_service.py` writes and reads scan-specific graph data, computes history/dashboard values, and returns graph and impact data.
- `vulnerability_scanner.py` queries OSV, groups vulnerability records, writes vulnerability associations, and records query status on each resolution's `CONTAINS` relationship.
- `ecosystem_service.py` reads package search, popular package, reverse-dependant, and bounded network data from Neo4j.
- `database/neo4j.py` loads the root `.env` and creates the shared Neo4j driver.
- `pypi_to_neo4j.py` is a separate bounded, resumable PyPI metadata ingester; it is not invoked by a project scan.

## 2. End-to-end scan workflow

```mermaid
sequenceDiagram
    actor User
    participant UI as React frontend
    participant API as FastAPI
    participant Pip as pip resolver
    participant DB as Neo4j
    participant OSV as OSV API

    User->>UI: Select requirements.txt and start scan
    UI->>API: POST /scan (multipart file)
    API->>API: Validate filename, size, UTF-8, requirements
    API->>Pip: pip install --dry-run --ignore-installed --report ... -r file
    Pip-->>API: Resolved package metadata and requested flags
    API->>API: Build resolved dependency edges from requires_dist
    API->>DB: Save Project, Resolution, PackageVersion and resolved edges
    loop Each resolved package version
        API->>OSV: POST /v1/query (PyPI package name and version)
        OSV-->>API: Vulnerabilities, or successful empty response
        API->>DB: Save matches and set this resolution's query status
    end
    API-->>UI: Scan summary and package vulnerability results
    UI->>API: GET /scans/{resolutionId}, graph, and impact reads
    UI-->>User: Scan Results, graph, and impact views
```

The upload limit is 1 MiB. The backend reads at most one byte beyond the limit to detect an oversized file. Unsupported pip option lines and direct URL requirements are rejected before invoking pip. Resolution is bounded by a 300-second subprocess timeout. pip runs with `--dry-run`, so resolved packages are not installed into the backend environment; metadata generation for source distributions can still run package build-backend code.

OSV requests use a 30-second timeout, up to three attempts for transient HTTP/network errors, and a 0.2-second interval between package queries. A valid response with no `vulns` property is treated as an empty match list, as observed from live OSV responses. Invalid payloads and request errors remain failed checks, not clean results. Vulnerability changes for a package version are written in a Neo4j managed transaction; project graph creation also uses one managed write transaction.

## 3. Neo4j graph model

Project scan records and the PyPI ecosystem share `Package` nodes. `PackageVersion` nodes represent resolved concrete versions and are shared by the same canonical package/version across resolutions.

```mermaid
graph LR
    Project[Project\nid, name, created_at]
    Resolution[Resolution\nid, created_at, python_version, platform]
    Package[Package\nname, latest_version and PyPI metadata]
    Version[PackageVersion\nid, name, version, OSV cache fields]
    Vulnerability[Vulnerability\nid, aliases, summary, dates, ranges, CVSS vectors]

    Project -->|HAS_RESOLUTION| Resolution
    Resolution -->|CONTAINS\ndirect, osv_query_status, osv_match_count| Version
    Package -->|HAS_VERSION| Version
    Version -->|RESOLVED_DEP\nresolution_id, requirement| Version
    Vulnerability -->|AFFECTS| Version
    Package -->|REQUIRES\nrequirement| Package
```

### Nodes and relationships

| Element | Important implementation properties |
| --- | --- |
| `Project` | `id`, `name`, `created_at` |
| `Resolution` | `id`, `created_at`, `python_version`, `platform` |
| `Package` | Canonicalized `name`; ecosystem ingestion also sets `latest_version` and PyPI metadata status/properties |
| `PackageVersion` | `id` formatted as `name@version`, plus `name` and `version`; scanner cache properties include `osv_last_checked`, `osv_match_count`, and `osv_query_status` |
| `Vulnerability` | OSV `id`, aliases/source IDs, summary/details, dates, CVSS score vectors, references, and serialized affected ranges |
| `(:Project)-[:HAS_RESOLUTION]->(:Resolution)` | Associates a project record with a resolution |
| `(:Resolution)-[:CONTAINS]->(:PackageVersion)` | Resolution membership; relationship properties include `direct`, `osv_query_status`, and `osv_match_count` |
| `(:Package)-[:HAS_VERSION]->(:PackageVersion)` | Links ecosystem package to a concrete project package version |
| `(:PackageVersion)-[:RESOLVED_DEP]->(:PackageVersion)` | A dependency edge for one resolution; properties include `resolution_id` and original requirement text |
| `(:Vulnerability)-[:AFFECTS]->(:PackageVersion)` | Associates a known vulnerability with an exact package version; this association is shared wherever that version is reused |
| `(:Package)-[:REQUIRES]->(:Package)` | PyPI metadata dependency relation in the ecosystem graph; it is not proof of installation in a particular project |

The `CONTAINS` relationship carries resolution-specific OSV status. This matters because an identical `PackageVersion` can be included in multiple resolutions, while vulnerability associations are attached to the shared package-version node.

### Dependency resolution records

The pip JSON report supplies package metadata, including whether an item was requested directly. DepTrace canonicalizes names and records the normalized version. It walks each resolved package's `requires_dist` entries, applies version specifiers and environment markers, and emits an edge only when the child package is present in the resolved set. Direct/transitive classification is based on pip's `requested` flag.

## 4. Vulnerability lookup and storage

For each resolved `(name, version)`, the backend POSTs a package query to `https://api.osv.dev/v1/query` with ecosystem `PyPI`. OSV vulnerability entries are grouped using their primary IDs and aliases. Withdrawn entries are excluded from active findings. Stored details include the IDs/aliases, summary and details, published/modified values, references, affected data, and available severity vectors. Missing CVSS information stays unavailable and is displayed as Unknown/Not available by the UI.

The scanner merges a `Vulnerability` node by ID and creates `AFFECTS` to the corresponding `PackageVersion`. A successful request updates that resolution's `CONTAINS.osv_query_status` to `completed`, including a successful zero-match response. A failed request records `failed`. Scan results and history use these relationship statuses to distinguish completed, partial, failed, and unrecorded scans.

## 5. Ecosystem ingestion and exploration

`pypi_to_neo4j.py` reads seed names from `ecosystem_seeds.txt`, requests package JSON metadata from PyPI, canonicalizes package names and dependency names, and writes `Package` nodes and `REQUIRES` edges. Traversal is bounded by configured package count and depth; the documented default command uses 5,000 packages, four dependency hops, and a 0.2-second request interval. Successful metadata is reused for 90 days by default and failed requests have a retry delay. This ingestion script is an explicit operation and is not run as part of scan upload.

`ecosystem_service.py` provides package substring search, popular packages ordered by distinct direct dependant count, reverse dependency traversal with shortest-depth classification, and a bounded network response. Reverse analysis defaults to five hops. Network responses have node/edge bounds and return truncation flags when the result is capped. Explorer `REQUIRES` edges represent package metadata, not resolved project edges.

The scalability report records the verified expanded ecosystem at 8,541 `Package` nodes and 55,274 `REQUIRES` relationships, with no duplicate canonical package names or duplicate package parent/child pairs at the time of its check.

## 6. HTTP API

The implementation is in `backend/app/main.py`. FastAPI's generated Swagger UI is available at `/docs` while the backend is running.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/` | Basic API welcome response |
| `GET` | `/health` | Backend availability and live Neo4j connectivity status |
| `GET` | `/dashboard/summary` | Dynamic scan, package, vulnerable package-version, and match totals |
| `POST` | `/scan` | Validate, resolve, persist, and OSV-scan an uploaded requirements file |
| `GET` | `/scans` | Scan history with project name, counts, date, and status |
| `GET` | `/scans/{resolution_id}` | Persisted metadata, resolved packages, vulnerability matches, and relationship count |
| `GET` | `/resolutions/{resolution_id}/graph` | Project-specific nodes and resolved dependency edges for Cytoscape |
| `GET` | `/resolutions/{resolution_id}/impact` | Vulnerable packages and reverse resolved-dependency paths in the resolution |
| `GET` | `/ecosystem/packages/search?q=...&limit=...` | Search ecosystem package names (limit 1–50; text maximum 100 characters) |
| `GET` | `/ecosystem/packages/popular?limit=...` | Packages with the most distinct direct dependants (limit 1–100) |
| `GET` | `/ecosystem/packages/{package_name}/dependants?max_depth=...` | Reverse dependants classified by shortest depth (depth 1–5) |
| `GET` | `/ecosystem/packages/{package_name}/network?max_depth=...&max_nodes=...` | Bounded ecosystem package network (depth 1–3, node limit 10–250) |

## 7. Scan history and Dashboard calculations

- **Total scans:** distinct `Resolution` nodes linked from a `Project` by `HAS_RESOLUTION`.
- **Packages analysed:** sum of distinct package-version memberships per resolution (`(resolution_id, package_version_id)` pairs). A repeated version in another scan counts again.
- **Vulnerable packages:** distinct `PackageVersion` nodes linked to at least one `Vulnerability` and included in a resolution. This is a distinct package-version count, not a CVE count.
- **Vulnerability matches:** distinct `(resolution_id, package_version_id, vulnerability_id)` triples. One vulnerability affecting one version in two scans counts once per scan.
- **History package counts:** distinct package versions on a resolution's `CONTAINS` relationships; direct count uses `CONTAINS.direct`, and transitive is total minus direct.
- **History vulnerability matches and vulnerable packages:** distinct vulnerability IDs and distinct affected package-version IDs associated with that resolution's contained package versions.
- **Scan status:** `Completed` when every contained package query is completed; `Failed` when all recorded package queries failed; `Partial` when successful and failed statuses are mixed; `Not recorded` when there are no recorded OSV statuses.

## 8. Verification and limitations

Verified in the recorded local test environment:

- Small, medium, and large fixtures resolved to 12, 61, and 255 packages. Their dependency relationship counts were 11, 80, and 478.
- The small live scan completed 12 OSV queries and returned four matches across two vulnerable packages. Results, history, graph, impact, and Dashboard data agreed.
- Thirteen backend reliability tests passed; backend syntax check, frontend lint, and frontend production build passed.
- Browser tests verified the saved small graph, edge highlighting, pan, and Fit Graph control.

Not verified in a browser: medium/large graph rendering, responsive graph resize, and reliable wheel zoom. Node clicks did not produce clear selection feedback, and the current graph UI does not include a reset-layout control. The production build currently emits a large JavaScript chunk warning. See [END_TO_END_TEST_REPORT.md](backend/END_TO_END_TEST_REPORT.md) and [SCALABILITY.md](backend/SCALABILITY.md) for full test details and benchmark scope.
