
import axios from "axios";

const api = axios.create({
    baseURL: "http://127.0.0.1:8000",
});

export const scanProject = async (file) => {
    const formData = new FormData();
    formData.append("file", file);

    const response = await api.post("/scan", formData);

    return response.data;
};

export const getScanHistory = async () => {
    const response = await api.get("/scans");
    return response.data;
};

export const getDashboardSummary = async () => {
    const response = await api.get("/dashboard/summary");
    return response.data;
};

export const getSystemHealth = async () => {
    const response = await api.get("/health");
    return response.data;
};

export const getScan = async (resolutionId) => {
    const response = await api.get(`/scans/${resolutionId}`);
    return response.data;
};

export const getResolutionGraph = async (resolutionId) => {
    const response = await api.get(
        `/resolutions/${resolutionId}/graph`
    );

    return response.data;
};

export default api;

export const getDependencyImpact = async (resolutionId) => {
    const response = await api.get(
        `/resolutions/${resolutionId}/impact`
    );
    return response.data;
};

export const searchEcosystemPackages = async (query, limit = 25) => {
    const response = await api.get("/ecosystem/packages/search", {
        params: { q: query, limit },
    });
    return response.data.packages;
};

export const getEcosystemDependants = async (packageName) => {
    const response = await api.get(
        `/ecosystem/packages/${encodeURIComponent(packageName)}/dependants`
    );
    return response.data;
};

export const getEcosystemNetwork = async (packageName) => {
    const response = await api.get(
        `/ecosystem/packages/${encodeURIComponent(packageName)}/network`
    );
    return response.data;
};

export const getMostDependedOnPackages = async (limit = 20) => {
    const response = await api.get("/ecosystem/packages/popular", {
        params: { limit },
    });
    return response.data.packages;
};
