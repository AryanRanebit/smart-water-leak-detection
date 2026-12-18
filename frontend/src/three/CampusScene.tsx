import { type ComponentRef, useEffect, useMemo, useRef, useState } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { Html, OrbitControls } from "@react-three/drei";
import * as THREE from "three";

import rawNetwork from "../../../backend/network.json";
import { getLiveState } from "../store/liveStore";
import { HARDWARE_STAGE_ORIGIN, HardwareView } from "./HardwareView";
import { DataJourneyView, JOURNEY_STAGE_ORIGIN } from "./DataJourneyView";
import type {
  AlertItem,
  BuildingSpec,
  LiveFrame,
  NetworkConfig,
  NodeSpec,
  PipeSpec,
  PumpSpec,
  ValveSpec,
} from "./types";

const network = rawNetwork as NetworkConfig;
const UP = new THREE.Vector3(0, 1, 0);

const COLOR_NORMAL = new THREE.Color("#2BB3A3");
const COLOR_WARN = new THREE.Color("#F0B53A");
const COLOR_ALERT_A = new THREE.Color("#E5484D");
const COLOR_ALERT_B = new THREE.Color("#FF8585");
const COLOR_WATER = new THREE.Color("#3D9BFF");
const COLOR_BLACK = new THREE.Color("#000000");

const BUILDING_COLORS: Record<string, string> = {
  residential: "#E8DDD0",
  canteen: "#EAD9C7",
  academic: "#DCE3EA",
  workshop: "#DFDFDA",
};

function buildPipeCurve(waypoints: [number, number, number][]): THREE.CurvePath<THREE.Vector3> {
  const path = new THREE.CurvePath<THREE.Vector3>();
  for (let i = 0; i < waypoints.length - 1; i++) {
    const a = new THREE.Vector3(...waypoints[i]);
    const b = new THREE.Vector3(...waypoints[i + 1]);
    path.add(new THREE.LineCurve3(a, b));
  }
  return path;
}

function getPipeStatus(
  pipe: PipeSpec,
  frame: LiveFrame,
  alerts: AlertItem[],
  buildingsByInletPipe: Map<string, BuildingSpec>
): "leak" | "warn" | "normal" {
  const bld = buildingsByInletPipe.get(pipe.id);
  const matching = alerts.filter(
    (a) =>
      a.status !== "resolved" &&
      (a.location === pipe.id ||
        (bld !== undefined && (a.location === bld.id || a.location === bld.inlet_pipe)))
  );

  // Also check current frame new_alerts immediately in case store merge lags
  const frameMatch = frame.new_alerts.filter(
    (a) =>
      a.location === pipe.id ||
      (bld !== undefined && (a.location === bld.id || a.location === bld.inlet_pipe))
  );
  const allMatches = [...matching, ...frameMatch];

  if (allMatches.some((a) => a.type === "burst" || a.type === "leak")) {
    return "leak";
  }
  if (allMatches.length > 0) {
    return "warn";
  }
  if (pipe.valve_id && frame.valves[pipe.valve_id] === "CLOSED") {
    return "warn";
  }
  return "normal";
}

const CAMPUS_CAM_POS = new THREE.Vector3(0, 26, 36);
const CAMPUS_TARGET = new THREE.Vector3(0, 1, 0);
const HARDWARE_CAM_POS = new THREE.Vector3(
  HARDWARE_STAGE_ORIGIN[0] + 6.5,
  11.5,
  HARDWARE_STAGE_ORIGIN[2] + 9.5
);
const HARDWARE_TARGET = new THREE.Vector3(
  HARDWARE_STAGE_ORIGIN[0],
  0.5,
  HARDWARE_STAGE_ORIGIN[2]
);
const JOURNEY_CAM_POS = new THREE.Vector3(
  JOURNEY_STAGE_ORIGIN[0],
  11.0,
  JOURNEY_STAGE_ORIGIN[2] + 21.0
);
const JOURNEY_TARGET = new THREE.Vector3(
  JOURNEY_STAGE_ORIGIN[0],
  1.0,
  JOURNEY_STAGE_ORIGIN[2]
);

type ViewMode = "campus" | "hardware" | "journey";

