"""Bounded, resumable PyPI metadata ingestion for the ecosystem graph.

Edges are PyPI metadata declarations (including optional requirements), not
proof that a package is installed in any particular project.
"""

import argparse
import logging
import os
import sys
import time
from collections import deque
from pathlib import Path

import requests
from dotenv import load_dotenv
from neo4j import GraphDatabase
from packaging.requirements import InvalidRequirement, Requirement
from packaging.utils import canonicalize_name


ROOT_DIR = Path(__file__).resolve().parents[1]
PYPI_URL = "https://pypi.org/pypi/{}/json"
DEFAULT_SEEDS = Path(__file__).resolve().parent / "ecosystem_seeds.txt"
LOGGER = logging.getLogger("deptrace.pypi_ingestion")


def configure_logging(log_file=None):
    handlers = [logging.StreamHandler(sys.stdout)]
    if log_file:
        Path(log_file).parent.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.FileHandler(log_file, encoding="utf-8"))
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=handlers,
        force=True,
    )


def read_seeds(seed_file):
    seeds = []
    for line in Path(seed_file).read_text(encoding="utf-8").splitlines():
        value = line.split("#", 1)[0].strip()
        if value:
            normalized = canonicalize_name(value)
            if normalized not in seeds:
                seeds.append(normalized)
    return seeds


def create_driver():
    load_dotenv(ROOT_DIR / ".env")
    uri = os.getenv("NEO4J_URI")
    username = os.getenv("NEO4J_USERNAME")
    password = os.getenv("NEO4J_PASSWORD")
    if not all([uri, username, password]):
        raise RuntimeError("Neo4j configuration is incomplete in the project .env file.")
    return GraphDatabase.driver(uri, auth=(username, password))


def graph_counts(session):
    package_count = session.run(
        "MATCH (p:Package) RETURN count(p) AS count"
    ).single()["count"]
    relationship_count = session.run(
        "MATCH ()-[r:REQUIRES]->() RETURN count(r) AS count"
    ).single()["count"]
    duplicate_names = session.run("""
        MATCH (p:Package)
        WITH p.name AS name, count(*) AS copies
        WHERE copies > 1
        RETURN count(*) AS count
    """).single()["count"]
    duplicate_edges = session.run("""
        MATCH (parent:Package)-[:REQUIRES]->(child:Package)
        WITH elementId(parent) AS parent_id, elementId(child) AS child_id,
             count(*) AS copies
        WHERE copies > 1
        RETURN count(*) AS count
    """).single()["count"]
    return {
        "packages": package_count,
        "relationships": relationship_count,
        "duplicate_names": duplicate_names,
        "duplicate_edges": duplicate_edges,
    }


def ensure_package_name_constraint(session):
    duplicates = session.run("""
        MATCH (p:Package)
        WITH p.name AS name, count(*) AS copies
        WHERE copies > 1
        RETURN name, copies
        ORDER BY name
        LIMIT 5
    """).data()
    if duplicates:
        raise RuntimeError(
            "Existing duplicate Package names prevent safe uniqueness enforcement: "
            + ", ".join(f"{item['name']} ({item['copies']})" for item in duplicates)
        )
    stored_names = [record["name"] for record in session.run("""
        MATCH (p:Package)
        RETURN p.name AS name
    """)]
    noncanonical_names = [
        name for name in stored_names
        if not isinstance(name, str) or canonicalize_name(name) != name
    ]
    if noncanonical_names:
        sample = ", ".join(repr(name) for name in noncanonical_names[:5])
        raise RuntimeError(
            "Existing Package names are not canonical; ingestion stopped to avoid "
            f"creating canonical duplicates. Examples: {sample}"
        )
    name_constraint = session.run("""
        SHOW CONSTRAINTS YIELD labelsOrTypes, properties
        WHERE labelsOrTypes = ['Package'] AND properties = ['name']
        RETURN count(*) AS count
    """).single()["count"]
    if not name_constraint:
        session.run("""
            CREATE CONSTRAINT deptrace_package_name_unique IF NOT EXISTS
            FOR (p:Package) REQUIRE p.name IS UNIQUE
        """).consume()


def metadata_state(session, package_name, refresh_days, retry_hours):
    record = session.run("""
        MATCH (p:Package {name: $name})
        WITH p, properties(p) AS metadata
        RETURN
            metadata['ecosystem_ingestion_status'] AS status,
            p.latest_version IS NOT NULL AND (
                metadata['ecosystem_metadata_checked_at'] IS NULL
                OR (
                    metadata['ecosystem_metadata_checked_at'] > datetime() - duration({days: $refresh_days})
                    AND metadata['ecosystem_ingestion_status'] = 'completed'
                )
            ) AS fresh,
            metadata['ecosystem_metadata_checked_at'] IS NOT NULL
                AND metadata['ecosystem_metadata_checked_at'] > datetime() - duration({hours: $retry_hours})
                AND metadata['ecosystem_ingestion_status'] IN ['failed', 'not_found'] AS retry_wait
    """, name=package_name, refresh_days=refresh_days, retry_hours=retry_hours).single()
    return record.data() if record else {"status": None, "fresh": False, "retry_wait": False}


