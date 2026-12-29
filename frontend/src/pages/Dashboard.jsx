import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import StatCard from "../components/StatCard";
import UploadBox from "../components/UploadBox";
import { getScanHistory } from "../services/api";

function Dashboard() {
    const [scans, setScans] = useState([]);
    const [historyLoading, setHistoryLoading] = useState(true);
    const [historyError, setHistoryError] = useState("");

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

            <div className="stats-grid">
                <StatCard
                    title="Packages Analysed"
                    value="—"
                    subtitle="Awaiting first scan"
                    icon="◇"
                    color="blue"
                />

                <StatCard
                    title="Vulnerabilities"
                    value="—"
                    subtitle="Awaiting first scan"
                    icon="!"
                    color="red"
                />

                <StatCard
                    title="Dependency Links"
                    value="—"
                    subtitle="Awaiting first scan"
                    icon="⌘"
                    color="purple"
                />

                <StatCard
                    title="Direct Dependencies"
                    value="—"
                    subtitle="Awaiting first scan"
                    icon="↳"
                    color="green"
                />
            </div>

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
                        <h2>Scan History</h2>
                        <p>Revisit a previous dependency and vulnerability scan.</p>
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
                                    <th>Packages</th>
                                    <th>Vulnerabilities</th>
                                    <th>Status</th>
                                    <th>Action</th>
                                </tr>
                            </thead>
                            <tbody>
                                {scans.map((scan) => (
                                    <tr key={scan.resolution_id}>
                                        <td className="package-name">{scan.project_name}</td>
                                        <td>{scan.scan_date ? new Date(scan.scan_date).toLocaleString() : "Unknown"}</td>
                                        <td>{scan.package_count}</td>
                                        <td>{scan.vulnerability_matches}</td>
                                        <td>
                                            <span className={scan.scan_status === "Completed" ? "clear-badge" : "vulnerable-badge"}>
                                                {scan.scan_status}
                                            </span>
                                        </td>
                                        <td>
                                            <Link to={`/results/${scan.resolution_id}`} className="history-view-button">
                                                View Results
                                            </Link>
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
