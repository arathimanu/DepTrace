
import os
import json
import requests

from datetime import datetime, timezone
from dotenv import load_dotenv
from neo4j import GraphDatabase
from packaging.utils import canonicalize_name

load_dotenv("../.env")

URI = os.getenv("NEO4J_URI")
USERNAME = os.getenv("NEO4J_USERNAME")
PASSWORD = os.getenv("NEO4J_PASSWORD")

driver = GraphDatabase.driver(
    URI,
    auth=(USERNAME, PASSWORD)
)

OSV_URL = "https://api.osv.dev/v1/query"


def query_osv(package_name, package_version):

    payload = {
        "package": {
            "name": package_name,
            "ecosystem": "PyPI"
        },
        "version": package_version
    }

    response = requests.post(
        OSV_URL,
        json=payload,
        timeout=30
    )

    response.raise_for_status()

    return response.json().get("vulns", [])


def get_canonical_vulnerability_id(vulnerability):

    aliases = vulnerability.get("aliases", [])

    cve_ids = sorted(
        alias for alias in aliases
        if alias.startswith("CVE-")
    )

    if cve_ids:
        return cve_ids[0]

    ghsa_ids = sorted(
        alias for alias in aliases
        if alias.startswith("GHSA-")
    )

    if ghsa_ids:
        return ghsa_ids[0]

    return vulnerability["id"]


def group_vulnerabilities(vulnerabilities):

    grouped = {}

    for vulnerability in vulnerabilities:

        canonical_id = get_canonical_vulnerability_id(
            vulnerability
        )

        if canonical_id not in grouped:

            grouped[canonical_id] = {
                "aliases": set(),
                "source_ids": set(),
                "affected": [],
                "severity": set(),
                "references": set(),
                "summary": "",
                "details": "",
                "published": None,
                "modified": None
            }

        group = grouped[canonical_id]

        group["aliases"].update(
            vulnerability.get("aliases", [])
        )

        group["source_ids"].add(
            vulnerability["id"]
        )

        group["affected"].extend(
            vulnerability.get("affected", [])
        )

        for item in vulnerability.get("severity", []):
            if item.get("score"):
                group["severity"].add(item["score"])

        for reference in vulnerability.get("references", []):
            if reference.get("url"):
                group["references"].add(reference["url"])

        if not group["summary"]:
            group["summary"] = vulnerability.get("summary", "")

        if not group["details"]:
            group["details"] = vulnerability.get("details", "")

        published = vulnerability.get("published")

        if published:
            if (
                not group["published"]
                or published < group["published"]
            ):
                group["published"] = published

        modified = vulnerability.get("modified")

        if modified:
            if (
                not group["modified"]
                or modified > group["modified"]
            ):
                group["modified"] = modified

    return grouped


def save_package_version(
    session,
    package_name,
    package_version
):

    package_name = canonicalize_name(package_name)

    version_id = f"{package_name}@{package_version}"

    session.run("""
        MERGE (p:Package {name: $package_name})

        MERGE (pv:PackageVersion {id: $version_id})

        SET pv.name = $package_name,
            pv.version = $package_version,
            pv.ecosystem = "PyPI"

        MERGE (p)-[:HAS_VERSION]->(pv)
    """,
        package_name=package_name,
        version_id=version_id,
        package_version=package_version
    )

    return version_id


def save_vulnerability(
    session,
    version_id,
    vulnerability_id,
    vulnerability
):

    session.run("""
        MATCH (pv:PackageVersion {id: $version_id})

        MERGE (v:Vulnerability {id: $vulnerability_id})

        SET v.aliases = $aliases,
            v.source_ids = $source_ids,
            v.summary = $summary,
            v.details = $details,
            v.severity_vectors = $severity,
            v.published = $published,
            v.modified = $modified,
            v.references = $references,
            v.affected_ranges = $affected_ranges

        MERGE (v)-[:AFFECTS]->(pv)
    """,
        version_id=version_id,
        vulnerability_id=vulnerability_id,
        aliases=sorted(vulnerability["aliases"]),
        source_ids=sorted(vulnerability["source_ids"]),
        summary=vulnerability["summary"],
        details=vulnerability["details"],
        severity=sorted(vulnerability["severity"]),
        published=vulnerability["published"],
        modified=vulnerability["modified"],
        references=sorted(vulnerability["references"]),
        affected_ranges=json.dumps(vulnerability["affected"])
    )


def scan_package(package_name, package_version):

    package_name = canonicalize_name(package_name)

    checked_at = datetime.now(timezone.utc).isoformat()

    try:

        print(f"Checking {package_name}=={package_version}")

        vulnerabilities = query_osv(
            package_name,
            package_version
        )

        grouped = group_vulnerabilities(vulnerabilities)

        with driver.session() as session:

            version_id = save_package_version(
                session,
                package_name,
                package_version
            )

            session.run("""
                MATCH (pv:PackageVersion {id: $version_id})
                SET pv.osv_last_checked = $checked_at,
                    pv.osv_match_count = $match_count,
                    pv.osv_query_status = "completed"
            """,
                version_id=version_id,
                checked_at=checked_at,
                match_count=len(vulnerabilities)
            )

            for vulnerability_id, vulnerability in grouped.items():

                save_vulnerability(
                    session,
                    version_id,
                    vulnerability_id,
                    vulnerability
                )

        print("\nOSV scan completed!")
        print("Raw records:", len(vulnerabilities))
        print("Unique vulnerabilities:", len(grouped))

        for vulnerability_id, vulnerability in grouped.items():

            print(
                vulnerability_id,
                "-",
                vulnerability["summary"]
            )

    except requests.RequestException as error:

        print("OSV API request failed:", error)

    finally:
        driver.close()


if __name__ == "__main__":

    package_name = "django"
    package_version = "3.2.0"

    scan_package(package_name, package_version)
