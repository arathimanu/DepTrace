# DepTrace

**Graph-Based Python Dependency Vulnerability Analyzer**

DepTrace resolves a Python project's direct and transitive dependencies, checks the resolved package versions against OSV, and presents the findings alongside the project's dependency graph and ecosystem context.

## Problem and motivation

Python applications depend on packages that depend on other packages. A vulnerability in a transitive dependency can affect a project even when that package is not listed directly in its requirements file. DepTrace makes the resolved dependency set visible, checks exact package versions for known OSV records, and helps users inspect dependency relationships and potential impact.

## Project objectives

- Resolve dependency versions from an uploaded `requirements.txt` with pip.
- Persist project-specific resolution graphs and vulnerability associations in Neo4j.
- Report vulnerability findings and whether OSV checks completed.
- Provide graph, impact, scan-history, dashboard, and ecosystem views in one application.
- Keep the implementation based on common Python and React tooling.

## Features

- Upload a Python `requirements.txt` file (maximum 1 MiB).
- Resolve direct and transitive dependencies using pip's dry-run report.
- Store projects, resolutions, package versions, and resolved relationships in Neo4j.
- Query OSV for every resolved package version and retain per-resolution query status.
- Display vulnerability IDs, summaries, aliases, dates, affected ranges, and available CVSS details.
- Visualize a project's resolved dependencies with Cytoscape.js.
- Analyze reverse impact paths from vulnerable packages through the project's dependency graph.
- Search the wider PyPI package graph, view popular packages, reverse dependants, dependency depths, and bounded network graphs.
- Reopen persisted scans, review recent scan history, and see dynamic Dashboard statistics and backend/database health.

## Technology stack

| Technology | Role |
| --- | --- |
| React and JavaScript | Dashboard, scan results, and Ecosystem Explorer UI |
| Vite | Frontend development server and production build |
| CSS | Application styling and responsive page layout |
| Cytoscape.js | Interactive project dependency and ecosystem network graphs |
| Python | Backend services and ingestion utilities |
| FastAPI | HTTP API, upload validation, and API documentation |
| pip | Dry-run dependency resolution and JSON installation report |
| Neo4j Community and Cypher | Persistent project-resolution graph and PyPI ecosystem graph |
| PyPI JSON API | Package metadata used by the ecosystem ingester |
| OSV API | Known vulnerability lookup by package ecosystem and version |

## Architecture

The React app calls FastAPI at `http://127.0.0.1:8000`. FastAPI uses pip to resolve an uploaded file, writes the resulting scan graph to Neo4j, and queries OSV for resolved versions. The frontend loads persisted scan results by resolution ID, so direct navigation and refresh work. A separate backend ingestion script can populate the broader PyPI metadata graph.

```mermaid
flowchart LR
    Browser[React + Cytoscape.js]
    API[FastAPI]
    Pip[pip resolver]
    OSV[OSV API]
    Neo4j[(Neo4j)]
    PyPI[PyPI JSON API]
    Ingest[pypi_to_neo4j.py]

    Browser -->|upload and read API| API
    API --> Pip
    API -->|project scan graph and findings| Neo4j
    API -->|version queries| OSV
    Ingest -->|package metadata| PyPI
    Ingest -->|Package and REQUIRES graph| Neo4j
    Browser -->|history, graph, impact, ecosystem| API
```

More implementation detail and the graph model are in [ARCHITECTURE.md](ARCHITECTURE.md).

## Repository structure

```text
DepTrace/
├── .env.example
├── README.md
├── ARCHITECTURE.md
├── backend/
│   ├── app/
│   │   ├── database/neo4j.py
│   │   ├── main.py
│   │   └── services/
│   │       ├── dependency_resolver.py
│   │       ├── ecosystem_service.py
│   │       ├── graph_service.py
│   │       └── vulnerability_scanner.py
│   ├── tests/test_reliability.py
│   ├── scalability_requirements/
│   │   ├── small.txt
│   │   ├── medium.txt
│   │   └── large.txt
│   ├── benchmark_scalability.py
│   ├── pypi_to_neo4j.py
│   ├── ecosystem_seeds.txt
│   ├── requirements.txt
│   ├── SCALABILITY.md
│   └── END_TO_END_TEST_REPORT.md
└── frontend/
    ├── src/
    │   ├── components/
    │   ├── pages/
    │   ├── services/api.js
    │   ├── App.jsx
    │   ├── App.css
    │   └── index.css
    ├── package.json
    └── vite.config.js
```

## Prerequisites

- Python 3.12 is the version used by the recorded scalability and end-to-end runs.
- Node.js and npm compatible with the Vite version in `frontend/package.json`.
- Docker Desktop (or another Docker Engine) for a local Neo4j Community container.
- Network access to PyPI during dependency resolution and to OSV during vulnerability scans. PyPI access is also needed if you run ecosystem ingestion.

## Installation and startup

### 1. Create a Python environment and install the backend requirements

