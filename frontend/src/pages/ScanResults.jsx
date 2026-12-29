import { useLocation, Link, useParams } from "react-router-dom";
import DependencyGraph from "../components/DependencyGraph";
import { useEffect, useState } from "react";
import { getDependencyImpact, getScan } from "../services/api";
import StatCard from "../components/StatCard";

function normalizeSeverity(value) {
    if (typeof value !== "string") return "Unknown";
    const normalized = value.trim().toLowerCase();
    if (["critical", "high", "medium", "low"].includes(normalized)) {
        return normalized[0].toUpperCase() + normalized.slice(1);
    }
    return "Unknown";
}

function numericCvssScore(value) {
    if (typeof value === "number" && Number.isFinite(value)) return value;
    if (typeof value === "string" && /^\d+(?:\.\d+)?$/.test(value.trim())) {
        const score = Number(value);
        return score >= 0 && score <= 10 ? score : null;
    }
    return null;
}

function severityFromScore(score) {
    if (score === null) return "Unknown";
    if (score >= 9) return "Critical";
    if (score >= 7) return "High";
    if (score >= 4) return "Medium";
    if (score > 0) return "Low";
    return "Unknown";
}

function getCvssEntries(vulnerability) {
    const entries = vulnerability.severity_entries || vulnerability.cvss ||
        (Array.isArray(vulnerability.severity) ? vulnerability.severity : []);
    return Array.isArray(entries) ? entries.filter((entry) => entry && typeof entry === "object") : [];
}

function getAffectedRangeLines(value) {
    if (!value) return [];
    let affected = value;
    if (typeof affected === "string") {
        try {
            affected = JSON.parse(affected);
        } catch {
            return [];
        }
    }
    if (!Array.isArray(affected)) return [];

    return affected.flatMap((item) => {
        if (!item || typeof item !== "object") return [];
        const lines = [];
        if (Array.isArray(item.versions) && item.versions.length) {
            lines.push(`Versions: ${item.versions.join(", ")}`);
        }
        for (const range of item.ranges || []) {
            const events = (range.events || []).flatMap((event) =>
                Object.entries(event).map(([kind, version]) => `${kind}: ${version}`)
            );
            if (events.length) lines.push(`${range.type || "Range"}: ${events.join(" → ")}`);
        }
        return lines;
    });
}

