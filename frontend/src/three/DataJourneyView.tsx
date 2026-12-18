import { useMemo, useRef } from "react";
import { useFrame } from "@react-three/fiber";
import { Html, RoundedBox } from "@react-three/drei";
import * as THREE from "three";

import { getLiveState } from "../store/liveStore";

export const JOURNEY_STAGE_ORIGIN: [number, number, number] = [38, 0, 0];

interface HopSpec {
  id: string;
  label: string;
  explain: string;
  x: number;
  color: string;
}

const HOPS: HopSpec[] = [
  {
    id: "S-M1",
    label: "1. Sensor Box",
    explain: "Reads flow, pressure & tank level; publishes JSON",
    x: -10,
    color: "#6D7689",
  },
  {
    id: "S-M2",
    label: "2. Gateway (MQTT)",
    explain: "Collects messages from all 27 campus sensors",
    x: -5,
    color: "#2A8F5D",
  },
  {
    id: "S-M3",
    label: "3. Brain (Detectors)",
    explain: "Checks water balance, night flow, bursts, overflows",
    x: 0,
    color: "#3D9BFF",
  },
  {
    id: "S-M4",
    label: "4. Database (SQLite)",
    explain: "Stores every reading, alert, and action",
    x: 5,
    color: "#8E6CEF",
  },
  {
    id: "S-M5",
    label: "5. Dashboard",
    explain: "Updates live 3D view, charts, and alert feed",
    x: 10,
    color: "#2F3547",
  },
];

const FORWARD_POINTS = HOPS.map((h) => new THREE.Vector3(h.x, 1.0, 0));
const COMMAND_POINTS = [
  new THREE.Vector3(0, 1.35, 0.55),
  new THREE.Vector3(-5, 1.35, 0.55),
  new THREE.Vector3(-10, 1.35, 0.55),
];

