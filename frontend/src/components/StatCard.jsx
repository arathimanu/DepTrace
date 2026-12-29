function StatCard({ title, value, subtitle, icon, color }) {
    return (
        <div className="stat-card">
            <div className="stat-top">
                <span className="stat-title">{title}</span>
                <div className={`stat-icon ${color}`}>{icon}</div>
            </div>

            <h2>{value}</h2>
            <p>{subtitle}</p>
        </div>
    );
}

export default StatCard;