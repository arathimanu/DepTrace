"""Manual, read-only Neo4j connectivity smoke check."""

def main():
    from app.database.neo4j import driver

    try:
        driver.verify_connectivity()
        with driver.session() as session:
            package_count = session.run(
                "MATCH (p:Package) RETURN count(p) AS count"
            ).single()["count"]
        print("Connected to Neo4j successfully.")
        print("Package nodes:", package_count)
    finally:
        driver.close()


if __name__ == "__main__":
    main()
