"""Reproducible resolver/graph/API benchmarks without implicit OSV scans.

Examples:
  python benchmark_scalability.py
  python benchmark_scalability.py --measure-graph --api-base-url http://127.0.0.1:8000
  python benchmark_scalability.py --osv-sample 10  # explicitly limited OSV sample
"""

import argparse
import json
import os
import platform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import requests

from app.services.dependency_resolver import resolve_dependencies


BACKEND_DIR = Path(__file__).resolve().parent
DEFAULT_CASES = [
    BACKEND_DIR / "scalability_requirements" / "small.txt",
    BACKEND_DIR / "scalability_requirements" / "medium.txt",
    BACKEND_DIR / "scalability_requirements" / "large.txt",
]
OSV_URL = "https://api.osv.dev/v1/query"


def measure_resolution(requirements_file):
    started = time.perf_counter()
    resolved = resolve_dependencies(requirements_file)
    elapsed = time.perf_counter() - started
    packages = resolved["packages"]
    direct_count = sum(1 for package in packages if package["direct"])
    return {
        "requirements_file": Path(requirements_file).name,
        "resolution_seconds": round(elapsed, 3),
        "direct_dependencies": direct_count,
        "transitive_dependencies": len(packages) - direct_count,
        "resolved_packages": len(packages),
        "dependency_relationships": len(resolved["dependencies"]),
        "packages": packages,
        "dependencies": resolved["dependencies"],
    }


def measure_graph_storage_rollback(result):
    """Execute and consume graph writes in a transaction, then roll it back.

    This measures Neo4j query/write work without leaving benchmark projects,
    resolutions, or package-version records in the user's database.
    """
    from dotenv import load_dotenv
    from neo4j import GraphDatabase
    from packaging.utils import canonicalize_name
    from packaging.version import Version

    root_dir = BACKEND_DIR.parent
    load_dotenv(root_dir / ".env")
    uri = os.getenv("NEO4J_URI")
    username = os.getenv("NEO4J_USERNAME")
    password = os.getenv("NEO4J_PASSWORD")
    if not all([uri, username, password]):
        raise RuntimeError("Neo4j configuration is incomplete in the project .env file.")

    project_id = str(uuid4())
    resolution_id = str(uuid4())
    package_records = []
    package_ids = {}
    for package in result["packages"]:
        name = canonicalize_name(package["name"])
        version = str(Version(package["version"]))
        package_id = f"{name}@{version}"
        package_ids[name] = package_id
        package_records.append({
            "name": name,
            "version": version,
            "id": package_id,
            "direct": package["direct"],
        })
    edges = [{
        "parent_id": package_ids[canonicalize_name(edge["parent"])],
        "child_id": package_ids[canonicalize_name(edge["child"])],
        "requirement": edge["requirement"],
    } for edge in result["dependencies"]]

    driver = GraphDatabase.driver(uri, auth=(username, password))
    try:
        with driver.session() as session:
            transaction = session.begin_transaction()
            started = time.perf_counter()
            transaction.run("""
                CREATE (p:Project {id: $project_id, name: $project_name,
                                   created_at: datetime()})
                CREATE (r:Resolution {id: $resolution_id, created_at: datetime(),
                                      python_version: $python_version,
                                      platform: $platform})
                CREATE (p)-[:HAS_RESOLUTION]->(r)
            """, project_id=project_id,
                 project_name="DepTrace Rolled Back Scalability Benchmark",
                 resolution_id=resolution_id,
                 python_version=platform.python_version(),
                 platform=sys.platform).consume()
            transaction.run("""
                MATCH (r:Resolution {id: $resolution_id})
                UNWIND $packages AS item
                MERGE (p:Package {name: item.name})
                MERGE (pv:PackageVersion {id: item.id})
                SET pv.name = item.name, pv.version = item.version
                MERGE (p)-[:HAS_VERSION]->(pv)
                MERGE (r)-[c:CONTAINS]->(pv)
                SET c.direct = item.direct
            """, resolution_id=resolution_id, packages=package_records).consume()
            transaction.run("""
                UNWIND $dependencies AS item
                MATCH (parent:PackageVersion {id: item.parent_id})
                MATCH (child:PackageVersion {id: item.child_id})
                MERGE (parent)-[r:RESOLVED_DEP {resolution_id: $resolution_id}]->(child)
                SET r.requirement = item.requirement
            """, resolution_id=resolution_id, dependencies=edges).consume()
            elapsed = time.perf_counter() - started
            transaction.rollback()
            return round(elapsed, 3)
    finally:
        driver.close()


