"""Manual read-only OSV connectivity smoke check; not run during test discovery."""

def main():
    from app.services.vulnerability_scanner import query_osv

    package_name = "django"
    package_version = "3.2.0"
    vulnerabilities = query_osv(package_name, package_version)
    print("Package:", package_name)
    print("Version:", package_version)
    print("Vulnerabilities found:", len(vulnerabilities))
    for vulnerability in vulnerabilities:
        print("\nID:", vulnerability.get("id"))
        print("Summary:", vulnerability.get("summary", "Not available"))
        print("Aliases:", vulnerability.get("aliases", []))
        print("Published:", vulnerability.get("published", "Unknown"))


if __name__ == "__main__":
    main()
