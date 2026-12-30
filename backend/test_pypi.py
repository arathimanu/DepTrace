"""Manual PyPI connectivity smoke check; not run during test discovery."""

import requests


def main():
    package_name = "flask"
    response = requests.get(
        f"https://pypi.org/pypi/{package_name}/json",
        timeout=15,
    )
    response.raise_for_status()
    data = response.json()
    info = data["info"]

    print("Package Name:", info["name"])
    print("Latest Version:", info["version"])
    print("Description:", info.get("summary") or "Not available")
    print("Declared Dependencies:")
    for dependency in info.get("requires_dist") or []:
        print(dependency)


if __name__ == "__main__":
    main()
