// Las capas de la Tierra (Ciencias Naturales 4° básico OA 15 y OA 16). Propiedad de Javier Álvarez Flores.
import * as THREE from "three";

export function texturaTierra(azar) {
  const c = document.createElement("canvas"); c.width = 512; c.height = 256;
  const g = c.getContext("2d");
  g.fillStyle = "#1e5bb8"; g.fillRect(0, 0, 512, 256);
  const r = azar(3);
  for (let i = 0; i < 40; i++) {
    g.fillStyle = r() < 0.7 ? "#3f9b4a" : "#b59a62";
    g.beginPath(); g.ellipse(r() * 512, 40 + r() * 176, 14 + r() * 40, 8 + r() * 26, r() * 3, 0, 7); g.fill();
  }
  g.fillStyle = "#f4f8ff"; g.fillRect(0, 0, 512, 16); g.fillRect(0, 240, 512, 16);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

export default function (ctx) {
  const { scene, camera, controls } = ctx;
  const { std, azar, puntos } = ctx.util;
  scene.background = new THREE.Color("#050914");
  camera.position.set(-10, 5, -10); controls.target.set(0, 0, 0);
  controls.minDistance = 7; controls.maxDistance = 30;
  scene.add(new THREE.AmbientLight("#ffffff", 0.5));
  const luz = new THREE.DirectionalLight("#ffffff", 2.4); luz.position.set(-8, 8, -6); scene.add(luz);

  // capas (radios no a escala exacta, pero en proporción aproximada)
  const CORTE = Math.PI * 1.5; // se quita un cuarto para ver el interior
  const capas = [
    ["Corteza", 5.0, null, "Capa sólida y delgada donde vivimos: 5 a 70 km de grosor (más gruesa bajo los continentes). Está dividida en placas."],
    ["Manto", 4.85, "#e2542a", "Roca muy caliente que fluye lentamente (como plasticina): unos 2.900 km de grosor y entre 500 y 4.000 °C. Sus corrientes mueven las placas."],
    ["Núcleo externo", 2.75, "#f59e0b", "Hierro y níquel líquidos, entre 4.000 y 5.000 °C. Su movimiento produce el campo magnético de la Tierra."],
    ["Núcleo interno", 1.2, "#fde68a", "Esfera sólida de hierro y níquel a unos 5.400 °C, tan caliente como la superficie del Sol; es sólida por la enorme presión."],
  ];
  const tierra = new THREE.Group(); scene.add(tierra);
  const mallas = [];
  capas.forEach(([nombre, radio, color, info], i) => {
    const mat = color ? std(color, { side: THREE.DoubleSide, roughness: 0.8, emissive: color, emissiveIntensity: i === 0 ? 0 : 0.15 + i * 0.12 })
      : std("#ffffff", { map: texturaTierra(azar), side: THREE.DoubleSide, roughness: 0.9 });
    const m = new THREE.Mesh(new THREE.SphereGeometry(radio, 64, 40, 0, i === 3 ? Math.PI * 2 : CORTE), mat);
    tierra.add(m); mallas.push(m);
    // tapas del corte: dos medias lunas planas que muestran el grosor de cada capa
    if (i < 3) {
      const interior = capas[i + 1][1];
      for (const ang of [Math.PI, Math.PI / 2]) {
        const tapa = new THREE.Mesh(new THREE.RingGeometry(interior, radio, 48, 1, -Math.PI / 2, Math.PI),
          std(color || "#8b6a43", { side: THREE.DoubleSide, roughness: 0.9, emissive: color || "#000000", emissiveIntensity: color ? 0.15 + i * 0.12 : 0 }));
        tapa.rotation.y = ang; tierra.add(tapa);
      }
    }
    // punto donde va la etiqueta: sobre la cara del corte (plano z = 0, lado x < 0)
    const ancla = new THREE.Object3D();
    const rad = i === 3 ? 0.3 : (radio + capas[i + 1][1]) / 2, alfa = [62, 38, -40, 40][i] * Math.PI / 180;
    ancla.position.set(-Math.cos(alfa) * rad, Math.sin(alfa) * rad, -0.05);
    tierra.add(ancla);
    ctx.etiqueta(nombre, ancla, info);
  });
  // corteza más gruesa: borde marrón visible en el corte
  const borde = new THREE.Mesh(new THREE.SphereGeometry(4.97, 64, 40, 0, CORTE), std("#8b6a43", { side: THREE.BackSide }));
  tierra.add(borde);

  // corrientes de convección en el manto (partículas que suben y bajan en el corte)
  const conv = puntos(90, "#ffd2a6", 0.18); tierra.add(conv);
  const pc = conv.geometry.attributes.position, fases = Array.from({ length: pc.count }, (_, i) => i / pc.count);
  ctx.etiqueta("Corrientes de convección", new THREE.Vector3(-3.6, -1.6, -0.05),
    "En el manto la roca caliente sube, se enfría y vuelve a bajar en círculos lentos: esas corrientes arrastran las placas de la corteza (OA 16).");

  return {
    actualizar(_, dt) {
      for (let i = 0; i < pc.count; i++) {
        fases[i] = (fases[i] + dt * 0.05) % 1;
        const celda = i % 3, sentido = celda % 2 ? 1 : -1, a = sentido * fases[i] * Math.PI * 2;
        const centro = (-35 + celda * 45) * Math.PI / 180, rc = 3.8, rr = 0.6;
        const cx = -Math.cos(centro) * rc, cy = Math.sin(centro) * rc;
        pc.setXYZ(i, cx + Math.cos(a) * rr, cy + Math.sin(a) * rr, -0.06);
      }
      pc.needsUpdate = true;
    },
  };
}