function CameraController({ viewMode }: { viewMode: ViewMode }) {
  const controlsRef = useRef<ComponentRef<typeof OrbitControls>>(null);
  const keysRef = useRef<{ q: boolean; e: boolean }>({ q: false, e: false });
  const offsetRef = useRef(new THREE.Vector3());
  const transitioningRef = useRef<boolean>(false);
  const prevModeRef = useRef<ViewMode>(viewMode);
  const { camera } = useThree();

  useEffect(() => {
    if (viewMode !== prevModeRef.current) {
      prevModeRef.current = viewMode;
      transitioningRef.current = true;
    }
  }, [viewMode]);

  useEffect(() => {
    const onKeyDown = (ev: KeyboardEvent) => {
      if (ev.key === "q" || ev.key === "Q") keysRef.current.q = true;
      if (ev.key === "e" || ev.key === "E") keysRef.current.e = true;
    };
    const onKeyUp = (ev: KeyboardEvent) => {
      if (ev.key === "q" || ev.key === "Q") keysRef.current.q = false;
      if (ev.key === "e" || ev.key === "E") keysRef.current.e = false;
    };
    window.addEventListener("keydown", onKeyDown);
    window.addEventListener("keyup", onKeyUp);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("keyup", onKeyUp);
    };
  }, []);

  useFrame((_, delta) => {
    const controls = controlsRef.current;
    if (!controls) return;

    if (transitioningRef.current) {
      const destPos =
        viewMode === "hardware"
          ? HARDWARE_CAM_POS
          : viewMode === "journey"
            ? JOURNEY_CAM_POS
            : CAMPUS_CAM_POS;
      const destTarget =
        viewMode === "hardware"
          ? HARDWARE_TARGET
          : viewMode === "journey"
            ? JOURNEY_TARGET
            : CAMPUS_TARGET;
      const destFov = viewMode === "hardware" ? 26 : viewMode === "journey" ? 38 : 45;
      const alpha = 1 - Math.exp(-5.5 * delta);

      camera.position.lerp(destPos, alpha);
      controls.target.lerp(destTarget, alpha);

      if (camera instanceof THREE.PerspectiveCamera) {
        camera.fov = THREE.MathUtils.lerp(camera.fov, destFov, alpha);
        camera.updateProjectionMatrix();
      }
      controls.update();

      if (
        camera.position.distanceTo(destPos) < 0.08 &&
        controls.target.distanceTo(destTarget) < 0.08
      ) {
        camera.position.copy(destPos);
        controls.target.copy(destTarget);
        if (camera instanceof THREE.PerspectiveCamera) {
          camera.fov = destFov;
          camera.updateProjectionMatrix();
        }
        controls.update();
        transitioningRef.current = false;
      }
      return;
    }

    const dir = (keysRef.current.q ? 1 : 0) - (keysRef.current.e ? 1 : 0);
    if (dir !== 0) {
      const angle = dir * delta * 1.4;
      offsetRef.current.copy(camera.position).sub(controls.target);
      offsetRef.current.applyAxisAngle(UP, angle);
      camera.position.copy(controls.target).add(offsetRef.current);
      controls.update();
    }
  });

  return (
    <OrbitControls
      ref={controlsRef}
      makeDefault
      enableDamping
      dampingFactor={0.08}
      minDistance={6}
      maxDistance={75}
      maxPolarAngle={Math.PI / 2 - 0.05}
      target={[0, 1, 0]}
    />
  );
}

