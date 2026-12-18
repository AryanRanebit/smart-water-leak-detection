import { useMemo } from "react";
import rawNetwork from "../../../backend/network.json";
import { useLiveSelector } from "../store/liveStore";
import type { NetworkConfig } from "./types";

const network = rawNetwork as NetworkConfig;

export function JsonPacketCard({ buildingId }: { buildingId: string }) {
  const building = useMemo(
    () => network.buildings.find((b) => b.id === buildingId) ?? network.buildings[1],
    [buildingId]
  );
  const sensorId = building.sensors.inlet_flow;
  const payload = useLiveSelector((s) => s.frame.sensors[sensorId]);

  return (
    <aside
      data-testid="json-packet-card"
      style={{
        position: "absolute",
        left: "16px",
        bottom: "16px",
        zIndex: 20,
        width: "340px",
        background: "rgba(31, 36, 48, 0.94)",
        color: "#EAF0F8",
        borderRadius: "10px",
        padding: "12px 14px",
        fontFamily: "ui-monospace, SFMono-Regular, Menlo, monospace",
        fontSize: "11px",
        lineHeight: 1.45,
        boxShadow: "0 6px 18px rgba(0, 0, 0, 0.24)",
      }}
    >
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          marginBottom: "6px",
          fontFamily: "system-ui, sans-serif",
          fontSize: "11px",
          fontWeight: 700,
          color: "#67D5FF",
        }}
      >
        <span>MQTT Packet · campus/water/{sensorId}</span>
        <span style={{ color: "#9BA5B8", fontWeight: 500 }}>5 s tick</span>
      </div>

      <pre style={{ margin: 0, overflowX: "auto", color: "#DCE6F2" }}>
        {JSON.stringify(payload ?? {}, null, 2)}
      </pre>

      <div
        style={{
          marginTop: "8px",
          paddingTop: "6px",
          borderTop: "1px solid rgba(255,255,255,0.12)",
          display: "flex",
          flexWrap: "wrap",
          gap: "8px",
          fontFamily: "system-ui, sans-serif",
          fontSize: "10px",
          color: "#C4CEDB",
        }}
      >
        <span><strong style={{ color: "#E5484D" }}>●</strong> 12V/5V Power</span>
        <span><strong style={{ color: "#F0B53A" }}>●</strong> Pulse/Echo Signal</span>
        <span><strong style={{ color: "#2BB3A3" }}>●</strong> Analog ADC1</span>
        <span><strong style={{ color: "#8E6CEF" }}>●</strong> I2C OLED</span>
      </div>
    </aside>
  );
}
