import { useEffect, useMemo, useRef, useState } from "react";
import { useFrame } from "@react-three/fiber";
import { Html, RoundedBox } from "@react-three/drei";
import * as THREE from "three";

import rawNetwork from "../../../backend/network.json";
import { getLiveState } from "../store/liveStore";
import type { BuildingSpec, NetworkConfig } from "./types";

const network = rawNetwork as NetworkConfig;

export const HARDWARE_STAGE_ORIGIN: [number, number, number] = [0, 0, 48];

interface CalloutInfo {
  id: string;
  title: string;
  subtitle: string;
  gpio: string;
  dotColor: string;
  pos: [number, number, number];
}

const CALLOUTS: CalloutInfo[] = [
  {
    id: "H1",
    title: "ESP32 Brain",
    subtitle: "Reads the sensors and sends data over Wi-Fi",
    gpio: "GPIO 2 (LED)",
    dotColor: "#F0B53A",
    pos: [-1.8, 1.55, -0.5],
  },
  {
    id: "H2",
    title: "Flow Sensor (YF-B5)",
    subtitle: "Small wheel spins with water; turns send pulses",
    gpio: "GPIO 27",
    dotColor: "#F0B53A",
    pos: [-2.8, 1.35, 2.3],
  },
  {
    id: "H4",
    title: "Pressure Sensor",
    subtitle: "A sudden pressure drop means a pipe burst",
    gpio: "GPIO 34 (ADC1)",
    dotColor: "#2BB3A3",
    pos: [-0.3, 1.45, 2.4],
  },
  {
    id: "H3",
    title: "Level Sensor (Ultrasonic)",
    subtitle: "Times a sound echo to measure tank fullness",
    gpio: "GPIO 5 / 18",
    dotColor: "#F0B53A",
    pos: [2.8, 1.5, -1.6],
  },
  {
    id: "H5",
    title: "Relay Switch",
    subtitle: "A switch the ESP32 uses to power the valve",
    gpio: "GPIO 26",
    dotColor: "#E5484D",
    pos: [1.3, 1.45, 0.2],
  },
  {
    id: "H6",
    title: "Electric Valve (12 V)",
    subtitle: "An electric tap the system closes automatically",
    gpio: "12 V Solenoid",
    dotColor: "#E5484D",
    pos: [2.5, 1.45, 2.3],
  },
  {
    id: "H8",
    title: "Live Screen (OLED)",
    subtitle: "Shows live flow, pressure, and tank % on site",
    gpio: "GPIO 21 / 22 (I2C)",
    dotColor: "#8E6CEF",
    pos: [-0.1, 1.45, -1.9],
  },
];

interface WireSpec {
  id: string;
  color: string;
  points: [number, number, number][];
  speed: number;
}

const WIRES: WireSpec[] = [
  // YF-B5 yellow pulse wire -> ESP32 GPIO 27
  {
    id: "w-flow",
    color: "#F0B53A",
    points: [
      [-2.8, 0.55, 2.0],
      [-2.5, 0.75, 0.9],
      [-2.1, 0.65, -0.2],
    ],
    speed: 0.9,
  },
  // Pressure transducer analog teal -> ESP32 GPIO 34
  {
    id: "w-press",
    color: "#2BB3A3",
    points: [
      [-0.3, 0.55, 2.0],
      [-0.7, 0.72, 0.8],
      [-1.5, 0.65, -0.2],
    ],
    speed: 0.65,
  },
  // JSN-SR04T ultrasonic signal yellow -> ESP32 GPIO 5/18
  {
    id: "w-ultra",
    color: "#F0B53A",
    points: [
      [2.6, 0.65, -1.6],
      [0.6, 0.85, -1.1],
      [-1.2, 0.65, -0.6],
    ],
    speed: 0.7,
  },
  // OLED I2C purple -> ESP32 GPIO 21/22
  {
    id: "w-oled",
    color: "#8E6CEF",
    points: [
      [-1.3, 0.65, -0.9],
      [-0.7, 0.8, -1.4],
      [-0.1, 0.65, -1.75],
    ],
    speed: 0.85,
  },
  // Relay signal red -> ESP32 GPIO 26
  {
    id: "w-relay",
    color: "#E5484D",
    points: [
      [-1.0, 0.65, -0.2],
      [0.1, 0.8, 0.1],
      [1.1, 0.65, 0.1],
    ],
    speed: 0.55,
  },
  // Relay -> 12 V Solenoid valve power red
  {
    id: "w-valve-pwr",
    color: "#E5484D",
    points: [
      [1.6, 0.6, 0.45],
      [2.1, 0.75, 1.3],
      [2.4, 0.65, 1.95],
    ],
    speed: 0.55,
  },
  // Ground bus dark
  {
    id: "w-gnd",
    color: "#2F3547",
    points: [
      [-2.1, 0.52, -0.8],
      [0.0, 0.52, -0.8],
      [1.4, 0.52, -0.2],
    ],
    speed: 0.35,
  },
];