export function DataJourneyView({ active }: { active: boolean }) {
  const forwardCurve = useMemo(
    () => new THREE.CatmullRomCurve3(FORWARD_POINTS),
    []
  );
  const commandCurve = useMemo(
    () => new THREE.CatmullRomCurve3(COMMAND_POINTS),
    []
  );
  const forwardTube = useMemo(
    () => new THREE.TubeGeometry(forwardCurve, 40, 0.08, 8, false),
    [forwardCurve]
  );
  const commandTube = useMemo(
    () => new THREE.TubeGeometry(commandCurve, 24, 0.06, 8, false),
    [commandCurve]
  );

  const greenDotsRef = useRef<(THREE.Mesh | null)[]>([]);
  const greenOffsets = useRef([0, 0.33, 0.66]);
  const cmdPacketRef = useRef<THREE.Mesh>(null);
  const cmdOffsetRef = useRef(0);
  const brainSlotMatRef = useRef<THREE.MeshStandardMaterial>(null);
  const dbDiscMatRef = useRef<THREE.MeshStandardMaterial>(null);
  const tmpPos = useMemo(() => new THREE.Vector3(), []);

  useFrame((state, delta) => {
    const { frame, alerts, actions } = getLiveState();

    // Normal green telemetry packets move steadily forward
    for (let i = 0; i < 3; i++) {
      greenOffsets.current[i] = (greenOffsets.current[i] + delta * 0.28) % 1;
      const m = greenDotsRef.current[i];
      if (m) {
        forwardCurve.getPointAt(greenOffsets.current[i], tmpPos);
        m.position.copy(tmpPos);
      }
    }

    const hasActiveAlert =
      alerts.some((a) => a.status !== "resolved") ||
      frame.new_alerts.length > 0 ||
      actions.some((act) => act.action_type === "close_valve" || act.action_type === "stop_pump");

    // Red command packet travels back Brain -> Gateway -> Sensor/Valve when alert fires
    if (cmdPacketRef.current) {
      cmdPacketRef.current.visible = hasActiveAlert;
      if (hasActiveAlert) {
        cmdOffsetRef.current = (cmdOffsetRef.current + delta * 0.55) % 1;
        commandCurve.getPointAt(cmdOffsetRef.current, tmpPos);
        cmdPacketRef.current.position.copy(tmpPos);
      }
    }

    if (brainSlotMatRef.current) {
      const pulse = hasActiveAlert ? 0.5 + 0.5 * Math.sin(state.clock.elapsedTime * 8) : 0;
      brainSlotMatRef.current.color.set(hasActiveAlert ? "#E5484D" : "#67D5FF");
      brainSlotMatRef.current.emissive.set(hasActiveAlert ? "#E5484D" : "#000000");
      brainSlotMatRef.current.emissiveIntensity = pulse * 0.8;
    }

    if (dbDiscMatRef.current) {
      const pulse = 0.25 + 0.25 * Math.sin(state.clock.elapsedTime * 5);
      dbDiscMatRef.current.emissiveIntensity = pulse;
    }
  });

  return (
    <group position={JOURNEY_STAGE_ORIGIN}>
      {/* Stage floor */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.01, 0]} receiveShadow>
        <planeGeometry args={[26, 12]} />
        <meshStandardMaterial color="#EFE7D8" />
      </mesh>

      {/* Forward data path + return command path */}
      <mesh geometry={forwardTube}>
        <meshStandardMaterial color="#9BB4C8" />
      </mesh>
      <mesh geometry={commandTube}>
        <meshStandardMaterial color="#E6A5A7" />
      </mesh>

      {/* Green forward packets */}
      {[0, 1, 2].map((i) => (
        <mesh
          key={i}
          ref={(el) => {
            greenDotsRef.current[i] = el;
          }}
        >
          <sphereGeometry args={[0.24, 14, 14]} />
          <meshStandardMaterial color="#2BB3A3" emissive="#2BB3A3" emissiveIntensity={0.65} />
        </mesh>
      ))}

      {/* Red command packet (S-M6) travelling back to close the valve */}
      <mesh ref={cmdPacketRef} visible={false}>
        <sphereGeometry args={[0.28, 16, 16]} />
        <meshStandardMaterial color="#E5484D" emissive="#E5484D" emissiveIntensity={0.9} />
      </mesh>

      {/* 1. Sensor Box */}
      <RoundedBox args={[1.6, 1.1, 1.3]} radius={0.1} position={[-10, 0.65, 0]} castShadow>
        <meshStandardMaterial color="#6D7689" />
      </RoundedBox>

      {/* 2. Gateway (Raspberry Pi 4) */}
      <RoundedBox args={[1.8, 0.4, 1.4]} radius={0.06} position={[-5, 0.4, 0]} castShadow>
        <meshStandardMaterial color="#2A8F5D" />
      </RoundedBox>

      {/* 3. Brain (FastAPI + D1-D7 detector slot) */}
      <group position={[0, 0.85, 0]}>
        <RoundedBox args={[1.8, 1.5, 1.4]} radius={0.1} castShadow>
          <meshStandardMaterial color="#CFE6FA" transparent opacity={0.55} />
        </RoundedBox>
        <mesh position={[0, 0, 0]}>
          <boxGeometry args={[1.3, 0.4, 0.9]} />
          <meshStandardMaterial ref={brainSlotMatRef} color="#67D5FF" />
        </mesh>
      </group>

      {/* 4. Database (3 stacked glowing discs) */}
      <group position={[5, 0, 0]}>
        {[0.35, 0.75, 1.15].map((y, idx) => (
          <mesh key={idx} position={[0, y, 0]} castShadow>
            <cylinderGeometry args={[0.9, 0.9, 0.28, 24]} />
            <meshStandardMaterial
              ref={idx === 2 ? dbDiscMatRef : undefined}
              color="#8E6CEF"
              emissive="#8E6CEF"
              emissiveIntensity={0.25}
            />
          </mesh>
        ))}
      </group>

      {/* 5. Dashboard Monitor */}
      <group position={[10, 0.9, 0]}>
        <RoundedBox args={[2.1, 1.35, 0.18]} radius={0.06} castShadow>
          <meshStandardMaterial color="#2F3547" />
        </RoundedBox>
        <mesh position={[0, 0, 0.11]}>
          <planeGeometry args={[1.8, 1.05]} />
          <meshBasicMaterial color="#182234" />
        </mesh>
      </group>

      {/* Labels when View 3 is active */}
      {active &&
        HOPS.map((hop) => (
          <Html key={hop.id} position={[hop.x, 2.3, 0]} center distanceFactor={20}>
            <div
              style={{
                background: "rgba(255, 252, 246, 0.96)",
                color: "#2F3547",
                border: `1.5px solid ${hop.color}`,
                borderRadius: "8px",
                padding: "5px 8px",
                fontSize: "10px",
                lineHeight: 1.3,
                width: "165px",
                textAlign: "center",
                boxShadow: "0 3px 10px rgba(0,0,0,0.12)",
                pointerEvents: "none",
              }}
            >
              <div style={{ fontWeight: 700 }}>{hop.label}</div>
              <div style={{ marginTop: "2px", opacity: 0.85 }}>{hop.explain}</div>
            </div>
          </Html>
        ))}
    </group>
  );
}
