
import os
import requests

from collections import deque
from dotenv import load_dotenv
from neo4j import GraphDatabase
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

load_dotenv("../.env")

URI = os.getenv("NEO4J_URI")
USERNAME = os.getenv("NEO4J_USERNAME")
PASSWORD = os.getenv("NEO4J_PASSWORD")

driver = GraphDatabase.driver(
    URI,
    auth=(USERNAME, PASSWORD)
)

PYPI_URL = "https://pypi.org/pypi/{}/json"

MAX_PACKAGES = 30


def fetch_package_metadata(package_name):

    normalized_name = canonicalize_name(package_name)

    url = PYPI_URL.format(normalized_name)

    response = requests.get(url, timeout=15)

    if response.status_code == 404:
        print(f"Package not found: {package_name}")
        return None

    response.raise_for_status()

    return response.json()


def save_package(session, package_name, latest_version, description):

    session.run("""
        MERGE (p:Package {name: $name})
        SET p.latest_version = $latest_version,
            p.description = $description
    """,
        name=canonicalize_name(package_name),
        latest_version=latest_version,
        description=description
    )


def save_dependency(session, parent_name, dependency):

    requirement = Requirement(dependency)

    dependency_name = canonicalize_name(requirement.name)

    session.run("""
        MERGE (d:Package {name: $dependency_name})
    """,
        dependency_name=dependency_name
    )

    session.run("""
        MATCH (p:Package {name: $parent_name})
        MATCH (d:Package {name: $dependency_name})
        MERGE (p)-[r:REQUIRES]->(d)
        SET r.requirement = $requirement
    """,
        parent_name=canonicalize_name(parent_name),
        dependency_name=dependency_name,
        requirement=dependency
    )

    return dependency_name


def build_dependency_graph(start_package):

    start_package = canonicalize_name(start_package)

    queue = deque([start_package])

    visited = set()
    queued = {start_package}

    try:

        with driver.session() as session:

            while queue and len(visited) < MAX_PACKAGES:

                current_package = queue.popleft()
                queued.discard(current_package)

                if current_package in visited:
                    continue

                visited.add(current_package)

                print(
                    f"Processing {len(visited)}/{MAX_PACKAGES}: "
                    f"{current_package}",
                    flush=True
                )

                try:

                    data = fetch_package_metadata(current_package)

                    if data is None:
                        continue

                    info = data["info"]

                    package_name = canonicalize_name(info["name"])
                    latest_version = info["version"]
                    description = info.get("summary") or ""

                    save_package(
                        session,
                        package_name,
                        latest_version,
                        description
                    )

                    dependencies = info.get("requires_dist") or []

                    for dependency in dependencies:

                        try:

                            requirement = Requirement(dependency)

                            dependency_name = save_dependency(
                                session,
                                package_name,
                                dependency
                            )

                            if requirement.marker:
                                should_follow = requirement.marker.evaluate()
                            else:
                                should_follow = True

                            if (
                                should_follow
                                and dependency_name not in visited
                                and dependency_name not in queued
                            ):
                                queue.append(dependency_name)
                                queued.add(dependency_name)

                        except Exception as error:

                            print(
                                f"Skipping dependency {dependency}: {error}"
                            )

                except requests.RequestException as error:

                    print(
                        f"Could not fetch {current_package}: {error}"
                    )

        print("\nDependency graph construction completed!")
        print("Packages processed:", len(visited))
        print("Packages remaining in queue:", len(queue))

    finally:
        driver.close()


if __name__ == "__main__":

    build_dependency_graph("flask")
