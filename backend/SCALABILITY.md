# Dataset expansion and scalability checks

## Existing ecosystem graph

The graph stores canonical `Package.name` nodes and metadata-declared
`(:Package)-[:REQUIRES]->(:Package)` edges. These edges describe PyPI metadata;
they do not mean a dependency is installed by a particular project. Optional
requirements are stored as metadata edges. As in the existing ingester, marker
evaluation uses the current Python environment when deciding which dependencies
to follow during bounded expansion.

## Bounded, resumable PyPI ingestion

From the `backend` directory, run:

```powershell
python pypi_to_neo4j.py --max-packages 5000 --max-depth 4 --request-interval 0.2
```

The curated seed list spans machine learning, data science, web frameworks,
databases, security, testing, automation, and scientific packages. The crawler
uses breadth-first expansion, canonicalizes names with `packaging`, applies a
five-request-per-second default, uses a 15 second timeout and retries transient
requests. It only follows dependencies to four hops by default.

Successful metadata is marked on the existing `Package` node and reused for 90
days. Failed requests are logged and retried after 12 hours when the package
node already exists. A unique `Package.name` constraint is created only after
the script confirms that no duplicate names exist; existing duplicate data is
never silently changed. PyPI relationships are merged by their parent and child
nodes.

The default log is `backend/logs/pypi_ingestion.log`. Rerun the same command to
resume: successfully processed nodes remain fresh and the graph traversal
continues through their existing metadata edges. Use `--refresh-days 0` only
when a deliberate full metadata refresh is wanted.

## Reproducible project sizes

Pinned fixtures live in `scalability_requirements/`:

- `small.txt`: the prior Flask and Requests project.
- `medium.txt`: API, database, data-science, and test dependencies.
- `large.txt`: a multi-domain Python workload with larger transitive closure.

Run dependency-resolution measurements without scanning OSV:

```powershell
python benchmark_scalability.py
```

The report is written to `backend/scalability_results.json`. It records the
Python and platform versions, resolver time, direct and transitive counts,
total packages, and metadata dependency edges. Resolution uses the existing
pip `--dry-run --ignore-installed --report` workflow and does not install the
packages.

Optional checks:

```powershell
python benchmark_scalability.py --measure-graph --api-base-url http://127.0.0.1:8000
python benchmark_scalability.py --osv-sample 10
```

The graph benchmark executes the same resolution graph writes in a Neo4j
transaction and rolls that transaction back, so it leaves no projects or scan
history records. The OSV option is a sequential, read-only sample, defaults to
no OSV requests, and waits one second between requests. Do not repeatedly scan
the full large fixture against OSV.

## Limits of the measurements

Resolver measurements require access to PyPI. Graph and endpoint measurements
require the local Neo4j and FastAPI services. The Python benchmark does not
measure browser Cytoscape paint/layout time; use the browser performance panel
with the dependency graph for that measurement. The Explorer already bounds
network responses in its service; test graph usability at the small, medium,
and large resolved node counts before changing those limits.

## Live verification recorded for this milestone

The local graph started at 4,743 packages and 21,976 `REQUIRES` relationships.
After bounded runs through 10 hops it contained 8,541 packages and 55,274
relationships. The expansion added 3,798 packages and 33,298 relationships.
Final checks found zero duplicate canonical package names, zero duplicate
parent/child relationship pairs, and zero noncanonical package names. Per-run
counts are in `scalability_ingestion_results.json`.

The resolver fixtures produced 12, 61, and 255 resolved packages for small,
medium, and large. The large fixture has 50 direct and 205 transitive packages.
Resolver and rolled-back Neo4j transaction times, API latencies, and statuses
are in `scalability_results.json`. A separate read-only 10-package OSV timing
sample is in `scalability_osv_sample_results.json`.

The API checks ran against a temporary local FastAPI process backed by the live
database. Cytoscape browser layout and paint time was not measured; graph
rendering still needs a browser run using the 255-package resolution fixture.
