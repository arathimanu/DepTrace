
import os
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
from neo4j import GraphDatabase
from packaging.utils import canonicalize_name


BASE_DIR = Path(__file__).resolve().parents[3]
load_dotenv(BASE_DIR / ".env")

URI = os.getenv("NEO4J_URI")
USERNAME = os.getenv("NEO4J_USERNAME")
PASSWORD = os.getenv("NEO4J_PASSWORD")

if not all([URI, USERNAME, PASSWORD]):
    raise ValueError("Neo4j configuration missing from .env")

driver = GraphDatabase.driver(
    URI,
    auth=(USERNAME, PASSWORD)
)


def save_scan(result, project_name="DepTrace Test Project"):
    project_id = str(uuid4())
    resolution_id = str(uuid4())

    packages = result["packages"]
    dependencies = result["dependencies"]

    package_records = []

    for package in packages:
        name = canonicalize_name(package["name"])
        version = package["version"]

        package_records.append({
            "name": name,
            "version": version,
            "id": f"{name}@{version}",
            "direct": package["direct"]
        })

    package_ids = {
        package["name"]: package["id"]
        for package in package_records
    }

    dependency_records = []

    for edge in dependencies:
        parent = canonicalize_name(edge["parent"])
        child = canonicalize_name(edge["child"])

        dependency_records.append({
            "parent_id": package_ids[parent],
            "child_id": package_ids[child],
            "requirement": edge["requirement"]
        })

    with driver.session() as session:

        session.run("""
            MERGE (p:Project {id: $project_id})
            SET p.name = $project_name,
                p.created_at = datetime()

            CREATE (r:Resolution {
                id: $resolution_id,
                created_at: datetime(),
                python_version: $python_version,
                platform: $platform
            })

            MERGE (p)-[:HAS_RESOLUTION]->(r)
        """,
            project_id=project_id,
            project_name=project_name,
            resolution_id=resolution_id,
            python_version=os.sys.version.split()[0],
            platform=os.sys.platform
        )

        session.run("""
            MATCH (r:Resolution {id: $resolution_id})

            UNWIND $packages AS item

            MERGE (p:Package {name: item.name})

            MERGE (pv:PackageVersion {id: item.id})

            SET pv.name = item.name,
                pv.version = item.version

            MERGE (p)-[:HAS_VERSION]->(pv)

            MERGE (r)-[c:CONTAINS]->(pv)

            SET c.direct = item.direct
        """,
            resolution_id=resolution_id,
            packages=package_records
        )

        session.run("""
            UNWIND $dependencies AS item

            MATCH (parent:PackageVersion {
                id: item.parent_id
            })

            MATCH (child:PackageVersion {
                id: item.child_id
            })

            MERGE (parent)-[r:RESOLVED_DEP {
                resolution_id: $resolution_id
            }]->(child)

            SET r.requirement = item.requirement
        """,
            resolution_id=resolution_id,
            dependencies=dependency_records
        )

    print("\nScan successfully saved to Neo4j!")
    print("Project ID:", project_id)
    print("Resolution ID:", resolution_id)
    print("Packages saved:", len(package_records))
    print("Dependency relationships saved:", len(dependency_records))

    return resolution_id


def get_resolution_graph(resolution_id):

    with driver.session() as session:

        package_result = session.run("""
            MATCH (r:Resolution {id: $resolution_id})
                  -[c:CONTAINS]->(pv:PackageVersion)

            RETURN
                pv.id AS id,
                pv.name AS name,
                pv.version AS version,
                c.direct AS direct

            ORDER BY pv.name
        """,
            resolution_id=resolution_id
        )

        nodes = [
            record.data()
            for record in package_result
        ]

        if not nodes:
            raise ValueError(
                "No packages found for this resolution."
            )

        edge_result = session.run("""
            MATCH (r:Resolution {id: $resolution_id})
                  -[:CONTAINS]->(parent:PackageVersion)

            MATCH (parent)-[d:RESOLVED_DEP {
                resolution_id: $resolution_id
            }]->(child:PackageVersion)

            MATCH (r)-[:CONTAINS]->(child)

            RETURN
                parent.id AS source,
                child.id AS target,
                d.requirement AS requirement
        """,
            resolution_id=resolution_id
        )

        edges = [
            record.data()
            for record in edge_result
        ]

    return {
        "resolution_id": resolution_id,
        "nodes": nodes,
        "edges": edges
    }


def _scan_status(statuses):
    recorded = {status for status in statuses if status}
    if recorded and recorded == {"completed"}:
        return "Completed"
    if "failed" in recorded or "completed" in recorded:
        return "Partial"
    return "Not recorded"


def get_scan_history():
    with driver.session() as session:
        result = session.run("""
            MATCH (p:Project)-[:HAS_RESOLUTION]->(r:Resolution)
            OPTIONAL MATCH (r)-[c:CONTAINS]->(pv:PackageVersion)
            WITH p, r,
                 count(DISTINCT pv) AS package_count,
                 count(DISTINCT CASE WHEN c.direct THEN pv END) AS direct_count,
                 collect(DISTINCT c.osv_query_status) AS statuses
            OPTIONAL MATCH (r)-[:CONTAINS]->(vulnerable:PackageVersion)
                           <-[:AFFECTS]-(v:Vulnerability)
            WITH p, r, package_count, direct_count, statuses,
                 count(DISTINCT v) AS vulnerability_matches,
                 count(DISTINCT CASE WHEN v IS NOT NULL THEN vulnerable END)
                     AS vulnerable_packages
            OPTIONAL MATCH (parent:PackageVersion)
                -[d:RESOLVED_DEP]->(:PackageVersion)
            WHERE d.resolution_id = r.id
            RETURN p.name AS project_name,
                   r.id AS resolution_id,
                   toString(r.created_at) AS scan_date,
                   package_count,
                   direct_count,
                   package_count - direct_count AS transitive_count,
                   vulnerability_matches,
                   vulnerable_packages,
                   count(DISTINCT d) AS dependency_relationships,
                   statuses
            ORDER BY scan_date DESC
        """)

        scans = []
        for record in result:
            item = record.data()
            statuses = item.pop("statuses", [])
            item["scan_status"] = _scan_status(statuses)
            scans.append(item)

    return scans


