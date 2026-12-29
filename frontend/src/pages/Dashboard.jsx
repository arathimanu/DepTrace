import StatCard from "../components/StatCard";
import UploadBox from "../components/UploadBox";

function Dashboard() {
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