function BuildingWithTank({
  building,
  tankNode,
  inletNode,
  onSelectSensorBox,
}: {
  building: BuildingSpec;
  tankNode: NodeSpec | undefined;
  inletNode: NodeSpec | undefined;
  onSelectSensorBox?: (buildingId: string) => void;
}) {
  const { width, height, depth } = building.dimensions;
  const tankPos = tankNode?.position ?? {
    x: building.position.x,
    y: height + 1.0,
    z: building.position.z,
  };
  const boxPos = inletNode?.position ?? {
    x: building.position.x,
    y: 0.3,
    z: building.position.z,
  };

  const tankShellHeight = 2.0;
  const maxWaterHeight = tankShellHeight - 0.16;

  const waterMeshRef = useRef<THREE.Mesh>(null);
  const waterMatRef = useRef<THREE.MeshStandardMaterial>(null);
  const currentLevelRef = useRef<number>(75);
  const [hovered, setHovered] = useState(false);

  useFrame((_, delta) => {
    const { frame, alerts } = getLiveState();
    const targetPct = Math.max(
      0,
      Math.min(100, frame.sensors[building.sensors.level]?.value ?? 75)
    );
    const alpha = 1 - Math.exp(-8 * delta);
    currentLevelRef.current = THREE.MathUtils.lerp(
      currentLevelRef.current,
      targetPct,
      alpha
    );

    const frac = Math.max(0.03, currentLevelRef.current / 100);
    if (waterMeshRef.current) {
      waterMeshRef.current.scale.y = frac;
      waterMeshRef.current.position.y = height + 0.08 + (maxWaterHeight * frac) / 2;
    }

    if (waterMatRef.current) {
      const hasOverflow =
        alerts.some(
          (a) => a.status !== "resolved" && a.type === "overflow" && a.location === building.id
        ) ||
        frame.new_alerts.some(
          (a) => a.type === "overflow" && a.location === building.id
        );
      const targetColor = hasOverflow
        ? COLOR_ALERT_A
        : currentLevelRef.current >= 95
          ? COLOR_WARN
          : COLOR_WATER;
      waterMatRef.current.color.lerp(targetColor, alpha);
    }
  });

  const liveSnapshot = hovered ? getLiveState().frame : null;
  const inletVal = liveSnapshot?.sensors[building.sensors.inlet_flow]?.value ?? 0;
  const outletVal = liveSnapshot?.sensors[building.sensors.outlet_flow]?.value ?? 0;
  const levelVal = liveSnapshot?.sensors[building.sensors.level]?.value ?? 0;
  const pressVal = liveSnapshot?.sensors[building.sensors.pressure]?.value ?? 0;
  const valveState = liveSnapshot?.valves[building.valve_id] ?? "OPEN";

  return (
    <group>
      {/* Building box */}
      <mesh
        position={[building.position.x, height / 2, building.position.z]}
        castShadow
        receiveShadow
        onPointerOver={(e) => {
          e.stopPropagation();
          setHovered(true);
        }}
        onPointerOut={(e) => {
          e.stopPropagation();
          setHovered(false);
        }}
      >
        <boxGeometry args={[width, height, depth]} />
        <meshStandardMaterial color={BUILDING_COLORS[building.type] ?? "#E5DED2"} />
      </mesh>

      {/* Rooftop tank cylinder shell */}
      <mesh position={[tankPos.x, height + tankShellHeight / 2, tankPos.z]} castShadow>
        <cylinderGeometry args={[1.15, 1.15, tankShellHeight, 24]} />
        <meshStandardMaterial color="#CFD6DF" transparent opacity={0.42} />
      </mesh>

      {/* Animated tank water level */}
      <mesh
        ref={waterMeshRef}
        position={[tankPos.x, height + 0.08 + maxWaterHeight / 2, tankPos.z]}
      >
        <cylinderGeometry args={[1.05, 1.05, maxWaterHeight, 24]} />
        <meshStandardMaterial ref={waterMatRef} color="#3D9BFF" />
      </mesh>

      {/* Clickable sensor box H7 on the building inlet pipe */}
      <mesh
        position={[boxPos.x + 0.9, 0.55, boxPos.z]}
        castShadow
        onClick={(e) => {
          e.stopPropagation();
          onSelectSensorBox?.(building.id);
        }}
        onPointerOver={(e) => {
          e.stopPropagation();
          document.body.style.cursor = "pointer";
          setHovered(true);
        }}
        onPointerOut={(e) => {
          e.stopPropagation();
          document.body.style.cursor = "default";
          setHovered(false);
        }}
      >
        <boxGeometry args={[0.7, 0.6, 0.5]} />
        <meshStandardMaterial color="#6D7689" />
      </mesh>

      {/* Building title always shown; live telemetry card expands on hover */}
      <Html
        position={[building.position.x, height + tankShellHeight + 1.15, building.position.z]}
        center
        distanceFactor={32}
      >
        <div
          style={{
            background: hovered ? "rgba(25, 30, 44, 0.95)" : "rgba(47, 53, 71, 0.85)",
            color: "#F6EFE4",
            padding: hovered ? "6px 10px" : "3px 8px",
            borderRadius: "6px",
            fontSize: "11px",
            whiteSpace: "nowrap",
            pointerEvents: "none",
            boxShadow: "0 2px 8px rgba(0,0,0,0.22)",
          }}
        >
          <div style={{ fontWeight: 700 }}>{building.name}</div>
          {hovered && (
            <div style={{ marginTop: "3px", fontSize: "10px", opacity: 0.92 }}>
              In: {inletVal.toFixed(1)} L/m · Out: {outletVal.toFixed(1)} L/m · Tank: {levelVal.toFixed(1)}% · {pressVal.toFixed(2)} bar · {building.valve_id}: {valveState}
            </div>
          )}
        </div>
      </Html>
    </group>
  );
}

