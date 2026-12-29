function Navbar() {
    return (
        <header className="navbar">
            <div>
                <span className="breadcrumb">DepTrace / </span>
                <span className="breadcrumb-current">Security Analysis</span>
            </div>

            <div className="navbar-right">
                <span className="system-status">
                    <span className="status-dot"></span>
                    System operational
                </span>
            </div>
        </header>
    );
}

export default Navbar;