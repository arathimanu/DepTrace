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
                <p className="sidebar-label">WORKSPACE</p>

                <NavLink to="/" className="nav-link">
                    <span>▦</span> Dashboard
                </NavLink>

                <NavLink to="/ecosystem" className="nav-link">
                    <span>◎</span> Ecosystem Explorer
                </NavLink>

                <NavLink to="/results" className="nav-link">
                    <span>◈</span> Scan Results
                </NavLink>
            </div>

            <div className="sidebar-bottom">
                <div className="status-indicator"></div>
                Backend connected
            </div>
        </aside>
    );
}

export default Sidebar;