From the repository root, in PowerShell:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements.txt
Copy-Item .env.example .env
```

Edit `.env` and set `NEO4J_PASSWORD` to the password configured for your local Neo4j container. The other example values target Neo4j on `127.0.0.1:7687`. Keep `.env` private; it is ignored by Git.

For bash, activate with `source venv/bin/activate` and copy the template with `cp .env.example .env`.

### 2. Start Neo4j Community

The repository does not include a Compose file. To create a persistent local container from PowerShell, use your own password in place of the example:

```powershell
docker run --name deptrace-neo4j `
  --publish 7474:7474 --publish 7687:7687 `
  --env NEO4J_AUTH=neo4j/change-this-local-password `
  --volume deptrace-neo4j-data:/data `
  neo4j:5-community
```

Set the same password in `.env`. On later runs, start the existing container with `docker start deptrace-neo4j`. This example creates a local database volume; it does not load the expanded ecosystem data. If you already have the DepTrace database, use its existing connection values instead of creating another database container.

### 3. Start the FastAPI backend

In a terminal from the repository root, with the Python environment active:

```powershell
Set-Location backend
python -m uvicorn app.main:app --reload
```

The API listens at `http://127.0.0.1:8000`. The interactive API documentation is at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs). The frontend's API client is configured for this address.

### 4. Start the React frontend

In a second terminal from the repository root:

```powershell
Set-Location frontend
npm install
npm run dev
```

Open [http://localhost:5173](http://localhost:5173). The backend CORS configuration allows the Vite origins `http://localhost:5173` and `http://127.0.0.1:5173`.

## Using DepTrace

1. Open the Dashboard and choose a `requirements.txt` file.
2. Start the scan. DepTrace validates the text, asks pip to resolve it, stores the resulting graph, and queries OSV for each resolved package version.
3. Review the returned Scan Results. The summary separates successful and failed OSV queries; a failed query is not presented as a clean result.
4. Inspect package-grouped vulnerability findings and available OSV/CVSS information.
5. Explore the dependency graph and the dependency impact analysis.
6. Open the Dashboard history row to revisit a saved scan. Results use `/results/:resolutionId` and are fetched from the API after refresh.
7. Open Ecosystem Explorer to search PyPI metadata packages, inspect reverse dependency depths, and view bounded package networks.

## Optional ecosystem ingestion

`backend/pypi_to_neo4j.py` fetches PyPI JSON metadata and adds or updates ecosystem `Package` nodes and `REQUIRES` relationships. It writes to the configured Neo4j database, so run it only when you intend to populate or refresh that database. From `backend/`:

```powershell
python pypi_to_neo4j.py --max-packages 5000 --max-depth 4 --request-interval 0.2
```

The default seed list is `backend/ecosystem_seeds.txt`; the script has additional options for seeds, timeouts, retries, refresh policy, and logs. See [SCALABILITY.md](backend/SCALABILITY.md) before running ingestion or graph benchmarks.

## Testing

From `backend/` with backend requirements installed:

```powershell
python -m unittest discover -s tests -v
python -m compileall -q app
```

From `frontend/`:

```powershell
npm run lint
npm run build
```

To re-run dependency fixture measurements without OSV scans, use `python benchmark_scalability.py` from `backend/`. The optional `--measure-graph` mode rolls back graph writes. The optional `--osv-sample N` mode makes a capped OSV sample; it is off by default. See [END_TO_END_TEST_REPORT.md](backend/END_TO_END_TEST_REPORT.md) for tested cases and live results.

## Verified project state

The recorded tests found 8,541 ecosystem `Package` nodes and 55,274 `REQUIRES` relationships. The small, medium, and large fixtures resolved to 12, 61, and 255 packages. The backend reliability suite passed 13 tests; frontend lint and production build passed. The live end-to-end small scan resolved 12 packages and completed all 12 OSV checks. Browser testing verified the saved small graph and main navigation flow.

These results describe the tested local environment. Medium and large graph rendering, responsive resizing, and reliable wheel zoom have not been verified in a browser; the build emits a large JavaScript chunk warning. See the end-to-end report for all limitations.

## Known limitations

- pip's dry-run avoids installing resolved packages, but source distributions may still run build-backend code to produce metadata. Run scans for untrusted requirements in an appropriately isolated environment.
- OSV lookups are sequential per resolved version, with a request timeout and bounded transient retries; large scans can take time.
- Ecosystem `REQUIRES` edges describe published package metadata and potential dependency reach. They do not prove that a project installs a package or that a specific version is affected.
- The project is a local development/semester application and does not implement user authentication or multi-tenant access control.
- Browser verification gaps and current UI controls are listed in the end-to-end report.

## Future improvements

- Add automated browser coverage for 61- and 255-node persisted graphs, viewport resizing, graph zoom, and node-selection feedback.
- Improve graph layout controls, including a clearly testable reset action.
- Consider background scan jobs and progress reporting for larger resolutions.
- Add deployment hardening and access control if the application is exposed beyond a trusted local environment.
- Address frontend bundle-size warnings if the UI grows further.
