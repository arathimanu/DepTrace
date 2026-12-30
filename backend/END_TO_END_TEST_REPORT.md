# DepTrace end-to-end test report

Run date: 2026-12-30

## Summary

The main live path passed for one intentionally retained small scan: upload, pip resolution, Neo4j storage, OSV checks, persisted results, graph, impact, history, and Dashboard. The live expanded ecosystem remained intact. A real OSV response discrepancy was found and fixed during the run: OSV returns HTTP 200 with `{}` for a successful query with no matches. The scanner now treats an omitted `vulns` field as an empty list, while still rejecting malformed present values and marking query failures as failed.

One scan was intentionally added and retained for this test:

- Resolution ID: `9b39ecf4-cc52-43d7-87ab-5677fbac6aff`
- Project: `e2e-small-requirements`
- Final status: Completed

No existing scan was deleted. No database reset was performed.

## Fixture resolution and graph write checks

Each fixture was freshly resolved using pip. Its graph writes ran in a live Neo4j transaction that was explicitly rolled back. No OSV queries were made for these three fixture checks.

| Fixture | Packages | Direct | Transitive | Dependency relationships | Rollback write |
| --- | ---: | ---: | ---: | ---: | ---: |
| Small | 12 | 2 | 10 | 11 | Passed |
| Medium | 61 | 14 | 47 | 80 | Passed |
| Large | 255 | 50 | 205 | 478 | Passed |

The counts matched the existing scalability benchmark results. The small fixture was then used for the single persisted end-to-end scan.

## Test cases and results

| Area | Test | Result |
| --- | --- | --- |
| Backend reliability | Existing failure-path unittest suite | 13 passed |
| Backend syntax | `python -m compileall -q app` | Passed |
| Frontend lint | `npm run lint` | Passed |
| Frontend production build | `npm run build` | Passed, with a chunk-size warning (796.30 kB JS chunk) |
| Upload validation | Empty, comment-only, invalid UTF-8, malformed requirement, pip option, direct URL, wrong extension, and oversized body | Passed in mocked/API tests |
| Resolver failure | Nonzero pip exit hides raw stderr; timeout returns a safe failure and temp directory is cleaned | Passed in mocked tests |
| Scan workflow | `POST /scan` on small fixture | Live 200; 12 packages, 2 direct, 10 transitive, 11 relationships |
| OSV findings | Small scan after fix | Live 12 successful queries, 0 failed, 4 matches across Flask and Requests (2 each) |
| Vulnerability detail fallback | Actual Flask and Requests findings | Browser showed Unknown when the returned OSV records lacked usable CVSS severity data; no scores were fabricated |
| OSV no-match response | Live query for `blinker==1.9.0` | HTTP 200 `{}`; scanner returned an empty match list |
| OSV error handling | Timeout, malformed payload, and failed-query status persistence | Passed in mocked tests; failed query is not represented as a clean result |
| Scan persistence | Results, history, graph, impact, and Dashboard reads for new resolution | Live 200 for all; history contains the resolution; graph has 12 nodes and 11 edges |
| Refresh recovery | Opened the saved `/results/:resolutionId` route directly and reloaded it in browser | Passed; persisted Completed results reappeared |
| Dashboard | Browser and live API | Passed; 8 scans, 85 package-version records summed across scans, 2 vulnerable package-version records, 30 scan-specific matches; health showed API available and Neo4j connected |
| Ecosystem search | Search `requests` and a nonexistent name | Browser showed package results for `requests` and the empty state for a nonexistent name |
| Ecosystem validation | Search text over 100 characters and missing package dependant route | Live 400 and 404 respectively |
| Popular packages | Explorer table | Live data loaded from Neo4j; top row was `typing-extensions` with 2,127 direct dependants |
| Reverse dependency analysis | Requests, maximum depth 5 | Live counts: 629, 2,358, 1,042, 576, 92; total 4,697 |
| Network graph | Requests network, default UI cap | Browser showed 150 nodes and the truncation notice; a live request with `max_nodes=10` returned 10 nodes and `truncated=true` |
| Graph interaction | Persisted small dependency graph | Rendered; edge selection highlighted the edge and background dragging panned the graph. Fit Graph was present and clicked. |
| Graph interaction gaps | Node selection, wheel zoom, reset layout, responsive resize | Not fully verified: node click produced no clear visual feedback, wheel input moved the page rather than confirming zoom, and no reset-layout control is present. |
| Medium/large graph rendering | Browser Cytoscape | Not run: medium/large graph writes were rolled back and were not persisted for browser rendering. Their live graph write queries passed. |
| Missing resources | Missing scan ID and missing ecosystem package | Live 404 responses |
| Neo4j unavailable | Health and database-error handling | Mocked driver failure returned the unavailable health state and a safe 503 from the summary endpoint. The live database was not stopped. |

## Live scan consistency

For the retained resolution, the following agreed:

- Resolution: 12 packages and 11 dependency relationships.
- Graph endpoint: 12 nodes and 11 edges.
- Results endpoint: 12 packages; 12 completed OSV queries; zero failed queries.
- Vulnerability findings: four matches, with two each for Flask and Requests.
- History: included the same resolution ID and reported Completed.
- Dashboard: totals increased from 7 to 8 scans, from 73 to 85 summed package-version records, and from 26 to 30 scan-specific vulnerability matches.

## Database integrity

Read-only checks after the rollback fixture runs and the one retained scan reported:

- `Package` nodes: 8,541.
- `REQUIRES` relationships: 55,274.
- Resolutions: 8 (the prior seven plus the intentionally retained test scan).
- Duplicate package names: 0.
- Duplicate package parent/child relationship pairs: 0.
- Resolutions without a `HAS_RESOLUTION` project link: 0.
- The three fixture rollback runs left the prior seven scan IDs unchanged and did not change the package or `REQUIRES` counts.

## Bug found and fixed

The live OSV service returned `{}` with HTTP 200 for a valid package-version query with no matches. The scanner required `vulns` to be present and treated this legitimate empty response as a failed query. That caused the first live scan attempt to report Partial, with 10 of 12 packages marked failed. The scanner now defaults an omitted `vulns` field to `[]`; a present non-list value remains an error. A unit test covers `{}`, and the same persisted resolution was rescanned: all 12 queries completed, the scan status became Completed, and no second scan record was created. The OSV query contract and example format are documented by [OSV's POST /v1/query reference](https://google.github.io/osv.dev/post-v1-query/); the empty-object behavior was additionally confirmed against the live service.

## Remaining limitations

- Medium and large Cytoscape rendering, responsive resizing, and reliable wheel zoom need a browser session with those graphs available. Their Neo4j write transactions were tested and rolled back, so no large scan records were added for this UI-only check.
- The graph has a Fit Graph button but no reset-layout control. Node clicks did not show a distinct visual selection response during this browser run; edge selection did highlight.
- The frontend production build succeeds but warns about a 796.30 kB minified JavaScript chunk.
- Neo4j emits deprecation warnings for existing ecosystem network-query ordering and for the ad hoc integrity query. The affected API requests still returned 200; no unrelated query changes were made in this testing milestone.
- The installed Starlette test client emitted a deprecation warning about `httpx`; tests still passed. No dependency was added.

## Files changed for this testing milestone

- `backend/app/services/vulnerability_scanner.py` — accept the live OSV successful empty response shape.
- `backend/tests/test_reliability.py` — add coverage for an omitted `vulns` field.
- `backend/END_TO_END_TEST_REPORT.md` — this report.