def get_scan(resolution_id):
    with driver.session() as session:
        scan_result = session.run("""
            MATCH (p:Project)-[:HAS_RESOLUTION]->(r:Resolution {id: $id})
            RETURN p.name AS project_name,
                   r.id AS resolution_id,
                   toString(r.created_at) AS scan_date
        """, id=resolution_id)
        scan_record = scan_result.single()
        if scan_record is None:
            raise ValueError("Scan not found. Check the resolution ID.")
        metadata = scan_record.data()

        package_result = session.run("""
            MATCH (r:Resolution {id: $id})-[c:CONTAINS]->(pv:PackageVersion)
            OPTIONAL MATCH (v:Vulnerability)-[:AFFECTS]->(pv)
            RETURN pv.name AS name,
                   pv.version AS version,
                   c.direct AS direct,
                   c.osv_query_status AS osv_query_status,
                   count(DISTINCT v) AS vulnerability_count,
                   collect(DISTINCT CASE WHEN v IS NULL THEN null ELSE {
                       id: v.id,
                       summary: v.summary,
                       details: v.details,
                       aliases: v.aliases,
                       severity_vectors: v.severity_vectors,
                       published: v.published,
                       modified: v.modified,
                       affected_ranges: v.affected_ranges,
                       references: v.references
                   } END) AS vulnerabilities
            ORDER BY pv.name
        """, id=resolution_id)
        packages = [record.data() for record in package_result]

        relationship_result = session.run("""
            MATCH (parent:PackageVersion)
                -[d:RESOLVED_DEP {resolution_id: $id}]->(child:PackageVersion)
            MATCH (r:Resolution {id: $id})-[:CONTAINS]->(parent)
            MATCH (r)-[:CONTAINS]->(child)
            RETURN count(DISTINCT d) AS dependency_relationships
        """, id=resolution_id)
        dependency_relationships = relationship_result.single()["dependency_relationships"]

    statuses = [package.get("osv_query_status") for package in packages]
    failed_packages = [
        package["name"] for package in packages
        if package.get("osv_query_status") == "failed"
    ]
    direct_count = sum(1 for package in packages if package["direct"])
    vulnerability_matches = sum(
        package["vulnerability_count"] for package in packages
    )
    vulnerable_packages = sum(
        1 for package in packages if package["vulnerability_count"] > 0
    )

    for package in packages:
        package["osv_query_status"] = package.get("osv_query_status") or "not_recorded"
        package["vulnerabilities"] = package["vulnerabilities"] or []

    metadata.update({
        "dependency_count": len(packages),
        "direct_dependencies": direct_count,
        "transitive_dependencies": len(packages) - direct_count,
        "dependency_relationships": dependency_relationships,
        "scan_status": _scan_status(statuses),
        "vulnerability_scan": {
            "resolution_id": resolution_id,
            "packages_scanned": sum(1 for status in statuses if status == "completed"),
            "packages_failed": failed_packages,
            "unique_package_vulnerability_matches": vulnerability_matches,
            "vulnerable_packages": vulnerable_packages,
            "package_results": packages,
        },
    })
    return metadata


def get_dependency_impact(resolution_id):

    with driver.session() as session:

        result = session.run("""
            MATCH (r:Resolution {id: $resolution_id})
                  -[:CONTAINS]->(vulnerable:PackageVersion)

            MATCH (v:Vulnerability)-[:AFFECTS]->(vulnerable)

            OPTIONAL MATCH path =
                (dependent:PackageVersion)
                -[:RESOLVED_DEP*1..10]->(vulnerable)

            WHERE all(
                rel IN relationships(path)
                WHERE rel.resolution_id = $resolution_id
            )

            RETURN
                vulnerable.id AS vulnerable_id,
                vulnerable.name AS vulnerable_name,
                vulnerable.version AS vulnerable_version,
                v.id AS vulnerability_id,
                v.summary AS summary,

                collect(DISTINCT CASE
                    WHEN dependent IS NULL THEN null
                    ELSE {
                        id: dependent.id,
                        name: dependent.name,
                        version: dependent.version,
                        hops: length(path),
                        path: [
                            node IN nodes(path) |
                            node.name + "@" + node.version
                        ]
                    }
                END) AS dependants

            ORDER BY vulnerable.name, v.id
        """, resolution_id=resolution_id)

        vulnerable_packages = []

        for record in result:

            dependants = [
                item
                for item in record["dependants"]
                if item is not None
            ]

            vulnerable_packages.append({
                "package": record["vulnerable_name"],
                "version": record["vulnerable_version"],
                "package_id": record["vulnerable_id"],
                "vulnerability_id": record["vulnerability_id"],
                "summary": record["summary"],
                "impacted_dependants": dependants,
                "impact_count": len(dependants)
            })

    return {
        "resolution_id": resolution_id,
        "vulnerable_packages": vulnerable_packages,
        "total_vulnerable_packages": len({
            item["package_id"]
            for item in vulnerable_packages
        }),
        "total_impact_relationships": sum(
            item["impact_count"]
            for item in vulnerable_packages
        )
    }


def close_driver():
    driver.close()
