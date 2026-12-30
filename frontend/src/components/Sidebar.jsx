import { NavLink } from "react-router-dom";

function Sidebar() {
    return (
        <aside className="sidebar">
            <div className="brand">
                <div className="brand-icon">D</div>
                <div>
                    <h2>DepTrace</h2>
                    <span>Dependency Security</span>
                </div>
            </div>

            <div className="sidebar-section">
                <p className="sidebar-label">ANALYSIS</p>

                <NavLink to="/" className="nav-link">
                    <span>01</span> Dashboard
                </NavLink>

                <NavLink to="/ecosystem" className="nav-link">
                    <span>02</span> Ecosystem Explorer
                </NavLink>

                <NavLink to="/results" className="nav-link">
                    <span>03</span> Scan Results
                </NavLink>
            </div>

            <div className="sidebar-bottom">
                PYPI · OSV · NEO4J
            </div>
        </aside>
    );
}

export default Sidebar;