const FLOW_DOT_COUNT = 8;
const SPRAY_PARTICLE_COUNT = 24;

function AnimatedPipe({
  pipe,
  buildingsByInletPipe,
}: {
  pipe: PipeSpec;
  buildingsByInletPipe: Map<string, BuildingSpec>;
}) {
  const curve = useMemo(() => buildPipeCurve(pipe.waypoints), [pipe.waypoints]);
  const radius = pipe.level === "trunk" ? 0.22 : pipe.level === "zone" ? 0.16 : 0.12;
  const tubeGeo = useMemo(
    () => new THREE.TubeGeometry(curve, 36, radius, 8, false),
    [curve, radius]
  );

  const midpoint = useMemo(() => curve.getPointAt(0.5), [curve]);

  const matRef = useRef<THREE.MeshStandardMaterial>(null);
  const dotRefs = useRef<(THREE.Mesh | null)[]>([]);
  const dotOffsetsRef = useRef<number[]>(
    Array.from({ length: FLOW_DOT_COUNT }, (_, idx) => idx / FLOW_DOT_COUNT)
  );
  const smoothSpeedRef = useRef<number>(0);

  const sprayRef = useRef<THREE.Points>(null);
  const sprayPositions = useMemo(
    () => new Float32Array(SPRAY_PARTICLE_COUNT * 3),
    []
  );
  const spraySeeds = useMemo(
    () =>
      Array.from({ length: SPRAY_PARTICLE_COUNT }, (_, i) => ({
        angle: (i / SPRAY_PARTICLE_COUNT) * Math.PI * 2,
        speed: 1.4 + (i % 5) * 0.35,
        phase: (i * 0.17) % 1,
      })),
    []
  );

  const tmpPos = useMemo(() => new THREE.Vector3(), []);

  useFrame((state, delta) => {
    const { frame, alerts } = getLiveState();
    const status = getPipeStatus(pipe, frame, alerts, buildingsByInletPipe);

    // 1. Update pipe colour (green normal, amber warn, pulsing red leak/burst)
    if (matRef.current) {
      if (status === "leak") {
        const pulse = 0.5 + 0.5 * Math.sin(state.clock.elapsedTime * 8.0);
        matRef.current.color.copy(COLOR_ALERT_A).lerp(COLOR_ALERT_B, pulse);
        matRef.current.emissive.copy(COLOR_ALERT_A);
        matRef.current.emissiveIntensity = 0.35 + 0.35 * pulse;
      } else {
        const target = status === "warn" ? COLOR_WARN : COLOR_NORMAL;
        matRef.current.color.lerp(target, 1 - Math.exp(-8 * delta));
        matRef.current.emissive.copy(COLOR_BLACK);
        matRef.current.emissiveIntensity = 0;
      }
    }

    // 2. Interpolate flow speed & advance glowing flow dots along pipe curve
    const sensorId = pipe.upstream_sensor;
    const rawFlow = sensorId ? (frame.sensors[sensorId]?.value ?? 0) : 0;
    const targetSpeed = Math.min(0.65, Math.max(0, rawFlow / 120));
    smoothSpeedRef.current = THREE.MathUtils.lerp(
      smoothSpeedRef.current,
      targetSpeed,
      1 - Math.exp(-6 * delta)
    );

    const visible = smoothSpeedRef.current > 0.005;
    for (let i = 0; i < FLOW_DOT_COUNT; i++) {
      dotOffsetsRef.current[i] = (dotOffsetsRef.current[i] + smoothSpeedRef.current * delta) % 1;
      const mesh = dotRefs.current[i];
      if (!mesh) continue;
      mesh.visible = visible;
      if (visible) {
        curve.getPointAt(dotOffsetsRef.current[i], tmpPos);
        mesh.position.copy(tmpPos);
      }
    }

    // 3. Water spray particle effect at leak/burst location
    if (sprayRef.current) {
      const showSpray = status === "leak";
      sprayRef.current.visible = showSpray;
      if (showSpray) {
        const posAttr = sprayRef.current.geometry.getAttribute(
          "position"
        ) as THREE.BufferAttribute;
        const tBase = state.clock.elapsedTime * 1.8;
        for (let i = 0; i < SPRAY_PARTICLE_COUNT; i++) {
          const seed = spraySeeds[i];
          const life = (tBase + seed.phase) % 1;
          const r = life * seed.speed * 1.1;
          const y = life * 2.4 - 1.8 * life * life;
          posAttr.setXYZ(
            i,
            midpoint.x + Math.cos(seed.angle) * r,
            midpoint.y + Math.max(0, y),
            midpoint.z + Math.sin(seed.angle) * r
          );
        }
        posAttr.needsUpdate = true;
      }
    }
  });

  return (
    <group>
      <mesh geometry={tubeGeo} receiveShadow>
        <meshStandardMaterial ref={matRef} color="#2BB3A3" />
      </mesh>

      {Array.from({ length: FLOW_DOT_COUNT }, (_, i) => (
        <mesh
          key={i}
          ref={(el) => {
            dotRefs.current[i] = el;
          }}
        >
          <sphereGeometry args={[radius * 1.25, 10, 10]} />
          <meshStandardMaterial color="#EAF6FF" emissive="#3D9BFF" emissiveIntensity={0.6} />
        </mesh>
      ))}

      <points ref={sprayRef} visible={false}>
        <bufferGeometry>
          <bufferAttribute
            attach="attributes-position"
            args={[sprayPositions, 3]}
          />
        </bufferGeometry>
        <pointsMaterial color="#67B8FF" size={0.28} transparent opacity={0.9} />
      </points>
    </group>
  );
}

