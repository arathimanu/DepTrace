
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
