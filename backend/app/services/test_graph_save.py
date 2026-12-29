
from pathlib import Path

from dependency_resolver import resolve_dependencies
from graph_service import save_scan, close_driver


requirements_path = (
    Path(__file__).resolve().parents[2] / "test_requirements.txt"
)

try:
    result = resolve_dependencies(requirements_path)

    save_scan(
        result,
        project_name="DepTrace Test Project"
    )

finally:
    close_driver()
