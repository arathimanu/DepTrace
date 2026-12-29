import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { scanProject } from "../services/api";

function UploadBox() {
    const [file, setFile] = useState(null);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");

    const navigate = useNavigate();

    const handleScan = async () => {
        if (!file) {
            setError("Please select a requirements.txt file.");
            return;
        }

        setLoading(true);
        setError("");

        try {
            const result = await scanProject(file);

            navigate(`/results/${result.resolution_id}`, {
                state: { scan: result },
            });
        } catch (err) {
            setError(
                err.response?.data?.detail ||
                "Unable to complete the scan. Check whether the backend is running."
            );
        } finally {
            setLoading(false);
        }
    };

    return (
        <div className="upload-box">
            <div className="upload-icon">↑</div>

            <h3>Upload Requirements File</h3>

            <p>
                Upload your Python requirements.txt file to analyse
                dependencies and identify known vulnerabilities.
            </p>

            <label className="file-select">
                Choose requirements.txt
                <input
                    type="file"
                    accept=".txt"
                    onChange={(e) => {
                        setFile(e.target.files[0]);
                        setError("");
                    }}
                />
            </label>

            {file && (
                <div className="selected-file">
                    <span>📄</span>
                    {file.name}
                </div>
            )}

            {error && <p className="error-message">{error}</p>}

            <button
                className="scan-button"
                onClick={handleScan}
                disabled={loading}
            >
                {loading ? "Analysing dependencies..." : "Start Security Scan →"}
            </button>

            {loading && (
                <p className="loading-text">
                    Resolving packages and checking OSV vulnerability data.
                    Please keep this page open.
                </p>
            )}
        </div>
    );
}

export default UploadBox;