class RequestPacer:
    def __init__(self, interval):
        self.interval = interval
        self.last_request_at = 0.0

    def wait(self):
        wait_for = self.interval - (time.monotonic() - self.last_request_at)
        if wait_for > 0:
            time.sleep(wait_for)
        self.last_request_at = time.monotonic()


def fetch_package_metadata(http, package_name, timeout, pacer, retries):
    for attempt in range(retries + 1):
        pacer.wait()
        try:
            response = http.get(PYPI_URL.format(package_name), timeout=timeout)
            if response.status_code == 404:
                return None, "not_found"
            if response.status_code == 429 or response.status_code >= 500:
                response.raise_for_status()
            response.raise_for_status()
            data = response.json()
            if not isinstance(data.get("info"), dict):
                raise ValueError("PyPI response is missing package info.")
            return data, None
        except (requests.RequestException, ValueError) as error:
            if attempt >= retries:
                return None, str(error)
            delay = min(2 ** attempt, 8)
            LOGGER.warning(
                "request retry package=%s attempt=%s/%s delay_seconds=%s error=%s",
                package_name, attempt + 1, retries, delay, error,
            )
            time.sleep(delay)
    return None, "request did not complete"


def save_metadata(session, package_name, latest_version, description):
    session.run("""
        MERGE (p:Package {name: $name})
        SET p.latest_version = $latest_version,
            p.description = $description,
            p.ecosystem_ingestion_status = 'completed',
            p.ecosystem_metadata_checked_at = datetime()
        REMOVE p.ecosystem_ingestion_error
    """, name=package_name, latest_version=latest_version, description=description).consume()


def save_relationships(session, edge_records):
    if not edge_records:
        return
    session.run("""
        UNWIND $edges AS item
        MERGE (parent:Package {name: item.parent})
        MERGE (child:Package {name: item.child})
        MERGE (parent)-[r:REQUIRES]->(child)
        SET r.requirement = item.requirement
    """, edges=edge_records).consume()


def mark_ingestion_failure(session, package_name, status, error):
    session.run("""
        MATCH (p:Package {name: $name})
        SET p.ecosystem_ingestion_status = $status,
            p.ecosystem_metadata_checked_at = datetime(),
            p.ecosystem_ingestion_error = $error
    """, name=package_name, status=status, error=str(error)[:1000]).consume()


def existing_children(session, package_name):
    return [record["name"] for record in session.run("""
        MATCH (:Package {name: $name})-[:REQUIRES]->(child:Package)
        RETURN DISTINCT child.name AS name
        ORDER BY name
    """, name=package_name)]


def dependency_records(package_name, requirements):
    edges = []
    children_to_follow = []
    seen_edges = set()
    invalid_count = 0
    for dependency_text in requirements:
        try:
            requirement = Requirement(dependency_text)
            child_name = canonicalize_name(requirement.name)
            edge_key = (package_name, child_name)
            if edge_key not in seen_edges:
                edges.append({
                    "parent": package_name,
                    "child": child_name,
                    "requirement": dependency_text,
                })
                seen_edges.add(edge_key)
            # Persist all metadata declarations, including optional extras. Follow
            # markers using packaging's current interpreter environment, matching
            # the existing ingestion behaviour.
            should_follow = not requirement.marker or requirement.marker.evaluate()
            if should_follow and child_name not in children_to_follow:
                children_to_follow.append(child_name)
        except (InvalidRequirement, ValueError) as error:
            invalid_count += 1
            LOGGER.warning("skip invalid requirement package=%s requirement=%r error=%s", package_name, dependency_text, error)
    return edges, children_to_follow, invalid_count