function AnimatedValve({ valve }: { valve: ValveSpec }) {
  const handleRef = useRef<THREE.Mesh>(null);
  const matRef = useRef<THREE.MeshStandardMaterial>(null);
  const [labelState, setLabelState] = useState<"OPEN" | "CLOSED">(valve.default_state);
  const prevStateRef = useRef<"OPEN" | "CLOSED">(valve.default_state);

  useFrame((_, delta) => {
    const { frame } = getLiveState();
    const state = frame.valves[valve.id] ?? valve.default_state;
    if (state !== prevStateRef.current) {
      prevStateRef.current = state;
      setLabelState(state);
    }

    const targetAngle = state === "CLOSED" ? Math.PI / 2 : 0;
    const alpha = 1 - Math.exp(-10 * delta);

    if (handleRef.current) {
      handleRef.current.rotation.y = THREE.MathUtils.lerp(
        handleRef.current.rotation.y,
        targetAngle,
        alpha
      );
    }
    if (matRef.current) {
      matRef.current.color.lerp(
        state === "CLOSED" ? COLOR_ALERT_A : COLOR_NORMAL,
        alpha
      );
    }
  });

  const isClosed = labelState === "CLOSED";

  return (
    <group position={[valve.position.x, valve.position.y, valve.position.z]}>
      <mesh ref={handleRef} castShadow>
        <boxGeometry args={[1.05, 0.45, 0.36]} />
        <meshStandardMaterial ref={matRef} color={isClosed ? "#E5484D" : "#2BB3A3"} />
      </mesh>
      <Html position={[0, 1.0, 0]} center distanceFactor={36}>
        <div
          style={{
            background: isClosed ? "#E5484D" : "#2F3547",
            color: "#FFFFFF",
            padding: "2px 6px",
            borderRadius: "4px",
            fontSize: "10px",
            fontWeight: 600,
            whiteSpace: "nowrap",
            pointerEvents: "none",
          }}
        >
          {valve.id} {labelState}
        </div>
      </Html>
    </group>
  );
}

