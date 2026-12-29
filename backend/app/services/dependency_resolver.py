
import json
import os
import subprocess
import sys
import tempfile

from pathlib import Path
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
from packaging.version import Version


def resolve_dependencies(requirements_file):
    requirements_file = Path(requirements_file).resolve()

    if not requirements_file.exists():
        raise FileNotFoundError(
            f"Requirements file not found: {requirements_file}"
        )

    with tempfile.TemporaryDirectory() as temp_dir:
        report_path = Path(temp_dir) / "pip-report.json"

        command = [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--dry-run",
            "--ignore-installed",
            "--report",
            str(report_path),
            "-r",
            str(requirements_file),
            "--disable-pip-version-check",
            "--no-input"
        ]

        print("Resolving dependencies using pip...")

        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=300
        )

        if result.returncode != 0:
            raise RuntimeError(
                "Dependency resolution failed:\n" + result.stderr
            )

        with open(report_path, "r", encoding="utf-8") as file:
            report = json.load(file)

    packages = {}

    for item in report.get("install", []):
        metadata = item["metadata"]

        name = canonicalize_name(metadata["name"])
        version = str(Version(metadata["version"]))

        packages[name] = {
            "name": name,
            "version": version,
            "direct": item.get("requested", False),
            "requires_dist": metadata.get("requires_dist") or [],
            "requested_extras": item.get("requested_extras", [])
        }

    dependency_edges = []

    for parent_name, parent_data in packages.items():

        for dependency_text in parent_data["requires_dist"]:

            try:
                requirement = Requirement(dependency_text)

                child_name = canonicalize_name(requirement.name)

                if child_name not in packages:
                    continue

                child_version = packages[child_name]["version"]

                if requirement.specifier:
                    if not requirement.specifier.contains(
                        child_version,
                        prereleases=True
                    ):
                        continue

                if requirement.marker:
                    environments = [""] + parent_data["requested_extras"]

                    marker_matches = any(
                        requirement.marker.evaluate(
                            {"extra": extra}
                        )
                        for extra in environments
                    )

                    if not marker_matches:
                        continue

                dependency_edges.append({
                    "parent": parent_name,
                    "child": child_name,
                    "requirement": dependency_text
                })

            except Exception as error:
                print(
                    f"Skipping requirement {dependency_text}: {error}"
                )

    return {
        "packages": list(packages.values()),
        "dependencies": dependency_edges
    }


if __name__ == "__main__":
    requirements_path = Path(__file__).resolve().parents[2] / "test_requirements.txt"

    result = resolve_dependencies(requirements_path)

    print("\nRESOLVED PACKAGES")
    print("-----------------")

    for package in result["packages"]:
        dependency_type = (
            "Direct" if package["direct"] else "Transitive"
        )

        print(
            f'{package["name"]}=={package["version"]} '
            f'({dependency_type})'
        )

    print("\nDEPENDENCY RELATIONSHIPS")
    print("-----------------------")

    for edge in result["dependencies"]:
        print(
            f'{edge["parent"]} -> {edge["child"]} '
            f'[{edge["requirement"]}]'
        )

    print("\nSUMMARY")
    print("-----------------------")
    print("Total packages:", len(result["packages"]))
    print("Total dependencies:", len(result["dependencies"]))