def build_dependency_graph(
    seed_packages,
    max_packages=5000,
    max_depth=4,
    refresh_days=90,
    retry_hours=12,
    timeout=15,
    request_interval=0.2,
    retries=3,
    progress_every=100,
    log_file=None,
):
    """Expand from curated seeds using a bounded BFS; reruns reuse fresh nodes."""
    configure_logging(log_file)
    driver = create_driver()
    stats = {
        "metadata_requests": 0,
        "metadata_reused": 0,
        "metadata_failed": 0,
        "metadata_not_found": 0,
        "invalid_requirements": 0,
    }
    queue = deque((canonicalize_name(name), 0) for name in seed_packages)
    queued = {name for name, _ in queue}
    visited = set()
    try:
        with driver.session() as session:
            before = graph_counts(session)
            ensure_package_name_constraint(session)
            LOGGER.info("ingestion_start before=%s seeds=%s max_packages=%s max_depth=%s", before, len(queued), max_packages, max_depth)

            with requests.Session() as http:
                pacer = RequestPacer(request_interval)
                while queue and len(visited) < max_packages:
                    package_name, depth = queue.popleft()
                    queued.discard(package_name)
                    if package_name in visited:
                        continue
                    visited.add(package_name)
                    state = metadata_state(session, package_name, refresh_days, retry_hours)

                    if state["fresh"]:
                        stats["metadata_reused"] += 1
                        children = existing_children(session, package_name) if depth < max_depth else []
                        if len(visited) % progress_every == 0:
                            LOGGER.info("progress processed=%s/%s queued=%s depth=%s", len(visited), max_packages, len(queue), depth)
                    elif state["retry_wait"]:
                        stats["metadata_reused"] += 1
                        children = existing_children(session, package_name) if depth < max_depth else []
                        if len(visited) % progress_every == 0:
                            LOGGER.info("progress processed=%s/%s queued=%s depth=%s recent_failure_skips=%s", len(visited), max_packages, len(queue), depth, stats["metadata_failed"] + stats["metadata_not_found"])
                    else:
                        stats["metadata_requests"] += 1
                        data, fetch_error = fetch_package_metadata(
                            http, package_name, timeout, pacer, retries
                        )
                        if data is None:
                            status = fetch_error if fetch_error == "not_found" else "failed"
                            if status == "not_found":
                                stats["metadata_not_found"] += 1
                            else:
                                stats["metadata_failed"] += 1
                            mark_ingestion_failure(session, package_name, status, fetch_error)
                            LOGGER.warning("metadata_unavailable package=%s status=%s error=%s", package_name, status, fetch_error)
                            children = existing_children(session, package_name) if depth < max_depth else []
                        else:
                            info = data["info"]
                            actual_name = canonicalize_name(info.get("name") or package_name)
                            version = info.get("version") or ""
                            requirements = info.get("requires_dist") or []
                            save_metadata(session, actual_name, version, info.get("summary") or "")
                            edges, children, invalid_count = dependency_records(actual_name, requirements)
                            stats["invalid_requirements"] += invalid_count
                            save_relationships(session, edges)
                            if actual_name != package_name:
                                LOGGER.warning("canonical_name_changed requested=%s returned=%s", package_name, actual_name)
                            LOGGER.debug(
                                "metadata_saved progress=%s/%s package=%s version=%s edges=%s depth=%s",
                                len(visited), max_packages, actual_name, version, len(edges), depth,
                            )

                    if depth < max_depth:
                        for child_name in children:
                            if child_name not in visited and child_name not in queued:
                                queue.append((child_name, depth + 1))
                                queued.add(child_name)

            after = graph_counts(session)
            stats.update({
                "packages_before": before["packages"],
                "packages_after": after["packages"],
                "packages_added": after["packages"] - before["packages"],
                "relationships_before": before["relationships"],
                "relationships_after": after["relationships"],
                "relationships_added": after["relationships"] - before["relationships"],
                "duplicate_names_before": before["duplicate_names"],
                "duplicate_names_after": after["duplicate_names"],
                "duplicate_edges_before": before["duplicate_edges"],
                "duplicate_edges_after": after["duplicate_edges"],
                "packages_processed": len(visited),
                "remaining_queue": len(queue),
                "max_depth": max_depth,
            })
            LOGGER.info("ingestion_complete results=%s", stats)
            return stats
    finally:
        driver.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", default=str(DEFAULT_SEEDS), help="One canonical or display package name per line")
    parser.add_argument("--max-packages", type=int, default=5000, help="Maximum unique package metadata records considered per run")
    parser.add_argument("--max-depth", type=int, default=4, help="Maximum dependency hops from each seed")
    parser.add_argument("--refresh-days", type=int, default=90, help="Refetch successfully ingested metadata after this age")
    parser.add_argument("--retry-hours", type=int, default=12, help="Wait this long before retrying failed metadata requests")
    parser.add_argument("--timeout", type=float, default=15)
    parser.add_argument("--request-interval", type=float, default=0.2, help="Minimum seconds between PyPI requests (5 requests/sec by default)")
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument("--progress-every", type=int, default=100)
    parser.add_argument("--log-file", default=str(Path(__file__).resolve().parent / "logs" / "pypi_ingestion.log"))
    args = parser.parse_args()
    if args.max_packages < 1 or args.max_depth < 0 or args.request_interval < 0 or args.progress_every < 1:
        parser.error("--max-packages must be positive and --max-depth/--request-interval cannot be negative")
    seeds = read_seeds(args.seeds)
    build_dependency_graph(
        seeds,
        max_packages=args.max_packages,
        max_depth=args.max_depth,
        refresh_days=args.refresh_days,
        retry_hours=args.retry_hours,
        timeout=args.timeout,
        request_interval=args.request_interval,
        retries=args.retries,
        progress_every=args.progress_every,
        log_file=args.log_file,
    )


if __name__ == "__main__":
    main()
