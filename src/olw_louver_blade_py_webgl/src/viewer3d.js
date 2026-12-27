import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

let renderer;
let scene;
let camera;
let controls;
let resizeObserver;
let animationFrame;

const modelGroups = [];

function makePrism(profileYZ, xStart, xEnd, translation, color, rotateX = false) {
  const [xOffset, yOffset, zOffset] = translation;
  const points = [];

  for (const x of [xStart, xEnd]) {
    for (const [profileY, profileZ] of profileYZ) {
      const y = rotateX ? -profileY : profileY;
      const z = rotateX ? -profileZ : profileZ;

      points.push([
        xOffset + x,
        yOffset + y,
        zOffset + z,
      ]);
    }
  }

  const n = profileYZ.length;
  const faces = [
    Array.from({ length: n }, (_, i) => i),
    Array.from({ length: n }, (_, i) => n + i),
  ];

  for (let i = 0; i < n; i += 1) {
    const next = (i + 1) % n;
    faces.push([i, next, n + next, n + i]);
  }

  const positions = [];

  for (const face of faces) {
    for (let i = 1; i < face.length - 1; i += 1) {
      for (const index of [face[0], face[i], face[i + 1]]) {
        positions.push(...points[index]);
      }
    }
  }

  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute(
    "position",
    new THREE.Float32BufferAttribute(positions, 3),
  );
  geometry.computeVertexNormals();

  const material = new THREE.MeshStandardMaterial({
    color,
    roughness: 0.75,
    side: THREE.DoubleSide,
  });

  return new THREE.Mesh(geometry, material);
}

function disposeGroup(group) {
  if (!group) return;

  group.traverse((object) => {
    if (!object.isMesh) return;

    object.geometry.dispose();

    if (Array.isArray(object.material)) {
      object.material.forEach((material) => material.dispose());
    } else {
      object.material.dispose();
    }
  });
}

function resize(container) {
  if (!renderer || !camera) return;

  const width = Math.max(container.clientWidth, 1);
  const height = Math.max(container.clientHeight, 1);

  renderer.setSize(width, height, false);
  camera.aspect = width / height;
  camera.updateProjectionMatrix();
}

function createScene(container) {
  scene = new THREE.Scene();
  scene.background = new THREE.Color("#f4f6f8");

  camera = new THREE.PerspectiveCamera(45, 1, 0.1, 1_000_000);
  camera.up.set(0, 0, 1);

  renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  container.replaceChildren(renderer.domElement);

  controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;

  scene.add(new THREE.HemisphereLight("#ffffff", "#777777", 2));

  const light = new THREE.DirectionalLight("#ffffff", 2);
  light.position.set(1, -2, 3);
  scene.add(light);

  resizeObserver = new ResizeObserver(() => resize(container));
  resizeObserver.observe(container);

  function animate() {
    animationFrame = requestAnimationFrame(animate);
    controls.update();
    renderer.render(scene, camera);
  }

  animate();
}

function addLouverParts(group, louver) {
  const { params, calculations: calc } = louver;
  const origin = params.origin;

  const depth = calc.sloped_depth;
  const bladeProfile = [
    [0, 0],
    [0, calc.blade_bevel],
    [
      depth * calc.cos_a,
      calc.blade_bevel + depth * calc.sin_a,
    ],
    [
      depth * calc.cos_a,
      depth * calc.sin_a,
    ],
  ];

  const rails = [
    { reduction: 0, index: 0, rotateX: false },
    { reduction: calc.rail_bevel, index: 1, rotateX: true },
  ];

  for (const rail of rails) {
    const offset = params.integrated_blades ? calc.blade_bevel : 0;
    const topZ =
      -calc.blade_bevel
      + params.stile_height
      - rail.reduction
      + offset;

    const railProfile = [
      [0, 0],
      [params.stile_depth, 0],
      [
        params.stile_depth,
        topZ + params.stile_depth * calc.tan_a,
      ],
      [0, topZ],
    ];

    const translation = [
      origin.x,
      origin.y + rail.index * params.stile_depth,
      origin.z
        + rail.index * (params.max_height + 2 * params.stile_height),
    ];

    group.add(
      makePrism(
        railProfile,
        0,
        params.blade_length,
        translation,
        "#6b8e23",
        rail.rotateX,
      ),
    );
  }

  const startZ = params.stile_height - calc.blade_bevel;
  const firstBlade = params.integrated_blades ? 1 : 0;
  const endBlade = params.integrated_blades
    ? calc.num_blades - 1
    : calc.num_blades;

  for (let index = firstBlade; index < endBlade; index += 1) {
    const translation = [
      origin.x,
      origin.y,
      origin.z + startZ + index * calc.vertical_spacing,
    ];

    group.add(
      makePrism(
        bladeProfile,
        0,
        params.blade_length,
        translation,
        "#c9a66b",
      ),
    );
  }
}

function frameCamera(groups) {
  const bounds = new THREE.Box3();

  for (const group of groups) {
    bounds.expandByObject(group);
  }

  if (bounds.isEmpty()) {
    throw new Error("Aucune pièce n'a été créée pour l'aperçu 3D.");
  }

  const center = bounds.getCenter(new THREE.Vector3());
  const size = bounds.getSize(new THREE.Vector3());
  const radius = Math.max(size.length() / 2, 1);
  const distance = radius * 2.6;

  controls.target.copy(center);
  camera.position.set(
    center.x + distance,
    center.y - distance,
    center.z + distance * 0.7,
  );

  camera.near = Math.max(radius / 1000, 0.01);
  camera.far = radius * 20;
  camera.updateProjectionMatrix();
  controls.update();
}

export function updateViewer(louver) {
  const container = document.querySelector("#viewer3d");

  if (!container) {
    throw new Error("Conteneur #viewer3d introuvable dans index.html.");
  }

  if (!renderer) {
    createScene(container);
  }

  const newGroup = new THREE.Group();
  addLouverParts(newGroup, louver);

  // Ajoute le nouvel objet sans supprimer les précédents.
  modelGroups.push(newGroup);
  scene.add(newGroup);

  frameCamera(modelGroups);
  resize(container);
}

export function clearViewer() {
  for (const group of modelGroups) {
    scene?.remove(group);
    disposeGroup(group);
  }

  modelGroups.length = 0;
}

export function disposeViewer() {
  if (animationFrame) {
    cancelAnimationFrame(animationFrame);
    animationFrame = undefined;
  }

  resizeObserver?.disconnect();
  controls?.dispose();

  for (const group of modelGroups) {
    disposeGroup(group);
  }

  modelGroups.length = 0;
  renderer?.dispose();

  renderer = undefined;
  scene = undefined;
  camera = undefined;
  controls = undefined;
  resizeObserver = undefined;
}