function createEsp32Texture(): THREE.CanvasTexture {
  const canvas = document.createElement("canvas");
  canvas.width = 256;
  canvas.height = 128;
  const ctx = canvas.getContext("2d");
  if (ctx) {
    ctx.fillStyle = "#1B202C";
    ctx.fillRect(0, 0, 256, 128);
    ctx.strokeStyle = "#485268";
    ctx.lineWidth = 3;
    ctx.strokeRect(4, 4, 248, 120);

    // Silver Wi-Fi shield
    ctx.fillStyle = "#C7CFD9";
    ctx.fillRect(14, 18, 76, 92);
    ctx.fillStyle = "#2F3547";
    ctx.font = "bold 13px monospace";
    ctx.fillText("ESP32", 26, 56);
    ctx.font = "10px monospace";
    ctx.fillText("WROOM-32", 22, 74);

    // Silkscreen text
    ctx.fillStyle = "#E8E2D5";
    ctx.font = "bold 12px monospace";
    ctx.fillText("DEVKIT V1", 112, 50);
    ctx.font = "10px monospace";
    ctx.fillStyle = "#9BA5B8";
    ctx.fillText("3V3  GPIO27  GPIO34", 104, 74);
    ctx.fillText("GND  GPIO26  I2C", 104, 92);
  }
  const tex = new THREE.CanvasTexture(canvas);
  tex.needsUpdate = true;
  return tex;
}

function drawOledCanvas(
  ctx: CanvasRenderingContext2D,
  sensorId: string,
  flow: number,
  pressure: number,
  level: number,
  valve: string
) {
  ctx.fillStyle = "#0B1220";
  ctx.fillRect(0, 0, 256, 128);
  ctx.strokeStyle = "#3D9BFF";
  ctx.lineWidth = 3;
  ctx.strokeRect(4, 4, 248, 120);

  ctx.fillStyle = "#67D5FF";
  ctx.font = "bold 20px monospace";
  ctx.fillText(`${sensorId}  ${flow.toFixed(1)} L/m`, 16, 40);

  ctx.fillStyle = "#F6EFE4";
  ctx.font = "18px monospace";
  ctx.fillText(`${pressure.toFixed(2)} bar · ${level.toFixed(0)}%`, 16, 74);

  ctx.fillStyle = valve === "CLOSED" ? "#FF6B6B" : "#4BE3AC";
  ctx.font = "bold 16px monospace";
  ctx.fillText(`VALVE: ${valve}`, 16, 108);
}

