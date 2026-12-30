
import json
import logging
import subprocess
import sys
import tempfile
from json import JSONDecodeError

from pathlib import Path
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
from packaging.version import Version


logger = logging.getLogger(__name__)
RESOLUTION_TIMEOUT_SECONDS = 300


class DependencyResolutionError(RuntimeError):
    """A safe, user-facing failure while asking pip to resolve requirements."""


class DependencyResolutionTimeout(TimeoutError):
    """pip exceeded the configured resolver time limit."""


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

        logger.info("Resolving dependency requirements with pip.")
        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=RESOLUTION_TIMEOUT_SECONDS,
                check=False,
            )
        except subprocess.TimeoutExpired as error:
            raise DependencyResolutionTimeout(
                "Dependency resolution exceeded the 5-minute time limit."
            ) from error
        except OSError as error:
            raise DependencyResolutionError(
                "pip could not be started in the backend environment."
            ) from error

        if result.returncode != 0:
            logger.warning("pip dependency resolution failed with exit code %s.", result.returncode)
            raise DependencyResolutionError(
                "Dependency resolution failed. Check package names, version constraints, and pip index configuration."
            )

        try:
            with open(report_path, "r", encoding="utf-8") as file:
                report = json.load(file)
        except (OSError, JSONDecodeError) as error:
            raise DependencyResolutionError(
                "pip completed without producing a valid dependency report."
            ) from error

    if not isinstance(report, dict) or not isinstance(report.get("install", []), list):
        raise DependencyResolutionError("pip produced an invalid dependency report.")

    packages = {}

    for item in report.get("install", []):
        try:
            metadata = item["metadata"]
            name = canonicalize_name(metadata["name"])
            version = str(Version(metadata["version"]))
        except (KeyError, TypeError, ValueError) as error:
            raise DependencyResolutionError(
                "pip returned package metadata that could not be interpreted."
            ) from error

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
