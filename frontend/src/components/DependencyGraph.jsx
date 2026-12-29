
import { useEffect, useRef, useState } from "react";
import cytoscape from "cytoscape";
import { getResolutionGraph } from "../services/api";

function DependencyGraph({ resolutionId, vulnerablePackages = [] }) {
    const containerRef = useRef(null);
    const cyRef = useRef(null);

    const [graphData, setGraphData] = useState(null);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState("");

    useEffect(() => {
        let cancelled = false;

        async function fetchGraph() {
            try {
                setLoading(true);
                setError("");

                const data = await getResolutionGraph(resolutionId);

                if (!cancelled) {
                    setGraphData(data);
                }
            } catch (err) {
                if (!cancelled) {
                    setError(
                        err.response?.data?.detail ||
                        "Unable to load dependency graph."
                    );
                }
            } finally {
                if (!cancelled) {
                    setLoading(false);
                }
            }
        }

        fetchGraph();

        return () => {
            cancelled = true;
        };
    }, [resolutionId]);

    useEffect(() => {
        if (!graphData || !containerRef.current) return;

        const vulnerableNames = new Set(
            vulnerablePackages
                .filter((pkg) => pkg.vulnerability_count > 0)
                .map((pkg) => pkg.name)
        );

        const nodes = graphData.nodes.map((pkg) => ({
            data: {
                id: pkg.id,
                label: `${pkg.name}\n${pkg.version}`,
                name: pkg.name,
                version: pkg.version,
                direct: pkg.direct,
                vulnerable: vulnerableNames.has(pkg.name)
            }
        }));

        const edges = graphData.edges.map((edge, index) => ({
            data: {
                id: `edge-${index}`,
                source: edge.source,
                target: edge.target,
                requirement: edge.requirement
            }
        }));

        const cy = cytoscape({
            container: containerRef.current,
            elements: [...nodes, ...edges],

            style: [
                {
                    selector: "node",
                    style: {
                        "label": "data(label)",
                        "text-wrap": "wrap",
                        "text-max-width": "120px",
                        "text-valign": "center",
                        "text-halign": "center",
                        "font-size": "11px",
                        "font-weight": "bold",
                        "color": "#ffffff",
                        "background-color": "#2563eb",
                        "width": 125,
                        "height": 65,
                        "border-width": 2,
                        "border-color": "#60a5fa",
                        "shape": "round-rectangle"
                    }
                },
                {
                    selector: 'node[direct = true]',
                    style: {
                        "background-color": "#1d4ed8",
                        "border-color": "#93c5fd"
                    }
                },
                {
                    selector: 'node[vulnerable = true]',
                    style: {
                        "background-color": "#991b1b",
                        "border-color": "#fb7185",
                        "border-width": 4
                    }
                },
                {
                    selector: "edge",
                    style: {
                        "width": 2,
                        "line-color": "#64748b",
                        "target-arrow-color": "#94a3b8",
                        "target-arrow-shape": "triangle",
                        "curve-style": "bezier",
                        "arrow-scale": 1.2
                    }
                },
                {
                    selector: "edge:selected",
                    style: {
                        "line-color": "#60a5fa",
                        "target-arrow-color": "#60a5fa",
                        "width": 4
                    }
                }
            ],

            layout: {
                name: "breadthfirst",
                directed: true,
                padding: 50,
                spacingFactor: 1.4,
                animate: true
            },

            minZoom: 0.3,
            maxZoom: 2.5,
            wheelSensitivity: 0.2
        });

        cyRef.current = cy;

        return () => {
            cy.destroy();
            cyRef.current = null;
        };
    }, [graphData, vulnerablePackages]);

    const fitGraph = () => {
        cyRef.current?.fit(undefined, 40);
    };

    if (loading) {
        return <div className="graph-message">Loading dependency graph...</div>;
    }

    if (error) {
        return <div className="graph-message error-message">{error}</div>;
    }

    return (
        <div className="dependency-graph-container">
            <div className="graph-toolbar">
                <div className="graph-legend">
                    <span><i className="legend-dot direct-dot"></i> Direct</span>
                    <span><i className="legend-dot normal-dot"></i> Transitive</span>
                    <span><i className="legend-dot vulnerable-dot"></i> Vulnerable</span>
                </div>

                <button className="graph-fit-button" onClick={fitGraph}>
                    Fit Graph
                </button>
            </div>

            <div className="graph-canvas" ref={containerRef}></div>

            <p className="graph-help">
                Drag nodes to rearrange · Scroll to zoom · Drag the background to pan
            </p>
        </div>
    );
}

export default DependencyGraph;