function AnimatedPump({ pump }: { pump: PumpSpec }) {
  const rotorRef = useRef<THREE.Mesh>(null);
  const matRef = useRef<THREE.MeshStandardMaterial>(null);
  const [pumpState, setPumpState] = useState<"ON" | "OFF">(pump.default_state);
  const prevStateRef = useRef<"ON" | "OFF">(pump.default_state);

  useFrame((_, delta) => {
    const { frame } = getLiveState();
    if (frame.pump !== prevStateRef.current) {
      prevStateRef.current = frame.pump;
      setPumpState(frame.pump);
    }

    if (rotorRef.current && frame.pump === "ON") {
      rotorRef.current.rotation.y += delta * 4.5;
    }
    if (matRef.current) {
      matRef.current.color.lerp(
        frame.pump === "ON" ? COLOR_NORMAL : new THREE.Color("#2F3547"),
        1 - Math.exp(-8 * delta)
      );
    }
  });

  return (
    <group position={[pump.position.x, pump.position.y, pump.position.z]}>
      <mesh ref={rotorRef} castShadow>
        <cylinderGeometry args={[0.85, 0.85, 1.2, 8]} />
        <meshStandardMaterial ref={matRef} color="#2BB3A3" />
      </mesh>
      <Html position={[0, 1.45, 0]} center distanceFactor={34}>
        <div
          style={{
            background: pumpState === "ON" ? "#2BB3A3" : "#2F3547",
            color: "#FFFFFF",
            padding: "2px 7px",
            borderRadius: "4px",
            fontSize: "10px",
            fontWeight: 700,
            whiteSpace: "nowrap",
            pointerEvents: "none",
          }}
        >
          Pump {pump.id}: {pumpState}
        </div>
      </Html>
    </group>
  );
}

function DevFpsCounter() {
  const badgeRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let frameCount = 0;
    let lastTime = performance.now();
    let rafId = 0;

    const tick = (now: number) => {
      frameCount += 1;
      const elapsed = now - lastTime;
      if (elapsed >= 500) {
        const fps = Math.round((frameCount * 1000) / elapsed);
        if (badgeRef.current) {
          badgeRef.current.textContent = `${fps} fps`;
        }
        frameCount = 0;
        lastTime = now;
      }
      rafId = requestAnimationFrame(tick);
    };

    rafId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafId);
  }, []);

  return (
    <div
      ref={badgeRef}
      data-testid="dev-fps-counter"
      style={{
        position: "absolute",
        right: "16px",
        bottom: "16px",
        zIndex: 20,
        background: "rgba(47, 53, 71, 0.86)",
        color: "#F6EFE4",
        padding: "4px 10px",
        borderRadius: "6px",
        fontSize: "12px",
        fontWeight: 600,
        fontVariantNumeric: "tabular-nums",
      }}
    >
      -- fps
    </div>
  );
}

export function CampusScene({
  viewMode = "campus",
  selectedBuildingId = "BLD-2",
  onSelectSensorBox,
}: {
  viewMode?: ViewMode;
  selectedBuildingId?: string;
  onSelectSensorBox?: (buildingId: string) => void;
}) {
  const nodesById = useMemo(
    () => new Map(network.nodes.map((n) => [n.id, n])),
    []
  );
  const buildingsByInletPipe = useMemo(
    () => new Map(network.buildings.map((b) => [b.inlet_pipe, b])),
    []
  );

  return (
    <div
      style={{
        position: "relative",
        width: "100%",
        height: "100%",
        background: "#F6EFE4",
      }}
    >
      <Canvas shadows camera={{ position: [0, 26, 36], fov: 45 }} dpr={[1, 2]}>
        <color attach="background" args={["#F6EFE4"]} />
        <ambientLight intensity={0.75} />
        <directionalLight
          position={[18, 32, 20]}
          intensity={1.1}
          castShadow
          shadow-mapSize-width={1024}
          shadow-mapSize-height={1024}
        />

        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0, 0]} receiveShadow>
          <planeGeometry args={[80, 60]} />
          <meshStandardMaterial color="#EDE4D5" />
        </mesh>

        {network.pipes.map((pipe) => (
          <AnimatedPipe
            key={pipe.id}
            pipe={pipe}
            buildingsByInletPipe={buildingsByInletPipe}
          />
        ))}

        {network.buildings.map((bld) => (
          <BuildingWithTank
            key={bld.id}
            building={bld}
            tankNode={nodesById.get(bld.tank_node)}
            inletNode={nodesById.get(bld.inlet_node)}
            onSelectSensorBox={onSelectSensorBox}
          />
        ))}

        <AnimatedPump pump={network.pump} />

        {network.valves.map((valve) => (
          <AnimatedValve key={valve.id} valve={valve} />
        ))}

        <HardwareView
          buildingId={selectedBuildingId}
          active={viewMode === "hardware"}
        />

        <DataJourneyView active={viewMode === "journey"} />

        <CameraController viewMode={viewMode} />
      </Canvas>

      {import.meta.env.DEV && <DevFpsCounter />}
    </div>
  );
}
