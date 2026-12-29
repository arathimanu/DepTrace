
import requests

OSV_URL = "https://api.osv.dev/v1/query"

package_name = "django"
package_version = "3.2.0"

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
    timeout=20
)

response.raise_for_status()

data = response.json()

vulnerabilities = data.get("vulns", [])

print("Package:", package_name)
print("Version:", package_version)
print("Vulnerabilities found:", len(vulnerabilities))

for vulnerability in vulnerabilities:

    print("\n----------------------------")

    print("ID:", vulnerability.get("id"))
    print("Summary:", vulnerability.get("summary", "Not available"))
    print("Aliases:", vulnerability.get("aliases", []))
    print("Published:", vulnerability.get("published", "Unknown"))

    severity = vulnerability.get("severity", [])

    if severity:
        for item in severity:
            print("Severity:", item.get("score"))
    else:
        print("Severity: Not specified")