function VulnerabilityFinding({ vulnerability }) {
    const cvssEntries = getCvssEntries(vulnerability);
    const vectors = Array.isArray(vulnerability.severity_vectors)
        ? vulnerability.severity_vectors
        : [];
    const primarySeverity = normalizeSeverity(
        vulnerability.severity || vulnerability.database_specific?.severity
    );
    const firstCvssEntryScore = cvssEntries.length === 1
        ? numericCvssScore(
            cvssEntries[0].base_score ?? cvssEntries[0].baseScore ?? cvssEntries[0].score
        )
        : null;
    const primaryCvssScore = numericCvssScore(vulnerability.cvss_score) ?? firstCvssEntryScore;
    const effectiveSeverity = primarySeverity !== "Unknown"
        ? primarySeverity
        : severityFromScore(primaryCvssScore);
    const displayedCvssScore = cvssEntries.length > 1
        ? "See individual records"
        : (primaryCvssScore ?? "Not available");
    const affectedRanges = getAffectedRangeLines(vulnerability.affected_ranges);
    const description = vulnerability.details || vulnerability.summary;

    return (
        <details className="finding-detail">
            <summary className="finding-summary">
                <span className="finding-id">{vulnerability.id || "ID not available"}</span>
                <span className={`severity-badge severity-${effectiveSeverity.toLowerCase()}`}>
                    {effectiveSeverity}
                </span>
            </summary>
            <div className="finding-content">
                <p className="finding-description">
                    {description || "Description not available."}
                </p>
                {vulnerability.summary && vulnerability.details && vulnerability.summary !== vulnerability.details && (
                    <p className="finding-summary-text"><strong>Summary:</strong> {vulnerability.summary}</p>
                )}

                <div className="finding-meta-grid">
                    <div><span>CVSS score</span><strong>{displayedCvssScore}</strong></div>
                    <div><span>CVSS severity</span><strong>{effectiveSeverity}</strong></div>
                    <div><span>Published</span><strong>{vulnerability.published || "Not available"}</strong></div>
                    <div><span>Modified</span><strong>{vulnerability.modified || "Not available"}</strong></div>
                </div>

                {cvssEntries.length > 0 && (
                    <div className="cvss-entry-list">
                        <h4>CVSS records</h4>
                        {cvssEntries.map((entry, index) => {
                            const score = numericCvssScore(entry.base_score ?? entry.baseScore ?? entry.score);
                            const entrySeverity = normalizeSeverity(entry.severity) !== "Unknown"
                                ? normalizeSeverity(entry.severity)
                                : severityFromScore(score);
                            const vector = entry.vector || (
                                typeof entry.score === "string" && numericCvssScore(entry.score) === null
                                    ? entry.score
                                    : ""
                            );
                            return (
                                <div className="cvss-entry" key={`${entry.source || entry.type || "cvss"}-${index}`}>
                                    <span>Source: {entry.source || "Not available"}</span>
                                    <span>Type/version: {entry.type || entry.version || "Not available"}</span>
                                    <span>Score: {score ?? "Not available"}</span>
                                    <span>Severity: <b className={`severity-badge severity-${entrySeverity.toLowerCase()}`}>{entrySeverity}</b></span>
                                    {vector && <code className="severity-vector">{vector}</code>}
                                </div>
                            );
                        })}
                    </div>
                )}

                <div className="finding-field">
                    <strong>CVSS vectors</strong>
                    {vectors.length ? vectors.map((vector, index) => (
                        <code className="severity-vector" key={`${vector}-${index}`}>{vector}</code>
                    )) : <span>Not available</span>}
                </div>

                <div className="finding-field">
                    <strong>Affected versions</strong>
                    {affectedRanges.length ? affectedRanges.map((range, index) => (
                        <span className="affected-range" key={`${range}-${index}`}>{range}</span>
                    )) : <span>Not available</span>}
                </div>

                <div className="finding-field">
                    <strong>Aliases</strong>
                    {vulnerability.aliases?.length ? (
                        <div className="alias-list">
                            {vulnerability.aliases.map((alias) => <span key={alias}>{alias}</span>)}
                        </div>
                    ) : <span>Not available</span>}
                </div>

                {vulnerability.id && (
                    <a
                        className="osv-record-link"
                        href={`https://osv.dev/vulnerability/${encodeURIComponent(vulnerability.id)}`}
                        target="_blank"
                        rel="noreferrer"
                    >
                        View OSV record ↗
                    </a>
                )}
            </div>
        </details>
    );
}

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
    const packages = vulnerabilityData?.package_results || [];

    const vulnerablePackages = packages.filter(
        (pkg) => pkg.vulnerability_count > 0
    );

    const totalVulnerabilityMatches = packages.reduce(
        (total, pkg) => total + pkg.vulnerability_count,
        0
    );
    const failedPackages = vulnerabilityData?.packages_failed || [];
    const resolvedPackageCount = scan.dependency_count ?? packages.length;
    const recordedStatuses = packages.some((pkg) => pkg.osv_query_status);
    const successfulQueries = recordedStatuses
        ? packages.filter((pkg) => pkg.osv_query_status === "completed").length
        : (vulnerabilityData?.packages_scanned || 0);
    const failedQueries = Math.max(
        failedPackages.length,
        packages.filter((pkg) => pkg.osv_query_status === "failed").length
    );
    const unrecordedQueries = Math.max(
        0,
        resolvedPackageCount - successfulQueries - failedQueries
    );
    const scanStatus = successfulQueries === resolvedPackageCount && failedQueries === 0
        ? "Completed"
        : successfulQueries === 0 && failedQueries >= resolvedPackageCount && resolvedPackageCount > 0
            ? "Failed"
            : "Partially completed";
    const scanStatusColor = scanStatus === "Completed" ? "green" :
        scanStatus === "Failed" ? "red" : "purple";

    return (
        <div className="results-page">
            <div className="page-heading">
                <div>
                    <p className="eyebrow">VULNERABILITY ANALYSIS</p>
                    <h1>Scan Results</h1>
                    <p className="page-description">
                        Security analysis for {scan.project_name}
                    </p>
                </div>

                <Link to="/" className="back-button">
                    ← New Scan
                </Link>
            </div>

            <div className={`scan-summary-banner scan-status-${scanStatus.toLowerCase().replaceAll(" ", "-")}`}>
                <span>{scanStatus === "Completed" ? "✓" : scanStatus === "Failed" ? "×" : "!"}</span>
                <div>
                    <strong>{scanStatus} OSV scan</strong>
                    <p>
                        {scanStatus === "Completed"
                            ? `OSV checks completed for all ${successfulQueries} resolved packages.`
                            : `${successfulQueries} successful, ${failedQueries} failed, and ${unrecordedQueries} without a recorded query status. Incomplete checks are not treated as safe.`}
                    </p>
                </div>
            </div>

            <div className="stats-grid scan-summary-grid">
                <StatCard title="Resolved Packages" value={resolvedPackageCount} subtitle="Packages included in this scan" icon="◇" color="blue" />
                <StatCard title="Vulnerable Packages" value={vulnerablePackages.length} subtitle="Packages with OSV matches" icon="!" color="red" />
                <StatCard title="Vulnerability Matches" value={totalVulnerabilityMatches} subtitle="Distinct package and vulnerability matches" icon="⌘" color="purple" />
                <StatCard title="Successful OSV Queries" value={successfulQueries} subtitle="Package versions checked" icon="✓" color="green" />
                <StatCard title="Failed OSV Queries" value={failedQueries} subtitle="Results are unknown for these packages" icon="×" color="red" />
                <StatCard title="Scan Status" value={scanStatus} subtitle="OSV query completeness" icon="●" color={scanStatusColor} />
                <StatCard title="Direct Dependencies" value={scan.direct_dependencies} subtitle="Declared by your project" icon="↳" color="blue" />
                <StatCard title="Transitive Dependencies" value={scan.transitive_dependencies} subtitle="Installed through other packages" icon="↗" color="purple" />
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
                        <h2>Vulnerability Findings</h2>
                        <p>Findings are grouped by the affected resolved package.</p>
                    </div>
                    <span className="danger-tag">
                        {vulnerablePackages.length} packages · {totalVulnerabilityMatches} matches
                    </span>
                </div>

                {vulnerablePackages.length === 0 ? (
                    <p className="empty-message">
                        {scanStatus !== "Completed"
                            ? "No matches are recorded for the completed queries. Incomplete OSV checks are not treated as safe."
                            : "No known OSV vulnerability matches were found."}
                    </p>
                ) : (
                    <div className="package-findings-list">
                        {vulnerablePackages.map((pkg) => (
                            <article className="package-finding-group" key={`${pkg.name}-${pkg.version}`}>
                                <div className="package-finding-heading">
                                    <div>
                                        <h3>{pkg.name} <span>{pkg.version}</span></h3>
                                        <p>{pkg.vulnerability_count} vulnerability match{pkg.vulnerability_count === 1 ? "" : "es"}</p>
                                    </div>
                                    {pkg.osv_query_status === "failed" ? (
                                        <span className="severity-badge severity-unknown">Match recorded · latest query failed</span>
                                    ) : (
                                        <span className="vulnerable-badge">Vulnerable</span>
                                    )}
                                </div>
                                {(pkg.vulnerabilities || []).length ? (
                                    <div className="package-finding-details">
                                        {pkg.vulnerabilities.map((vulnerability, index) => (
                                            <VulnerabilityFinding
                                                vulnerability={vulnerability}
                                                key={`${vulnerability.id || pkg.name}-${index}`}
                                            />
                                        ))}
                                    </div>
                                ) : (
                                    <p className="empty-message finding-data-missing">
                                        A vulnerability match is recorded, but its details are not available.
                                    </p>
                                )}
                            </article>
                        ))}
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
                                        {pkg.vulnerability_count > 0 && pkg.osv_query_status === "failed" ? (
                                            <span className="vulnerable-badge">Match found · query failed</span>
                                        ) : pkg.vulnerability_count > 0 ? (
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