function AnimatedWire({ wire }: { wire: WireSpec }) {
  const curve = useMemo(
    () => new THREE.CatmullRomCurve3(wire.points.map((p) => new THREE.Vector3(...p))),
    [wire.points]
  );
  const tubeGeo = useMemo(() => new THREE.TubeGeometry(curve, 24, 0.035, 8, false), [curve]);
  const pulseRef = useRef<THREE.Mesh>(null);
  const offsetRef = useRef(0);
  const tmpPos = useMemo(() => new THREE.Vector3(), []);

  useFrame((_, delta) => {
    offsetRef.current = (offsetRef.current + wire.speed * delta) % 1;
    if (pulseRef.current) {
      curve.getPointAt(offsetRef.current, tmpPos);
      pulseRef.current.position.copy(tmpPos);
    }
  });

  return (
    <group>
      <mesh geometry={tubeGeo}>
        <meshStandardMaterial color={wire.color} />
      </mesh>
      <mesh ref={pulseRef}>
        <sphereGeometry args={[0.075, 10, 10]} />
        <meshStandardMaterial
          color="#FFFFFF"
          emissive={wire.color}
          emissiveIntensity={0.9}
        />
      </mesh>
    </group>
  );
}

export function HardwareView({
  buildingId,
  active,
}: {
  buildingId: string;
  active: boolean;
}) {
  const building: BuildingSpec = useMemo(
    () => network.buildings.find((b) => b.id === buildingId) ?? network.buildings[1],
    [buildingId]
  );

  const [selectedPart, setSelectedPart] = useState<string | null>(null);
  const [showAllCallouts, setShowAllCallouts] = useState<boolean>(true);

  const lidPivotRef = useRef<THREE.Group>(null);
  const turbineRef = useRef<THREE.Group>(null);
  const ledMatRef = useRef<THREE.MeshStandardMaterial>(null);
  const wifiRingRef = useRef<THREE.Mesh>(null);
  const ultraRingARef = useRef<THREE.Mesh>(null);
  const ultraRingBRef = useRef<THREE.Mesh>(null);
  const gaugeNeedleRef = useRef<THREE.Group>(null);
  const gaugeNeedleMatRef = useRef<THREE.MeshStandardMaterial>(null);
  const relayGroupRef = useRef<THREE.Group>(null);
  const relayLedMatRef = useRef<THREE.MeshStandardMaterial>(null);
  const plungerRef = useRef<THREE.Mesh>(null);
  const pipeWaterDotsRef = useRef<(THREE.Mesh | null)[]>([]);

  const prevValveRef = useRef<string>("OPEN");
  const relayJoltRef = useRef<number>(0);
  const smoothFlowRef = useRef<number>(0);
  const oledLastDrawRef = useRef<number>(0);
  const lastPacketTimeRef = useRef<string>("");
  const ledBlinkRef = useRef<number>(0);

  const esp32Texture = useMemo(() => createEsp32Texture(), []);
  const oledCanvas = useMemo(() => {
    const c = document.createElement("canvas");
    c.width = 256;
    c.height = 128;
    return c;
  }, []);
  const oledTexture = useMemo(() => new THREE.CanvasTexture(oledCanvas), [oledCanvas]);

  useEffect(() => {
    return () => {
      esp32Texture.dispose();
      oledTexture.dispose();
    };
  }, [esp32Texture, oledTexture]);

  useFrame((state, delta) => {
    const { frame } = getLiveState();
    const flow = frame.sensors[building.sensors.inlet_flow]?.value ?? 0;
    const pressure = frame.sensors[building.sensors.pressure]?.value ?? 0;
    const level = frame.sensors[building.sensors.level]?.value ?? 0;
    const valveState = frame.valves[building.valve_id] ?? "OPEN";

    // H7 IP65 Lid swings open when View 2 is active
    if (lidPivotRef.current) {
      const targetLidAngle = active ? -Math.PI * 0.78 : 0;
      lidPivotRef.current.rotation.x = THREE.MathUtils.lerp(
        lidPivotRef.current.rotation.x,
        targetLidAngle,
        1 - Math.exp(-5 * delta)
      );
    }

    // H2 YF-B5 turbine spins proportional to actual flow rate (L/min)
    smoothFlowRef.current = THREE.MathUtils.lerp(
      smoothFlowRef.current,
      flow,
      1 - Math.exp(-8 * delta)
    );
    if (turbineRef.current) {
      turbineRef.current.rotation.z -= smoothFlowRef.current * 0.25 * delta;
    }

    // Pipe water flow dots stop when valve CLOSED
    const dotSpeed = valveState === "CLOSED" ? 0 : Math.min(3.0, smoothFlowRef.current / 14);
    for (let i = 0; i < 6; i++) {
      const dot = pipeWaterDotsRef.current[i];
      if (!dot) continue;
      dot.visible = dotSpeed > 0.05;
      if (dot.visible) {
        const x = ((dot.position.x + 3.6 + dotSpeed * delta) % 7.2) - 3.6;
        dot.position.x = x;
      }
    }

    // H1 ESP32 status LED blinks & Wi-Fi ring pulses on each new frame
    if (frame.sim_time !== lastPacketTimeRef.current) {
      lastPacketTimeRef.current = frame.sim_time;
      ledBlinkRef.current = 1.0;
    }
    ledBlinkRef.current = Math.max(0, ledBlinkRef.current - delta * 3.0);
    if (ledMatRef.current) {
      ledMatRef.current.emissiveIntensity = 0.2 + ledBlinkRef.current * 1.4;
    }
    if (wifiRingRef.current) {
      const wave = (state.clock.elapsedTime * 1.2) % 1;
      const s = 0.4 + wave * 1.6;
      wifiRingRef.current.scale.set(s, s, 1);
      const mat = wifiRingRef.current.material as THREE.MeshBasicMaterial;
      mat.opacity = (1 - wave) * 0.75;
    }

    // H3 JSN-SR04T ultrasonic echo rings timed by tank level
    const echoSpeed = 0.7 + (level / 100) * 0.8;
    for (const [idx, ring] of [
      [0, ultraRingARef.current],
      [0.5, ultraRingBRef.current],
    ] as const) {
      if (!ring) continue;
      const phase = (state.clock.elapsedTime * echoSpeed + idx) % 1;
      ring.position.y = 0.65 - phase * 0.55;
      const s = 0.4 + phase * 1.1;
      ring.scale.set(s, s, 1);
      const mat = ring.material as THREE.MeshBasicMaterial;
      mat.opacity = (1 - phase) * 0.8;
    }

    // H4 Pressure gauge needle rotates with live pressure (0..4 bar), turns red < 1.6 bar
    if (gaugeNeedleRef.current) {
      const norm = Math.max(0, Math.min(1, pressure / 4.0));
      const targetRot = Math.PI * 0.7 - norm * Math.PI * 1.4;
      const jitter = pressure < 1.6 && pressure > 0 ? Math.sin(state.clock.elapsedTime * 28) * 0.06 : 0;
      gaugeNeedleRef.current.rotation.z = THREE.MathUtils.lerp(
        gaugeNeedleRef.current.rotation.z,
        targetRot + jitter,
        1 - Math.exp(-10 * delta)
      );
    }
    if (gaugeNeedleMatRef.current) {
      gaugeNeedleMatRef.current.color.set(pressure < 1.6 ? "#E5484D" : "#2F3547");
    }

    // H5 Relay jolt + LED on valve change, H6 solenoid plunger movement
    if (valveState !== prevValveRef.current) {
      prevValveRef.current = valveState;
      relayJoltRef.current = 1.0;
    }
    relayJoltRef.current = Math.max(0, relayJoltRef.current - delta * 4.5);
    if (relayGroupRef.current) {
      relayGroupRef.current.position.y = 0.5 + Math.sin(relayJoltRef.current * Math.PI) * 0.09;
    }
    if (relayLedMatRef.current) {
      relayLedMatRef.current.color.set(valveState === "CLOSED" ? "#E5484D" : "#2BB3A3");
    }
    if (plungerRef.current) {
      const targetPlungerY = valveState === "CLOSED" ? 0.45 : 0.78;
      plungerRef.current.position.y = THREE.MathUtils.lerp(
        plungerRef.current.position.y,
        targetPlungerY,
        1 - Math.exp(-10 * delta)
      );
    }

    // H8 OLED live canvas redraw throttled to ~4 Hz
    if (state.clock.elapsedTime - oledLastDrawRef.current > 0.25) {
      oledLastDrawRef.current = state.clock.elapsedTime;
      const ctx = oledCanvas.getContext("2d");
      if (ctx) {
        drawOledCanvas(
          ctx,
          building.sensors.inlet_flow,
          flow,
          pressure,
          level,
          valveState
        );
        oledTexture.needsUpdate = true;
      }
    }
  });

  return (
    <group position={HARDWARE_STAGE_ORIGIN}>
      {/* Cream worktable pad */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.01, 0]} receiveShadow>
        <planeGeometry args={[14, 10]} />
        <meshStandardMaterial color="#EFE7D8" />
      </mesh>

      {/* H7 IP65 Weather-proof Enclosure base */}
      <RoundedBox args={[6.4, 0.45, 4.4]} radius={0.12} position={[-0.2, 0.25, -0.4]} receiveShadow castShadow>
        <meshStandardMaterial color="#D5DAE2" />
      </RoundedBox>

      {/* Hinged clear IP65 lid */}
      <group ref={lidPivotRef} position={[-0.2, 0.5, -2.55]}>
        <RoundedBox args={[6.3, 0.1, 4.3]} radius={0.08} position={[0, 0.05, 2.15]}>
          <meshStandardMaterial color="#E6ECF5" transparent opacity={0.32} />
        </RoundedBox>
      </group>

      {/* H1 ESP32 DevKit V1 */}
      <group
        position={[-1.6, 0.56, -0.45]}
        onClick={(e) => {
          e.stopPropagation();
          setSelectedPart("H1");
        }}
      >
        <RoundedBox args={[1.5, 0.1, 0.85]} radius={0.03} castShadow>
          <meshStandardMaterial map={esp32Texture} />
        </RoundedBox>
        {/* USB port */}
        <mesh position={[0.72, 0.08, 0]}>
          <boxGeometry args={[0.16, 0.1, 0.28]} />
          <meshStandardMaterial color="#C8CFD8" />
        </mesh>
        {/* GPIO 2 blue LED */}
        <mesh position={[0.45, 0.09, -0.22]}>
          <sphereGeometry args={[0.05, 10, 10]} />
          <meshStandardMaterial ref={ledMatRef} color="#3D9BFF" emissive="#3D9BFF" emissiveIntensity={0.8} />
        </mesh>
        {/* Wi-Fi pulse ring */}
        <mesh ref={wifiRingRef} position={[-0.55, 0.22, 0]} rotation={[-Math.PI / 2, 0, 0]}>
          <ringGeometry args={[0.25, 0.32, 24]} />
          <meshBasicMaterial color="#3D9BFF" transparent opacity={0.6} side={THREE.DoubleSide} />
        </mesh>
      </group>

      {/* H8 0.96" OLED SSD1306 */}
      <group
        position={[-0.1, 0.58, -1.75]}
        onClick={(e) => {
          e.stopPropagation();
          setSelectedPart("H8");
        }}
      >
        <RoundedBox args={[1.35, 0.12, 0.85]} radius={0.03} castShadow>
          <meshStandardMaterial color="#1E2534" />
        </RoundedBox>
        <mesh position={[0, 0.07, 0]} rotation={[-Math.PI / 2, 0, 0]}>
          <planeGeometry args={[1.2, 0.65]} />
          <meshBasicMaterial map={oledTexture} />
        </mesh>
      </group>

      {/* H5 1-Channel Relay Module */}
      <group
        ref={relayGroupRef}
        position={[1.3, 0.5, 0.2]}
        onClick={(e) => {
          e.stopPropagation();
          setSelectedPart("H5");
        }}
      >
        <RoundedBox args={[0.95, 0.08, 0.7]} radius={0.02} castShadow>
          <meshStandardMaterial color="#244C7A" />
        </RoundedBox>
        <RoundedBox args={[0.5, 0.38, 0.44]} radius={0.04} position={[0.05, 0.22, 0]} castShadow>
          <meshStandardMaterial color="#2E75D3" />
        </RoundedBox>
        <mesh position={[-0.32, 0.09, -0.2]}>
          <sphereGeometry args={[0.055, 10, 10]} />
          <meshStandardMaterial ref={relayLedMatRef} color="#2BB3A3" />
        </mesh>
      </group>

      {/* H3 JSN-SR04T Ultrasonic Board + Waterproof Probe */}
      <group
        position={[2.5, 0.55, -1.55]}
        onClick={(e) => {
          e.stopPropagation();
          setSelectedPart("H3");
        }}
      >
        <RoundedBox args={[0.85, 0.08, 0.6]} radius={0.02} castShadow>
          <meshStandardMaterial color="#2A8F5D" />
        </RoundedBox>
        {/* Probe above miniature tank water disc */}
        <mesh position={[0.75, 0.42, 0.1]} castShadow>
          <cylinderGeometry args={[0.22, 0.22, 0.32, 18]} />
          <meshStandardMaterial color="#2F3547" />
        </mesh>
        <mesh position={[0.75, -0.35, 0.1]}>
          <cylinderGeometry args={[0.55, 0.55, 0.14, 24]} />
          <meshStandardMaterial color="#3D9BFF" transparent opacity={0.7} />
        </mesh>
        <mesh ref={ultraRingARef} position={[0.75, 0.35, 0.1]} rotation={[-Math.PI / 2, 0, 0]}>
          <ringGeometry args={[0.2, 0.26, 24]} />
          <meshBasicMaterial color="#F0B53A" transparent opacity={0.7} side={THREE.DoubleSide} />
        </mesh>
        <mesh ref={ultraRingBRef} position={[0.75, 0.35, 0.1]} rotation={[-Math.PI / 2, 0, 0]}>
          <ringGeometry args={[0.2, 0.26, 24]} />
          <meshBasicMaterial color="#F0B53A" transparent opacity={0.7} side={THREE.DoubleSide} />
        </mesh>
      </group>

      {/* Main inline pipe run in front of box */}
      <mesh position={[0, 0.52, 2.3]} rotation={[0, 0, Math.PI / 2]} castShadow>
        <cylinderGeometry args={[0.22, 0.22, 7.6, 16]} />
        <meshStandardMaterial color="#7C8798" />
      </mesh>
      {Array.from({ length: 6 }, (_, i) => (
        <mesh
          key={i}
          ref={(el) => {
            pipeWaterDotsRef.current[i] = el;
          }}
          position={[-3.2 + i * 1.2, 0.52, 2.3]}
        >
          <sphereGeometry args={[0.12, 10, 10]} />
          <meshStandardMaterial color="#3D9BFF" emissive="#3D9BFF" emissiveIntensity={0.5} />
        </mesh>
      ))}

      {/* H2 YF-B5 Flow Sensor with clear turbine window */}
      <group
        position={[-2.6, 0.52, 2.3]}
        onClick={(e) => {
          e.stopPropagation();
          setSelectedPart("H2");
        }}
      >
        <RoundedBox args={[1.1, 0.72, 0.72]} radius={0.08} castShadow>
          <meshStandardMaterial color="#252933" />
        </RoundedBox>
        <mesh position={[0, 0.18, 0.35]}>
          <cylinderGeometry args={[0.28, 0.28, 0.08, 20]} />
          <meshStandardMaterial color="#CFE8FF" transparent opacity={0.45} />
        </mesh>
        <group ref={turbineRef} position={[0, 0.12, 0.39]}>
          <mesh>
            <boxGeometry args={[0.42, 0.08, 0.05]} />
            <meshStandardMaterial color="#F0B53A" />
          </mesh>
          <mesh rotation={[0, 0, Math.PI / 2]}>
            <boxGeometry args={[0.42, 0.08, 0.05]} />
            <meshStandardMaterial color="#F0B53A" />
          </mesh>
        </group>
      </group>

      {/* H4 Pressure Transducer + Analog Dial Gauge */}
      <group
        position={[-0.3, 0.52, 2.3]}
        onClick={(e) => {
          e.stopPropagation();
          setSelectedPart("H4");
        }}
      >
        <mesh position={[0, 0.36, 0]} castShadow>
          <cylinderGeometry args={[0.16, 0.18, 0.45, 16]} />
          <meshStandardMaterial color="#C89D3C" />
        </mesh>
        {/* Dial gauge face */}
        <mesh position={[0, 0.85, 0]}>
          <cylinderGeometry args={[0.38, 0.38, 0.12, 24]} />
          <meshStandardMaterial color="#FFFFFF" />
        </mesh>
        <group ref={gaugeNeedleRef} position={[0, 0.92, 0]} rotation={[-Math.PI / 2, 0, 0]}>
          <mesh position={[0, 0.12, 0]}>
            <boxGeometry args={[0.04, 0.26, 0.02]} />
            <meshStandardMaterial ref={gaugeNeedleMatRef} color="#2F3547" />
          </mesh>
        </group>
      </group>

      {/* H6 12 V Solenoid Valve */}
      <group
        position={[2.4, 0.52, 2.3]}
        onClick={(e) => {
          e.stopPropagation();
          setSelectedPart("H6");
        }}
      >
        <RoundedBox args={[0.95, 0.6, 0.6]} radius={0.06} castShadow>
          <meshStandardMaterial color="#C89D3C" />
        </RoundedBox>
        <RoundedBox args={[0.56, 0.52, 0.56]} radius={0.05} position={[0, 0.52, 0]} castShadow>
          <meshStandardMaterial color="#232732" />
        </RoundedBox>
        <mesh ref={plungerRef} position={[0, 0.78, 0]}>
          <cylinderGeometry args={[0.1, 0.1, 0.32, 14]} />
          <meshStandardMaterial color="#E5484D" />
        </mesh>
      </group>

      {/* H9 Colour-coded Jumper Wires */}
      {WIRES.map((w) => (
        <AnimatedWire key={w.id} wire={w} />
      ))}

      {/* Plain-English Callouts (shown only when View 2 is active) */}
      {active && (
        <>
          <Html position={[-3.1, 2.3, -2.5]}>
            <button
              type="button"
              onClick={() => setShowAllCallouts((v) => !v)}
              style={{
                background: "#2F3547",
                color: "#F6EFE4",
                border: "none",
                borderRadius: "6px",
                padding: "4px 10px",
                fontSize: "11px",
                cursor: "pointer",
                whiteSpace: "nowrap",
              }}
            >
              {showAllCallouts ? "Hide Callouts" : "Show All Callouts"} · {building.name}
            </button>
          </Html>

          {CALLOUTS.filter((c) => showAllCallouts || selectedPart === c.id).map((c) => (
            <Html key={c.id} position={c.pos} center distanceFactor={14}>
              <div
                onClick={() => setSelectedPart((cur) => (cur === c.id ? null : c.id))}
                style={{
                  background: selectedPart === c.id ? "#2F3547" : "rgba(255, 252, 246, 0.96)",
                  color: selectedPart === c.id ? "#F6EFE4" : "#2F3547",
                  border: `1.5px solid ${c.dotColor}`,
                  borderRadius: "8px",
                  padding: "5px 8px",
                  fontSize: "10px",
                  lineHeight: 1.25,
                  width: "178px",
                  boxShadow: "0 3px 10px rgba(0,0,0,0.14)",
                  cursor: "pointer",
                }}
              >
                <div style={{ display: "flex", alignItems: "center", gap: "5px", fontWeight: 700 }}>
                  <span
                    style={{
                      width: "7px",
                      height: "7px",
                      borderRadius: "50%",
                      background: c.dotColor,
                      display: "inline-block",
                      flexShrink: 0,
                    }}
                  />
                  <span>{c.title}</span>
                  <span style={{ opacity: 0.65, fontSize: "9px", marginLeft: "auto" }}>{c.gpio}</span>
                </div>
                <div style={{ marginTop: "2px", opacity: 0.9 }}>{c.subtitle}</div>
              </div>
            </Html>
          ))}
        </>
      )}
    </group>
  );
}
