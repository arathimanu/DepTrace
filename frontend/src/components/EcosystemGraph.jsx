import { useEffect, useRef, useState } from "react";
import cytoscape from "cytoscape";

function EcosystemGraph({ graphData }) {
    const containerRef = useRef(null);
    const cyRef = useRef(null);
    const [selectedItem, setSelectedItem] = useState(null);

    useEffect(() => {
        if (!graphData || !containerRef.current) return undefined;

        const theme = getComputedStyle(containerRef.current);
        const color = (token) => theme.getPropertyValue(token).trim();

        const cy = cytoscape({
            container: containerRef.current,
            elements: [
                ...graphData.nodes.map((node) => ({
                    data: {
                        ...node,
                        label: `${node.name}\n${node.latest_version || "version unavailable"}`,
                    },
                })),
                ...graphData.edges.map((edge) => ({
                    data: {
                        ...edge,
                        source: edge.source_id,
                        target: edge.target_id,
                    },
                })),
            ],
            style: [
                {
                    selector: "node",
                    style: {
                        label: "data(label)",
                        "text-wrap": "wrap",
                        "text-max-width": "125px",
                        "text-valign": "center",
                        "text-halign": "center",
                        "font-size": "13px",
                        "font-weight": 500,
                        color: color("--ink"),
                        "background-color": color("--surface"),
                        width: 120,
                        height: 58,
                        "border-width": 2,
                        "border-color": color("--line-dark"),
                        shape: "rectangle",
                    },
                },
                {
                    selector: "node[depth = 0]",
                    style: {
                        "background-color": color("--tan"),
                        "border-color": color("--tan-dark"),
                        "border-width": 4,
                    },
                },
                {
                    selector: "node[depth = 1]",
                    style: { "background-color": color("--sage"), "border-color": color("--sage-dark") },
                },
                {
                    selector: "node[depth > 1]",
                    style: { "background-color": color("--paper-deep"), "border-color": color("--line-dark") },
                },
                {
                    selector: "node:selected",
                    style: { "border-color": color("--tan-dark"), "border-width": 4 },
                },
                {
                    selector: "edge",
                    style: {
                        width: 2,
                        "line-color": color("--graph-edge"),
                        "target-arrow-color": color("--graph-edge"),
                        "target-arrow-shape": "triangle",
                        "curve-style": "bezier",
                        "arrow-scale": 1.1,
                    },
                },
                {
                    selector: "edge:selected",
                    style: {
                        width: 4,
                        "line-color": color("--tan-dark"),
                        "target-arrow-color": color("--tan-dark"),
                    },
                },
            ],
            layout: {
                name: "breadthfirst",
                directed: false,
                roots: "node[depth = 0]",
                spacingFactor: 1.2,
                padding: 35,
                animate: false,
            },
            minZoom: 0.25,
            maxZoom: 2.5,
            wheelSensitivity: 0.2,
        });

        cy.on("tap", "node", (event) => {
            const node = event.target.data();
            setSelectedItem({ type: "package", ...node });
        });
        cy.on("tap", "edge", (event) => {
            const edge = event.target.data();
            setSelectedItem({ type: "relationship", ...edge });
        });

        cyRef.current = cy;
        return () => {
            cy.destroy();
            cyRef.current = null;
        };
    }, [graphData]);

    const fitGraph = () => cyRef.current?.fit(undefined, 35);

    return (
        <div className="dependency-graph-container">
            <div className="graph-toolbar">
                <div className="graph-legend">
                    <span><i className="legend-dot explorer-selected-dot"></i> Selected package</span>
                    <span><i className="legend-dot direct-dot"></i> Direct dependant</span>
                    <span><i className="legend-dot normal-dot"></i> Indirect dependant</span>
                </div>
                <button className="graph-fit-button" onClick={fitGraph}>Fit Graph</button>
            </div>
            {graphData.nodes.length === 0 ? (
                <p className="empty-message">No dependency relationships are available for this package.</p>
            ) : (
                <div className="ecosystem-network-layout">
                    <div className="graph-canvas ecosystem-graph-canvas" ref={containerRef}></div>
                    <aside className="network-inspector">
                        <h3>Selection</h3>
                        {!selectedItem ? (
                            <p>Select a node or relationship to inspect it.</p>
                        ) : selectedItem.type === "package" ? (
                            <>
                                <strong>{selectedItem.name}</strong>
                                <p>Latest version: {selectedItem.latest_version || "Not available"}</p>
                                <p>{selectedItem.depth === 0 ? "Selected package" : `Upstream dependant · ${selectedItem.depth} hop${selectedItem.depth === 1 ? "" : "s"}`}</p>
                            </>
                        ) : (
                            <>
                                <strong>{selectedItem.source} → {selectedItem.target}</strong>
                                <p>Relationship: depends on</p>
                                <p>Requirement: {selectedItem.requirement || "Not recorded"}</p>
                            </>
                        )}
                    </aside>
                </div>
            )}
            <p className="graph-help">Drag nodes to rearrange · Scroll to zoom · Drag the background to pan</p>
            {graphData.truncated && (
                <p className="network-limit-note">This view reached its response limit and may omit some nodes or relationships.</p>
            )}
        </div>
    );
}

export default EcosystemGraph;
