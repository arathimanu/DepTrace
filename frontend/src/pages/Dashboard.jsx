import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import UploadBox from "../components/UploadBox";
import { getDashboardSummary, getScanHistory, getSystemHealth } from "../services/api";

function Dashboard() {
    const navigate = useNavigate();
    const [scans, setScans] = useState([]);
    const [historyLoading, setHistoryLoading] = useState(true);
    const [historyError, setHistoryError] = useState("");
    const [summary, setSummary] = useState(null);
    const [summaryLoading, setSummaryLoading] = useState(true);
    const [summaryError, setSummaryError] = useState("");
    const [health, setHealth] = useState(null);
    const [healthLoading, setHealthLoading] = useState(true);
    const [healthError, setHealthError] = useState("");

    useEffect(() => {
        let cancelled = false;

        getScanHistory()
            .then((data) => {
                if (!cancelled) setScans(data);
            })
            .catch((error) => {
                if (!cancelled) {
                    setHistoryError(
                        error.response?.data?.detail ||
                        "Unable to load previous scans."
                    );
                }
            })
            .finally(() => {
                if (!cancelled) setHistoryLoading(false);
            });

        return () => { cancelled = true; };
    }, []);

    useEffect(() => {
        let cancelled = false;
        getDashboardSummary()
            .then((data) => {
                if (!cancelled) setSummary(data);
            })
            .catch((error) => {
                if (!cancelled) {
                    setSummaryError(error.response?.data?.detail || "Unable to load dashboard statistics.");
                }
            })
            .finally(() => {
                if (!cancelled) setSummaryLoading(false);
            });
        return () => { cancelled = true; };
    }, []);

    useEffect(() => {
        let cancelled = false;
        getSystemHealth()
            .then((data) => {
                if (!cancelled) setHealth(data);
            })
            .catch((error) => {
                if (!cancelled) {
                    setHealthError(error.response?.data?.detail || "Backend health check did not respond.");
                }
            })
            .finally(() => {
                if (!cancelled) setHealthLoading(false);
            });
        return () => { cancelled = true; };
    }, []);

    const openScan = (resolutionId) => navigate(`/results/${resolutionId}`);
    const openScanFromKey = (event, resolutionId) => {
        if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            openScan(resolutionId);
        }
    };
    const backendStatus = healthError ? "unavailable" : health?.backend_status || "unknown";
    const neo4jStatus = healthError ? "unknown" : health?.neo4j_status || "unknown";

    return (
        <div className="dashboard">
            <div className="page-heading">
                <div>
                    <p className="eyebrow">OVERVIEW</p>
                    <h1>Security Dashboard</h1>
                    <p className="page-description">
                        Analyse your Python dependencies and discover security risks.
                    </p>
                </div>

                <span className="version-tag">DepTrace v1.0</span>
            </div>

            <div className="dashboard-overview" aria-label="Application statistics">
                <div className="dashboard-total">
                    <span className="metric-label">Total scans</span>
                    <strong>{summaryLoading || summaryError ? "—" : summary?.total_scans}</strong>
                    <small>Stored resolutions in Neo4j</small>
                </div>
                <div className="dashboard-metrics">
                    <div><span className="metric-label">Packages analysed</span><strong>{summaryLoading || summaryError ? "—" : summary?.packages_analysed}</strong><small>Sum across scans; repeated versions count per scan</small></div>
                    <div><span className="metric-label">Vulnerable packages</span><strong>{summaryLoading || summaryError ? "—" : summary?.vulnerable_packages}</strong><small>Distinct package-version records</small></div>
                    <div><span className="metric-label">Vulnerability matches</span><strong>{summaryLoading || summaryError ? "—" : summary?.vulnerability_matches}</strong><small>Distinct scan, package and vulnerability matches</small></div>
                </div>
            </div>

            {summaryLoading ? (
                <p className="loading-text dashboard-summary-message">Loading dashboard statistics...</p>
            ) : summaryError ? (
                <p className="error-message dashboard-summary-message">{summaryError}</p>
            ) : null}

            <section className="results-section health-section">
                <div className="section-heading">
                    <div>
                        <h2>System Health</h2>
                        <p>Live status for the API and its Neo4j connection.</p>
                    </div>
                    {healthLoading && <span className="section-tag">CHECKING</span>}
                </div>
                {healthError && <p className="error-message">{healthError}</p>}
                <div className="health-grid">
                    <div className="health-item">
                        <span className={`health-dot health-${backendStatus}`}></span>
                        <div><strong>FastAPI backend</strong><span>{healthLoading ? "Checking" : backendStatus}</span></div>
                    </div>
                    <div className="health-item">
                        <span className={`health-dot health-${neo4jStatus}`}></span>
                        <div><strong>Neo4j database</strong><span>{healthLoading ? "Checking" : neo4jStatus}</span></div>
                    </div>
                </div>
            </section>

            <section className="scan-section">
                <div className="section-heading">
                    <div>
                        <h2>Start a New Scan</h2>
                        <p>Upload your project's dependency file to get started.</p>
                    </div>
                    <span className="section-tag">PYTHON PROJECT</span>
                </div>

                <UploadBox />
            </section>

            <section className="results-section">
                <div className="section-heading">
                    <div>
                        <h2>Recent Scan Activity</h2>
                        <p>Most recent scans, vulnerability findings, and query status.</p>
                    </div>
                </div>

                {historyLoading ? (
                    <p className="loading-text">Loading scan history...</p>
                ) : historyError ? (
                    <p className="error-message">{historyError}</p>
                ) : scans.length === 0 ? (
                    <p className="empty-message">No previous scans yet. Upload a requirements file to get started.</p>
                ) : (
                    <div className="table-wrapper">
                        <table className="results-table">
                            <thead>
                                <tr>
                                    <th>Project</th>
                                    <th>Scan Date</th>
                                    <th>Resolved Packages</th>
                                    <th>Vulnerable Packages</th>
                                    <th>Vulnerability Matches</th>
                                    <th>Status</th>
                                </tr>
                            </thead>
                            <tbody>
                                {scans.slice(0, 8).map((scan) => (
                                    <tr
                                        key={scan.resolution_id}
                                        className="clickable-scan-row"
                                        role="link"
                                        tabIndex={0}
                                        aria-label={`Open results for ${scan.project_name}`}
                                        onClick={() => openScan(scan.resolution_id)}
                                        onKeyDown={(event) => openScanFromKey(event, scan.resolution_id)}
                                    >
                                        <td className="package-name">{scan.project_name}</td>
                                        <td>{scan.scan_date ? new Date(scan.scan_date).toLocaleString() : "Unknown"}</td>
                                        <td>{scan.package_count}</td>
                                        <td>{scan.vulnerable_packages ?? "—"}</td>
                                        <td>{scan.vulnerability_matches}</td>
                                        <td>
                                            <span className={`scan-history-status ${scan.scan_status === "Completed" ? "history-completed" : scan.scan_status === "Partial" ? "history-partial" : scan.scan_status === "Failed" ? "history-failed" : "history-unknown"}`}>
                                                {scan.scan_status}
                                            </span>
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                )}
            </section>

            <section className="info-section">
                <div className="info-card">
                    <span className="info-icon">01</span>
                    <h3>Resolve Dependencies</h3>
                    <p>
                        Identify direct and transitive packages using pip's
                        dependency resolver.
                    </p>
                </div>

                <div className="info-card">
                    <span className="info-icon">02</span>
                    <h3>Build Dependency Graph</h3>
                    <p>
                        Map package relationships and versions using the Neo4j
                        graph database.
                    </p>
                </div>

                <div className="info-card">
                    <span className="info-icon">03</span>
                    <h3>Detect Vulnerabilities</h3>
                    <p>
                        Check resolved package versions against the OSV
                        vulnerability database.
                    </p>
                </div>
            </section>
        </div>
    );
}

export default Dashboard;
