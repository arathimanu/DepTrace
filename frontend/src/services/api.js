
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
