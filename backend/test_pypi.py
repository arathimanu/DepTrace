
import requests

package_name = "flask"

url = f"https://pypi.org/pypi/{package_name}/json"

response = requests.get(url, timeout=15)

response.raise_for_status()

data = response.json()

info = data["info"]

print("Package Name:", info["name"])
print("Latest Version:", info["version"])
print("Description:", info["summary"])

print("\nAvailable Versions:")

versions = data["releases"].keys()

for version in list(versions)[-10:]:
    print(version)

print("\nDeclared Dependencies:")

dependencies = info.get("requires_dist")

if dependencies:
    for dependency in dependencies:
        print(dependency)
else:
    print("No dependency metadata available.")
