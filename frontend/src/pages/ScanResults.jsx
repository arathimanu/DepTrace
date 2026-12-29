import { useLocation, Link, useParams } from "react-router-dom";
import DependencyGraph from "../components/DependencyGraph";
import { useEffect, useState } from "react";
import { getDependencyImpact, getScan } from "../services/api";
function ScanResults() {
    const location = useLocation();
    const { resolutionId } = useParams();
    const navigationScan = location.state?.scan?.resolution_id === resolutionId
        ? location.state.scan
        : null;
    const [scanRequest, setScanRequest] = useState(null);
    const scan = navigationScan || (
        scanRequest?.resolutionId === resolutionId ? scanRequest.data : null
    );
    const scanLoading = !scan && scanRequest?.resolutionId !== resolutionId;
    const scanError = scanRequest?.resolutionId === resolutionId
        ? scanRequest.error
        : "";
    const [impactData, setImpactData] = useState(null);
    const [impactLoading, setImpactLoading] = useState(true);
    const [impactError, setImpactError] = useState("");

    useEffect(() => {
        let cancelled = false;
        if (navigationScan) return () => { cancelled = true; };
        getScan(resolutionId)
            .then((data) => {
                if (!cancelled) {
                    setScanRequest({ resolutionId, data, error: "" });
                }
            })
            .catch((error) => {
                if (!cancelled) {
                    setScanRequest({
                        resolutionId,
                        data: null,
                        error: error.response?.data?.detail ||
                            "Unable to retrieve this scan.",
                    });
                }
            });

        return () => { cancelled = true; };
    }, [resolutionId, navigationScan]);

    useEffect(() => {
        let cancelled = false;

        async function fetchImpact() {
            if (!scan?.resolution_id) {
                setImpactLoading(false);
                return;
            }

            setImpactLoading(true);
            setImpactError("");

            try {
                const data = await getDependencyImpact(scan.resolution_id);
                if (!cancelled) setImpactData(data);
            } catch (err) {
                if (!cancelled) {
                    setImpactError(
                        err.response?.data?.detail ||
                        "Unable to load dependency impact analysis."
                    );
                }
            } finally {
                if (!cancelled) setImpactLoading(false);
            }
        }

        fetchImpact();

        return () => {
            cancelled = true;
        };
    }, [scan?.resolution_id]);

    if (scanLoading) {
        return <p className="loading-text">Loading scan results...</p>;
    }

    if (scanError || !scan) {
        return (
            <div className="empty-results">
                <h2>Scan results unavailable</h2>
                <p>{scanError || "No scan results were found for this URL."}</p>
                <Link to="/" className="back-button">
                    Go to Dashboard
                </Link>
            </div>
        );
    }

    const vulnerabilityData = scan.vulnerability_scan;
    const packages = vulnerabilityData.package_results || [];

    const vulnerablePackages = packages.filter(
        (pkg) => pkg.vulnerability_count > 0
    );

    const severityCount = packages.reduce(
        (total, pkg) => total + pkg.vulnerability_count,
        0
    );
    const failedPackages = vulnerabilityData.packages_failed || [];
    const hasIncompleteScan = failedPackages.length > 0 ||
        packages.some((pkg) => pkg.osv_query_status &&
            pkg.osv_query_status !== "completed");

    return (
        <div className="results-page">
            <div className="page-heading">
                <div>
                    <p className="eyebrow">ANALYSIS COMPLETE</p>
                    <h1>Scan Results</h1>
                    <p className="page-description">
                        Security analysis for {scan.project_name}
                    </p>
                </div>

                <Link to="/" className="back-button">
                    ← New Scan
                </Link>
            </div>

            <div className={`success-banner ${hasIncompleteScan ? "scan-warning-banner" : ""}`}>
                <span>{hasIncompleteScan ? "!" : "✓"}</span>
                <div>
                    <strong>{hasIncompleteScan ? "Scan completed with incomplete OSV checks" : "Scan completed successfully"}</strong>
                    <p>
                        {hasIncompleteScan
                            ? `${failedPackages.length} package queries failed or have no recorded status. Missing results are not treated as safe.`
                            : `All ${vulnerabilityData.packages_scanned} package queries completed without errors.`}
                    </p>
                </div>
            </div>

            <div className="stats-grid">
                <div className="stat-card">
                    <div className="stat-top">
                        <span className="stat-title">Total Packages</span>
                    </div>
                    <h2>{scan.dependency_count}</h2>
                    <p>Resolved dependencies</p>
                </div>

                <div className="stat-card">
                    <div className="stat-top">
                        <span className="stat-title">Vulnerabilities</span>
                    </div>
                    <h2 className="danger-text">{severityCount}</h2>
                    <p>Package-vulnerability matches</p>
                </div>

                <div className="stat-card">
                    <div className="stat-top">
                        <span className="stat-title">Direct Dependencies</span>
                    </div>
                    <h2>{scan.direct_dependencies}</h2>
                    <p>Declared by your project</p>
                </div>

                <div className="stat-card">
                    <div className="stat-top">
                        <span className="stat-title">Transitive Dependencies</span>
                    </div>
                    <h2>{scan.transitive_dependencies}</h2>
                    <p>Installed through other packages</p>
                </div>
            </div>

            <section className="results-section">
                <div className="section-heading">
                    <div>
                        <h2>Dependency Graph</h2>
                        <p>
                            Explore how your project's packages depend on one another.
                        </p>
                    </div>
                </div>

                <DependencyGraph
                    resolutionId={scan.resolution_id}
                    vulnerablePackages={packages.filter(
                        (pkg) => pkg.vulnerability_count > 0
                    )}
                />
            </section>

            <section className="results-section">
                <div className="section-heading">
                    <div>
                        <h2>Dependency Impact Analysis</h2>
                        <p>
                            Direct and transitive dependants affected by vulnerable packages.
                        </p>
                    </div>
                </div>

                {impactLoading ? (
                    <p className="loading-text">Loading dependency impact analysis...</p>
                ) : impactError ? (
                    <p className="error-message">{impactError}</p>
                ) : (
                    <>
                        <div className="impact-summary">
                            <div className="stat-card">
                                <span className="stat-title">Vulnerable Packages</span>
                                <h2>{impactData?.total_vulnerable_packages ?? 0}</h2>
                                <p>Packages with known vulnerability matches</p>
                            </div>
                            <div className="stat-card">
                                <span className="stat-title">Impact Relationships</span>
                                <h2>{impactData?.total_impact_relationships ?? 0}</h2>
                                <p>Vulnerable package to dependant paths</p>
                            </div>
                        </div>

                        {!impactData?.vulnerable_packages?.length ? (
                            <p className="empty-message">
                                No vulnerable packages were found for impact analysis.
                            </p>
                        ) : (
                            impactData.vulnerable_packages.map((item) => (
                                <div
                                    className="vulnerability-card impact-card"
                                    key={`${item.package_id}-${item.vulnerability_id}`}
                                >
                                    <div className="vulnerability-header">
                                        <strong>{item.package}=={item.version}</strong>
                                        <span className="vulnerable-badge">
                                            {item.impact_count} impacted dependants
                                        </span>
                                    </div>
                                    <p className="impact-vulnerability-id">
                                        Vulnerability: <strong>{item.vulnerability_id}</strong>
                                    </p>
                                    <p>{item.summary || "No summary provided."}</p>

                                    {item.impacted_dependants?.length ? (
                                        <div className="table-wrapper">
                                            <table className="results-table">
                                                <thead>
                                                    <tr>
                                                        <th>Impacted Dependant</th>
                                                        <th>Version</th>
                                                        <th>Dependency Hops</th>
                                                    </tr>
                                                </thead>
                                                <tbody>
                                                    {item.impacted_dependants.map((dependant) => (
                                                        <tr key={`${dependant.id}-${dependant.hops}`}>
                                                            <td className="package-name">{dependant.name}</td>
                                                            <td>{dependant.version}</td>
                                                            <td>{dependant.hops}</td>
                                                        </tr>
                                                    ))}
                                                </tbody>
                                            </table>
                                        </div>
                                    ) : (
                                        <p className="empty-message impact-empty">
                                            No dependent packages are impacted by this vulnerability.
                                        </p>
                                    )}
                                </div>
                            ))
                        )}
                    </>
                )}
            </section>

            <section className="results-section">
                <div className="section-heading">
                    <div>
                        <h2>Vulnerable Packages</h2>
                        <p>
                            Packages with known OSV vulnerability matches.
                        </p>
                    </div>
                    <span className="danger-tag">
                        {vulnerablePackages.length} affected packages
                    </span>
                </div>

                {vulnerablePackages.length === 0 ? (
                    <p className="empty-message">
                        {hasIncompleteScan
                            ? "No matches are recorded for the completed queries. Incomplete OSV checks are not treated as safe."
                            : "No known OSV vulnerability matches were found."}
                    </p>
                ) : (
                    <div className="table-wrapper">
                        <table className="results-table">
                            <thead>
                                <tr>
                                    <th>Package</th>
                                    <th>Version</th>
                                    <th>Vulnerabilities</th>
                                    <th>Status</th>
                                </tr>
                            </thead>

                            <tbody>
                                {vulnerablePackages.map((pkg) => (
                                    <tr key={`${pkg.name}-${pkg.version}`}>
                                        <td className="package-name">{pkg.name}</td>
                                        <td>{pkg.version}</td>
                                        <td>{pkg.vulnerability_count}</td>
                                        <td>
                                            <span className="vulnerable-badge">
                                                Vulnerable
                                            </span>
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                )}
            </section>

            <section className="results-section">
                <div className="section-heading">
                    <div>
                        <h2>All Resolved Packages</h2>
                        <p>Complete dependency inventory for this scan.</p>
                    </div>
                </div>

                <div className="table-wrapper">
                    <table className="results-table">
                        <thead>
                            <tr>
                                <th>Package</th>
                                <th>Version</th>
                                <th>Vulnerability Matches</th>
                                <th>Status</th>
                            </tr>
                        </thead>

                        <tbody>
                            {packages.map((pkg) => (
                                <tr key={`${pkg.name}-${pkg.version}`}>
                                    <td className="package-name">{pkg.name}</td>
                                    <td>{pkg.version}</td>
                                    <td>{pkg.vulnerability_count}</td>
                                    <td>
                                        {pkg.vulnerability_count > 0 ? (
                                            <span className="vulnerable-badge">
                                                Vulnerable
                                            </span>
                                        ) : pkg.osv_query_status === "failed" ? (
                                            <span className="vulnerable-badge">Scan failed</span>
                                        ) : pkg.osv_query_status !== "completed" ? (
                                            <span className="vulnerable-badge">Not recorded</span>
                                        ) : (
                                            <span className="clear-badge">
                                                No known match
                                            </span>
                                        )}
                                    </td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            </section>

            {vulnerablePackages.map((pkg) => (
                <section
                    className="results-section"
                    key={`details-${pkg.name}`}
                >
                    <div className="section-heading">
                        <div>
                            <h2>{pkg.name} Vulnerability Details</h2>
                            <p>Installed version: {pkg.version}</p>
                        </div>
                    </div>

                    {pkg.vulnerabilities.map((vulnerability) => (
                        <div
                            className="vulnerability-card"
                            key={vulnerability.id}
                        >
                            <div className="vulnerability-header">
                                <strong>{vulnerability.id}</strong>
                                <span className="vulnerable-badge">
                                    Known vulnerability
                                </span>
                            </div>

                            <p>{vulnerability.summary}</p>

                            <div className="alias-list">
                                {vulnerability.aliases.map((alias) => (
                                    <span key={alias}>{alias}</span>
                                ))}
                            </div>

                            {vulnerability.severity_vectors?.map((vector) => (
                                <code className="severity-vector" key={vector}>
                                    {vector}
                                </code>
                            ))}
                        </div>
                    ))}
                </section>
            ))}

            <div className="scan-metadata">
                <p>
                    <strong>Resolution ID:</strong> {scan.resolution_id}
                </p>
                <p>
                    <strong>Dependency relationships:</strong>{" "}
                    {scan.dependency_relationships}
                </p>
            </div>
        </div>
    );
}

export default ScanResults;
