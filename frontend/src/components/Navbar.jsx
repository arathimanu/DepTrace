function Navbar() {
    return (
        <header className="navbar">
            <div>
                <span className="breadcrumb">DEPTRACE / </span>
                <span className="breadcrumb-current">DEPENDENCY INTELLIGENCE</span>
            </div>

            <div className="navbar-right">
                <span className="system-status">PYTHON · PACKAGE GRAPH</span>
            </div>
        </header>
    );
}

export default Navbar;
