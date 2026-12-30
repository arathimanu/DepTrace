
import tempfile
import logging
from pathlib import Path

from app.services.graph_service import (
    get_dashboard_summary,
    get_dependency_impact,
    get_scan,
    get_scan_history,
    driver as neo4j_driver,
)
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi import Query
from fastapi.middleware.cors import CORSMiddleware
from packaging.requirements import Requirement, InvalidRequirement

from app.services.dependency_resolver import resolve_dependencies
from app.services.dependency_resolver import DependencyResolutionTimeout
from app.services.graph_service import save_scan
from app.services.vulnerability_scanner import scan_resolution
from app.services.graph_service import get_resolution_graph
from app.services.ecosystem_service import (
    get_dependency_network,
    get_most_depended_on,
    get_reverse_dependants,
    search_packages,
)

app = FastAPI(
    title="DepTrace API",
    description="Graph-Based Python Dependency Vulnerability Analyzer",
    version="1.0.0"
)

logger = logging.getLogger(__name__)
MAX_REQUIREMENTS_SIZE = 1024 * 1024

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"]
)


def validate_requirements(content):
    try:
        lines = content.decode("utf-8").splitlines()
    except UnicodeDecodeError as error:
        raise ValueError("The requirements file must use UTF-8 text encoding.") from error

    requirement_count = 0

    for line_number, line in enumerate(lines, start=1):
        line = line.strip()

        if not line or line.startswith("#"):
            continue

        if line.startswith("-"):
            raise ValueError(
                f"Unsupported pip option on line {line_number}: {line}"
            )

        try:
            requirement = Requirement(line)
        except InvalidRequirement:
            raise ValueError(
                f"Invalid requirement on line {line_number}: {line}"
            )

        if requirement.url:
            raise ValueError(
                f"Direct URLs are not supported (line {line_number})."
            )

        requirement_count += 1

    if requirement_count == 0:
        raise ValueError("The requirements file must contain at least one package requirement.")

    return True


@app.get("/")
def home():
    return {"message": "Welcome to DepTrace API"}


@app.get("/health")
def health():
    try:
        neo4j_driver.verify_connectivity()
        neo4j_status = "connected"
    except Exception:
        logger.exception("Neo4j health check failed")
        neo4j_status = "unavailable"

    return {
        "status": "running",
        "backend_status": "available",
        "neo4j_status": neo4j_status,
    }


@app.get("/dashboard/summary")
def dashboard_summary():
    try:
        return get_dashboard_summary()
    except Exception:
        logger.exception("Dashboard summary retrieval failed")
        raise HTTPException(
            status_code=503,
            detail="Dashboard statistics are temporarily unavailable.",
        )


@app.get("/ecosystem/packages/search")
def ecosystem_package_search(
    q: str = "",
    limit: int = Query(default=25, ge=1, le=50),
):
    try:
        return {"packages": search_packages(q, limit=limit)}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    except Exception as error:
        logger.exception("Ecosystem package search failed")
        raise HTTPException(status_code=500, detail="Unable to search packages.")


@app.get("/ecosystem/packages/popular")
def ecosystem_most_depended_on(
    limit: int = Query(default=20, ge=1, le=100),
):
    try:
        return {"packages": get_most_depended_on(limit=limit)}
    except Exception as error:
        logger.exception("Ecosystem popular packages request failed")
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve popular packages.",
        )


@app.get("/ecosystem/packages/{package_name}/dependants")
def ecosystem_reverse_dependants(
    package_name: str,
    max_depth: int = Query(default=5, ge=1, le=5),
):
    try:
        return get_reverse_dependants(package_name, max_depth=max_depth)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except Exception as error:
        logger.exception("Ecosystem reverse dependency request failed")
        raise HTTPException(
            status_code=500,
            detail="Unable to analyze package dependants.",
        )


@app.get("/ecosystem/packages/{package_name}/network")
def ecosystem_dependency_network(
    package_name: str,
    max_depth: int = Query(default=2, ge=1, le=3),
    max_nodes: int = Query(default=150, ge=10, le=250),
):
    try:
        return get_dependency_network(
            package_name,
            max_depth=max_depth,
            max_nodes=max_nodes,
        )
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except Exception as error:
        logger.exception("Ecosystem network request failed")
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve the package network.",
        )


@app.get("/scans")
def list_scans():
    try:
        return get_scan_history()
    except Exception:
        logger.exception("Scan history retrieval failed")
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve scan history."
        )


@app.get("/scans/{resolution_id}")
def retrieve_scan(resolution_id: str):
    try:
        return get_scan(resolution_id)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except Exception:
        logger.exception("Scan retrieval failed")
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve scan results."
        )

@app.get("/resolutions/{resolution_id}/graph")
def get_dependency_graph(resolution_id: str):
    try:
        return get_resolution_graph(resolution_id)

    except ValueError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error)
        )

    except Exception:
        logger.exception("Dependency graph retrieval failed")
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve dependency graph."
        )


@app.get("/resolutions/{resolution_id}/impact")
def get_impact_analysis(resolution_id: str):
    try:
        return get_dependency_impact(resolution_id)

    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except Exception:
        logger.exception("Dependency impact analysis failed")

        raise HTTPException(
            status_code=500,
            detail="Unable to perform dependency impact analysis."
        )


@app.post("/scan")
def scan_project(file: UploadFile = File(...)):

    if not file.filename or not file.filename.lower().endswith(".txt"):
        raise HTTPException(
            status_code=400,
            detail="Please upload a valid requirements.txt file."
        )

    content = file.file.read(MAX_REQUIREMENTS_SIZE + 1)

    if len(content) > MAX_REQUIREMENTS_SIZE:
        raise HTTPException(
            status_code=413,
            detail="File size must not exceed 1 MB."
        )

    if not content.strip():
        raise HTTPException(
            status_code=400,
            detail="The requirements file is empty."
        )

    try:
        validate_requirements(content)

        with tempfile.TemporaryDirectory() as temp_dir:
            requirements_path = Path(temp_dir) / "requirements.txt"
            requirements_path.write_bytes(content)

            logger.info("Resolving uploaded dependency requirements.")

            resolved_data = resolve_dependencies(requirements_path)

            if not resolved_data.get("packages"):
                raise ValueError("No installable package dependencies were found.")

            safe_filename = file.filename.replace("\\", "/").rsplit("/", 1)[-1]
            project_name = "".join(
                character for character in Path(safe_filename).stem
                if ord(character) >= 32 and ord(character) != 127
            ).strip()[:255] or "Uploaded project"

            logger.info("Saving the resolved dependency graph.")

            resolution_id = save_scan(
                resolved_data,
                project_name=project_name
            )

            logger.info("Starting OSV vulnerability scan.")

            scan_results = scan_resolution(resolution_id)

            return {
                "message": "Project scanned successfully",
                "project_name": project_name,
                "resolution_id": resolution_id,
                "dependency_count": len(resolved_data["packages"]),
                "direct_dependencies": sum(
                    package["direct"]
                    for package in resolved_data["packages"]
                ),
                "transitive_dependencies": sum(
                    not package["direct"]
                    for package in resolved_data["packages"]
                ),
                "dependency_relationships": len(
                    resolved_data["dependencies"]
                ),
                "vulnerability_scan": scan_results
            }

    except DependencyResolutionTimeout as error:
        raise HTTPException(status_code=504, detail=str(error))

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

    except RuntimeError as error:
        raise HTTPException(status_code=422, detail=str(error))

    except Exception:
        logger.exception("Project scan failed")
        raise HTTPException(
            status_code=500,
            detail="An internal error occurred while scanning the project."
        )
