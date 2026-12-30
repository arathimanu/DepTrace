"""Manual scan-save smoke check; not run during test discovery."""

from pathlib import Path


def main():
    from dependency_resolver import resolve_dependencies
    from graph_service import close_driver, save_scan

    requirements_path = Path(__file__).resolve().parents[2] / "test_requirements.txt"
    try:
        result = resolve_dependencies(requirements_path)
        save_scan(result, project_name="DepTrace Test Project")
    finally:
        close_driver()


if __name__ == "__main__":
    main()
