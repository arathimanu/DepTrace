
import tempfile
from pathlib import Path

from app.services.graph_service import get_dependency_impact, get_scan, get_scan_history
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from packaging.requirements import Requirement, InvalidRequirement

from app.services.dependency_resolver import resolve_dependencies
from app.services.graph_service import save_scan
from app.services.vulnerability_scanner import scan_resolution
from app.services.graph_service import get_resolution_graph

app = FastAPI(
    title="DepTrace API",
    description="Graph-Based Python Dependency Vulnerability Analyzer",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)


def validate_requirements(content):
    lines = content.decode("utf-8").splitlines()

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

    return True


@app.get("/")
def home():
    return {"message": "Welcome to DepTrace API"}


@app.get("/health")
def health():
    return {"status": "running"}


@app.get("/scans")
def list_scans():
    try:
        return get_scan_history()
    except Exception as error:
        print("Scan history error:", str(error))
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
    except Exception as error:
        print("Scan retrieval error:", str(error))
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

    except Exception as error:
        print("Graph retrieval error:", str(error))
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve dependency graph."
        )


@app.get("/resolutions/{resolution_id}/impact")
def get_impact_analysis(resolution_id: str):
    try:
        return get_dependency_impact(resolution_id)

    except Exception as error:
        print("Impact analysis error:", str(error))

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

    content = file.file.read()

    if len(content) > 1024 * 1024:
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

            print("\nResolving project dependencies...")

            resolved_data = resolve_dependencies(requirements_path)

            project_name = Path(file.filename).stem

            print("\nSaving dependency graph to Neo4j...")

            resolution_id = save_scan(
                resolved_data,
                project_name=project_name
            )

            print("\nStarting vulnerability scan...")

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

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

    except RuntimeError as error:
        raise HTTPException(status_code=422, detail=str(error))

    except Exception as error:
        print("Scan error:", str(error))
        raise HTTPException(
            status_code=500,
            detail="An internal error occurred while scanning the project."
        )