def measure_api(base_url, timeout):
    endpoints = ["/health", "/scans", "/ecosystem/packages/popular?limit=20"]
    results = []
    for endpoint in endpoints:
        started = time.perf_counter()
        try:
            response = requests.get(f"{base_url.rstrip('/')}{endpoint}", timeout=timeout)
            results.append({
                "endpoint": endpoint,
                "status_code": response.status_code,
                "response_seconds": round(time.perf_counter() - started, 3),
            })
        except requests.RequestException as error:
            results.append({
                "endpoint": endpoint,
                "error": str(error),
                "response_seconds": round(time.perf_counter() - started, 3),
            })
    return results


def measure_osv_sample(packages, sample_size, interval, timeout):
    sample = packages[:sample_size]
    results = {"sample_size": len(sample), "completed": 0, "failed": 0, "seconds": 0.0}
    started = time.perf_counter()
    for package in sample:
        time.sleep(interval)
        try:
            response = requests.post(OSV_URL, json={
                "package": {"name": package["name"], "ecosystem": "PyPI"},
                "version": package["version"],
            }, timeout=timeout)
            response.raise_for_status()
            response.json()
            results["completed"] += 1
        except (requests.RequestException, ValueError):
            results["failed"] += 1
    results["seconds"] = round(time.perf_counter() - started, 3)
    results["average_seconds_per_query"] = round(results["seconds"] / len(sample), 3) if sample else 0
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--requirements", nargs="*", default=[str(path) for path in DEFAULT_CASES])
    parser.add_argument("--measure-graph", action="store_true", help="Measure Neo4j transaction writes and roll them back")
    parser.add_argument("--api-base-url", default=os.getenv("DEPTRACE_API_URL"), help="Optional running FastAPI URL")
    parser.add_argument("--api-timeout", type=float, default=30)
    parser.add_argument("--osv-sample", type=int, default=0, help="Optional capped, read-only OSV sample; default is no OSV calls")
    parser.add_argument("--osv-interval", type=float, default=1.0)
    parser.add_argument("--output", default=str(BACKEND_DIR / "scalability_results.json"))
    args = parser.parse_args()

    report = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "cases": [],
    }
    for requirements_file in args.requirements:
        try:
            case = measure_resolution(requirements_file)
        except Exception as error:
            case = {
                "requirements_file": Path(requirements_file).name,
                "resolution_error": str(error),
            }
            report["cases"].append(case)
            print(json.dumps(case, indent=2))
            continue
        packages = case.pop("packages")
        dependencies = case.pop("dependencies")
        if args.measure_graph:
            try:
                case["neo4j_write_transaction_rolled_back_seconds"] = measure_graph_storage_rollback({
                    "packages": packages,
                    "dependencies": dependencies,
                })
            except Exception as error:
                case["neo4j_write_transaction_rolled_back_error"] = str(error)
        if args.osv_sample:
            case["osv_sample"] = measure_osv_sample(
                packages, args.osv_sample, args.osv_interval, args.api_timeout
            )
        report["cases"].append(case)
        print(json.dumps(case, indent=2))

    if args.api_base_url:
        report["api_response_times"] = measure_api(args.api_base_url, args.api_timeout)
        print("API response times:", json.dumps(report["api_response_times"], indent=2))

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Benchmark report written to {output}")


if __name__ == "__main__":
    main()
