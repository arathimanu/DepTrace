from packaging.utils import canonicalize_name

from app.services.graph_service import driver


MAX_SEARCH_LENGTH = 100
MAX_SEARCH_RESULTS = 25
MAX_NETWORK_NODES = 250


def search_packages(query, limit=MAX_SEARCH_RESULTS):
    query = query.strip()
    if len(query) > MAX_SEARCH_LENGTH or any(ord(char) < 32 for char in query):
        raise ValueError("Search text is invalid or too long.")
    if not query:
        return []

    with driver.session() as session:
        result = session.run("""
            MATCH (p:Package)
            WHERE toLower(p.name) CONTAINS toLower($search_text)
            RETURN p.name AS name, p.latest_version AS latest_version
            ORDER BY p.name
            LIMIT $limit
        """, search_text=query, limit=limit)
        return [record.data() for record in result]


def _package_details(package_name):
    package_name = canonicalize_name(package_name)
    with driver.session() as session:
        result = session.run("""
            MATCH (p:Package {name: $name})
            RETURN elementId(p) AS node_id,
                   p.name AS name,
                   p.latest_version AS latest_version
        """, name=package_name)
        record = result.single()
        return record.data() if record else None


def _get_dependant_level(target_nodes, excluded_node_ids, limit=None):
    query = """
        MATCH (dependent:Package)-[:REQUIRES]->(target:Package)
        WHERE target.name IN $target_names
          AND elementId(target) IN $target_node_ids
          AND NOT elementId(dependent) IN $excluded_node_ids
        RETURN DISTINCT elementId(dependent) AS node_id,
                        dependent.name AS name,
                        dependent.latest_version AS latest_version
        ORDER BY dependent.name
    """
    parameters = {
        "target_names": [node["name"] for node in target_nodes],
        "target_node_ids": [node["node_id"] for node in target_nodes],
        "excluded_node_ids": list(excluded_node_ids),
    }
    if limit is not None:
        query += " LIMIT $limit"
        parameters["limit"] = limit

    with driver.session() as session:
        result = session.run(query, **parameters)
        return [record.data() for record in result]


def get_reverse_dependants(package_name, max_depth=5):
    package = _package_details(package_name)
    if package is None:
        raise ValueError("Package not found in the PyPI dependency graph.")

    expanded = {package["node_id"]}
    discovered = {}
    frontier = [package]
    dependants = []
    depth_counts = []

    for depth in range(1, max_depth + 1):
        # Match the bounded Cypher path semantics: the selected node may
        # itself be returned once if a dependency cycle reaches it.
        level = _get_dependant_level(frontier, discovered)
        depth_counts.append({"depth": depth, "count": len(level)})
        next_frontier = []
        for item in level:
            item["depth"] = depth
            discovered[item["node_id"]] = item
            if item["node_id"] not in expanded:
                expanded.add(item["node_id"])
                next_frontier.append(item)
        dependants.extend(level)
        frontier = next_frontier
        if not frontier:
            depth_counts.extend(
                {"depth": remaining, "count": 0}
                for remaining in range(depth + 1, max_depth + 1)
            )
            break

    direct_count = depth_counts[0]["count"] if depth_counts else 0
    return {
        "package": package,
        "max_depth": max_depth,
        "direct_dependants": direct_count,
        "indirect_dependants": len(dependants) - direct_count,
        "total_dependants": len(dependants),
        "depth_counts": depth_counts,
        "dependants": dependants,
    }


def get_most_depended_on(limit=20):
    with driver.session() as session:
        result = session.run("""
            MATCH (package:Package)<-[:REQUIRES]-(dependent:Package)
            RETURN package.name AS name,
                   package.latest_version AS latest_version,
                   count(DISTINCT dependent) AS direct_dependants
            ORDER BY direct_dependants DESC, package.name
            LIMIT $limit
        """, limit=limit)
        return [record.data() for record in result]


def get_dependency_network(package_name, max_depth=2, max_nodes=MAX_NETWORK_NODES):
    package = _package_details(package_name)
    if package is None:
        raise ValueError("Package not found in the PyPI dependency graph.")

    nodes_by_id = {
        package["node_id"]: {
            "id": package["node_id"],
            "name": package["name"],
            "latest_version": package.get("latest_version"),
            "depth": 0,
        }
    }
    frontier = [package]
    node_truncated = False

    for depth in range(1, max_depth + 1):
        remaining = max_nodes - len(nodes_by_id)
        if remaining <= 0:
            if frontier and depth <= max_depth:
                node_truncated = True
            break
        if not frontier:
            break
        level = _get_dependant_level(frontier, nodes_by_id, limit=remaining + 1)
        if len(level) > remaining:
            node_truncated = True
            level = level[:remaining]
        for item in level:
            nodes_by_id[item["node_id"]] = {
                "id": item["node_id"],
                "name": item["name"],
                "latest_version": item.get("latest_version"),
                "depth": depth,
            }
        frontier = level

    node_ids = list(nodes_by_id)
    with driver.session() as session:
        result = session.run("""
            MATCH (source:Package)-[r:REQUIRES]->(target:Package)
            WHERE elementId(source) IN $node_ids
              AND elementId(target) IN $node_ids
            RETURN elementId(source) AS source_id,
                   elementId(target) AS target_id,
                   source.name AS source,
                   target.name AS target,
                   r.requirement AS requirement
            ORDER BY source.name, target.name
            LIMIT $edge_limit
        """, node_ids=node_ids, edge_limit=3001)
        edge_records = [record.data() for record in result]
        edge_truncated = len(edge_records) > 3000
        edges = edge_records[:3000]

    for index, edge in enumerate(edges):
        edge["id"] = f"{edge['source_id']}->{edge['target_id']}:{index}"

    return {
        "package": package,
        "max_depth": max_depth,
        "truncated": node_truncated or edge_truncated,
        "node_truncated": node_truncated,
        "edge_truncated": edge_truncated,
        "nodes": list(nodes_by_id.values()),
        "edges": edges,
    }
