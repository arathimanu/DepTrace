import { useEffect, useState } from "react";
import EcosystemGraph from "../components/EcosystemGraph";
import StatCard from "../components/StatCard";
import {
    getEcosystemDependants,
    getEcosystemNetwork,
    getMostDependedOnPackages,
    searchEcosystemPackages,
} from "../services/api";

function EcosystemExplorer() {
    const [query, setQuery] = useState("");
    const [searchResult, setSearchResult] = useState(null);
    const [popularState, setPopularState] = useState({ loading: true, packages: [], error: "" });
    const [exploration, setExploration] = useState(null);

    useEffect(() => {
        let cancelled = false;
        getMostDependedOnPackages()
            .then((packages) => {
                if (!cancelled) setPopularState({ loading: false, packages, error: "" });
            })
            .catch((error) => {
                if (!cancelled) {
                    setPopularState({
                        loading: false,
                        packages: [],
                        error: error.response?.data?.detail || "Unable to load popular packages.",
                    });
                }
            });
        return () => { cancelled = true; };
    }, []);

    useEffect(() => {
        const term = query.trim();
        if (!term) return undefined;
        let cancelled = false;
        const timer = setTimeout(() => {
            setSearchResult({ term, packages: [], loading: true, error: "" });
            searchEcosystemPackages(term)
                .then((packages) => {
                    if (!cancelled) setSearchResult({ term, packages, loading: false, error: "" });
                })
                .catch((error) => {
                    if (!cancelled) {
                        setSearchResult({
                            term,
                            packages: [],
                            loading: false,
                            error: error.response?.data?.detail || "Package search failed.",
                        });
                    }
                });
        }, 250);
        return () => {
            cancelled = true;
            clearTimeout(timer);
        };
    }, [query]);

    const selectPackage = async (packageName) => {
        setQuery(packageName);
        setSearchResult(null);
        setExploration({ name: packageName, loading: true, error: "" });
        try {
            const [statistics, network] = await Promise.all([
                getEcosystemDependants(packageName),
                getEcosystemNetwork(packageName),
            ]);
            setExploration({ name: packageName, statistics, network, loading: false, error: "" });
        } catch (error) {
            setExploration({
                name: packageName,
                loading: false,
                error: error.response?.data?.detail || "Unable to load this package's ecosystem data.",
            });
        }
    };

    const visibleSearch = query.trim() && searchResult?.term === query.trim()
        ? searchResult
        : null;

    return (
        <div className="ecosystem-page">
            <div className="page-heading">
                <div>
                    <p className="eyebrow">PYPI ECOSYSTEM</p>
                    <h1>Ecosystem Explorer</h1>
                    <p className="page-description">
                        Explore package metadata relationships and potential downstream reach.
                    </p>
                </div>
                <span className="version-tag">PACKAGE GRAPH</span>
            </div>

            <section className="results-section ecosystem-search-section">
                <div className="section-heading">
                    <div>
                        <h2>Find a Package</h2>
                        <p>Search the existing PyPI package graph by name.</p>
                    </div>
                </div>
                <div className="ecosystem-search-wrap">
                    <input
                        className="ecosystem-search-input"
                        type="search"
                        value={query}
                        onChange={(event) => setQuery(event.target.value)}
                        placeholder="Search packages, for example requests"
                        aria-label="Search packages"
                    />
                    {visibleSearch && exploration?.name !== visibleSearch.term && (
                        <div className="package-suggestions">
                            {visibleSearch.loading ? (
                                <p className="loading-text">Searching packages...</p>
                            ) : visibleSearch.error ? (
                                <p className="error-message">{visibleSearch.error}</p>
                            ) : visibleSearch.packages.length === 0 ? (
                                <p className="empty-message">No packages found for “{visibleSearch.term}”.</p>
                            ) : visibleSearch.packages.map((pkg) => (
                                <button
                                    key={pkg.name}
                                    className="package-suggestion"
                                    onClick={() => selectPackage(pkg.name)}
                                >
                                    <span>{pkg.name}</span>
                                    <small>{pkg.latest_version || "Version unavailable"}</small>
                                </button>
                            ))}
                        </div>
                    )}
                </div>
                <p className="ecosystem-note">
                    Relationships come from package metadata and describe potential downstream reach. They do not confirm that a package installs or uses a particular vulnerable version.
                </p>
            </section>

            {exploration?.loading && (
                <section className="results-section">
                    <p className="loading-text">Loading ecosystem data for {exploration.name}...</p>
                </section>
            )}
            {exploration?.error && (
                <section className="results-section">
                    <p className="error-message">{exploration.error}</p>
                </section>
            )}

            {exploration?.statistics && exploration?.network && (
                <>
                    <section className="results-section">
                        <div className="section-heading">
                            <div>
                                <h2>{exploration.statistics.package.name}</h2>
                                <p>Latest version: {exploration.statistics.package.latest_version || "Not available"}</p>
                            </div>
                            <span className="section-tag">POTENTIAL DOWNSTREAM REACH</span>
                        </div>
                        <div className="stats-grid ecosystem-stats-grid">
                            <StatCard title="Direct Dependants" value={exploration.statistics.direct_dependants} subtitle="One metadata dependency hop" icon="1" color="blue" />
                            <StatCard title="Indirect Dependants" value={exploration.statistics.indirect_dependants} subtitle="Two to five dependency hops" icon="↗" color="purple" />
                            <StatCard title="Total within 5 Hops" value={exploration.statistics.total_dependants} subtitle="Distinct upstream packages" icon="Σ" color="green" />
                        </div>
                        <div className="table-wrapper">
                            <table className="results-table">
                                <thead>
                                    <tr><th>Dependency Depth</th><th>Distinct Packages</th><th>Interpretation</th></tr>
                                </thead>
                                <tbody>
                                    {exploration.statistics.depth_counts.map((item) => (
                                        <tr key={item.depth}>
                                            <td>{item.depth} hop{item.depth === 1 ? "" : "s"}</td>
                                            <td>{item.count}</td>
                                            <td>{item.depth === 1 ? "Direct dependant" : "Indirect dependant"}</td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        </div>
                    </section>

                    <section className="results-section">
                        <div className="section-heading">
                            <div>
                                <h2>Dependency Network</h2>
                                <p>Direct dependants are one hop away; indirect dependants are two or more hops away. Arrows point from a package to a dependency it declares.</p>
                            </div>
                            <span className="section-tag">{exploration.network.nodes.length} NODES</span>
                        </div>
                        <EcosystemGraph key={exploration.network.package.name} graphData={exploration.network} />
                    </section>
                </>
            )}

            <section className="results-section">
                <div className="section-heading">
                    <div>
                        <h2>Most Depended-On Packages</h2>
                        <p>Packages with the highest number of distinct direct dependants.</p>
                    </div>
                </div>
                {popularState.loading ? (
                    <p className="loading-text">Loading popular packages...</p>
                ) : popularState.error ? (
                    <p className="error-message">{popularState.error}</p>
                ) : popularState.packages.length === 0 ? (
                    <p className="empty-message">No package dependency data is available.</p>
                ) : (
                    <div className="table-wrapper">
                        <table className="results-table">
                            <thead>
                                <tr><th>Rank</th><th>Package</th><th>Latest Version</th><th>Direct Dependants</th><th>Action</th></tr>
                            </thead>
                            <tbody>
                                {popularState.packages.map((pkg, index) => (
                                    <tr key={pkg.name}>
                                        <td>{index + 1}</td>
                                        <td className="package-name">{pkg.name}</td>
                                        <td>{pkg.latest_version || "Not available"}</td>
                                        <td>{pkg.direct_dependants}</td>
                                        <td>
                                            <button className="history-view-button" onClick={() => selectPackage(pkg.name)}>
                                                Explore
                                            </button>
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                )}
            </section>
        </div>
    );
}

export default EcosystemExplorer;
