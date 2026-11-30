// Transformaciones isométricas en el plano cartesiano (Matemática 5° OA 18 y 8° OA 13; electivo Geometría 3D OA 3).
// Propiedad de Javier Álvarez Flores.
import * as THREE from "three";

const FIGURA = [[1, 1], [4, 1], [4, 2], [2, 2], [2, 4], [1, 4]]; // una «L»
const LETRAS = "ABCDEF";

export default function (ctx) {
  const { scene, camera, controls } = ctx;
  const { std } = ctx.util;
  scene.background = new THREE.Color("#f8fafc");
  camera.position.set(0, 15, 12); controls.target.set(0, 0, 0);
  scene.add(new THREE.HemisphereLight("#ffffff", "#94a3b8", 1.5));
  const luz = new THREE.DirectionalLight("#ffffff", 1.4); luz.position.set(4, 10, 6); scene.add(luz);

  // plano cartesiano: x a la derecha, y hacia el fondo (eje -z de la escena)
  const P = (x, y, alto = 0) => new THREE.Vector3(x, alto, -y);
  scene.add(new THREE.GridHelper(16, 16, "#cbd5e1", "#e2e8f0"));
  const eje = (a, b) => scene.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints([a, b]), new THREE.LineBasicMaterial({ color: "#0f172a" })));
  eje(P(-8, 0, 0.01), P(8, 0, 0.01)); eje(P(0, -8, 0.01), P(0, 8, 0.01));
  for (let k = -6; k <= 6; k += 2) if (k) {
    ctx.etiqueta(String(k), P(k, -0.2, 0)).div.style.cssText += "background:none;border:none;color:#475569;font-weight:500";
    ctx.etiqueta(String(k), P(-0.35, k, 0)).div.style.cssText += "background:none;border:none;color:#475569;font-weight:500";
  }
  ctx.etiqueta("x", P(8, 0.3)).div.style.cssText += "background:none;border:none;color:#0f172a";
  ctx.etiqueta("y", P(0.3, 8)).div.style.cssText += "background:none;border:none;color:#0f172a";

  const forma = new THREE.Shape(FIGURA.map(([x, y]) => new THREE.Vector2(x, y)));
  const geo = new THREE.ExtrudeGeometry(forma, { depth: 0.25, bevelEnabled: false });
  geo.rotateX(-Math.PI / 2); // (x, y) → (x, 0, -y)
  const original = new THREE.Mesh(geo, std("#94a3b8", { transparent: true, opacity: 0.35 })); scene.add(original);
  const pivote = new THREE.Group(); scene.add(pivote);
  const imagen = new THREE.Mesh(geo, std("#2563eb", { roughness: 0.5 })); pivote.add(imagen);
  imagen.add(new THREE.LineSegments(new THREE.EdgesGeometry(geo), new THREE.LineBasicMaterial({ color: "#1e3a8a" })));
  const vertices = FIGURA.map(([x, y], i) => {
    const o = new THREE.Object3D(); o.position.set(x, 0.3, -y); imagen.add(o);
    const e = ctx.etiqueta(LETRAS[i], o); e.div.style.fontSize = ".7rem";
    return { o, e, x, y };
  });
  FIGURA.forEach(([x, y], i) => {
    const e = ctx.etiqueta(LETRAS[i], P(x, y, 0.3)); e.div.style.cssText += "background:#e2e8f0;color:#475569;border-color:#cbd5e1;font-size:.7rem";
  });

  // ayudas visuales: vector de traslación, eje de reflexión, arco de rotación
  const flecha = new THREE.ArrowHelper(new THREE.Vector3(1, 0, 0), P(0, 0, 0.05), 1, "#dc2626", 0.5, 0.35); scene.add(flecha);
  const ejeRef = new THREE.Mesh(new THREE.BoxGeometry(0.08, 0.04, 16), new THREE.MeshBasicMaterial({ color: "#dc2626" })); scene.add(ejeRef);
  const centro = new THREE.Mesh(new THREE.SphereGeometry(0.16, 16, 12), new THREE.MeshBasicMaterial({ color: "#dc2626" })); scene.add(centro);

  const modos = {
    traslacion: { texto: "<b>Traslación</b> según el vector v = (−6, −5): cada punto se mueve la misma distancia en la misma dirección. A(x, y) → A'(x − 6, y − 5). La figura no cambia de forma, tamaño ni orientación." },
    reflexion: { texto: "<b>Reflexión</b> respecto del eje y: la figura «se da vuelta» como en un espejo. A(x, y) → A'(−x, y). Cada punto queda a la misma distancia del eje, al otro lado; la orientación se invierte." },
    reflexionX: { texto: "<b>Reflexión</b> respecto del eje x: A(x, y) → A'(x, −y). La figura y su imagen quedan a igual distancia del eje." },
    rotacion: { texto: "<b>Rotación</b> de 90° en sentido antihorario con centro en el origen: A(x, y) → A'(−y, x). Cada punto gira el mismo ángulo alrededor del centro." },
    rotacion180: { texto: "<b>Rotación</b> de 180° con centro en el origen: A(x, y) → A'(−x, −y)." },
  };
  let modo = "traslacion", u = 0;
  const elegir = (m) => { modo = m; u = 0; ctx.mostrar(modos[m].texto); };
  ctx.opciones([["Traslación", "traslacion"], ["Reflexión eje y", "reflexion"], ["Reflexión eje x", "reflexionX"],
    ["Rotación 90°", "rotacion"], ["Rotación 180°", "rotacion180"]], elegir);
  elegir("traslacion");

  const fmt = (n) => String(Math.round(n * 10) / 10).replace(".", ",").replace("-", "−");
  const q = new THREE.Vector3();
  return {
    actualizar(t, dt) {
      u += dt / 7; const c = u % 1; // ciclo: espera, transforma, espera, vuelve
      const f = c < 0.15 ? 0 : c < 0.5 ? (c - 0.15) / 0.35 : c < 0.75 ? 1 : 1 - (c - 0.75) / 0.25;
      const e = f * f * (3 - 2 * f);
      pivote.position.set(0, 0, 0); pivote.rotation.set(0, 0, 0);
      flecha.visible = modo === "traslacion"; ejeRef.visible = modo.startsWith("reflexion"); centro.visible = modo.startsWith("rotacion");
      if (modo === "traslacion") { pivote.position.copy(P(-6 * e, -5 * e, 0.02 * e)); flecha.setDirection(new THREE.Vector3(-6, 0, 5).normalize()); flecha.setLength(Math.hypot(6, 5), 0.5, 0.35); flecha.position.copy(P(4, 4, 0.3)); }
      else if (modo === "reflexion") { pivote.rotation.z = Math.PI * e; pivote.position.y = 0.26 * e; ejeRef.rotation.y = 0; ejeRef.position.set(0, 0.02, 0); }
      else if (modo === "reflexionX") { pivote.rotation.x = Math.PI * e; pivote.position.y = 0.26 * e; ejeRef.rotation.y = Math.PI / 2; ejeRef.position.set(0, 0.02, 0); }
      else if (modo === "rotacion") { pivote.rotation.y = (Math.PI / 2) * e; centro.position.set(0, 0.1, 0); }
      else { pivote.rotation.y = Math.PI * e; centro.position.set(0, 0.1, 0); }
      // la reflexión gira en el espacio (medio giro): la figura termina «dada vuelta» sobre el plano
      vertices.forEach((v, i) => {
        v.o.getWorldPosition(q);
        v.e.div.textContent = e > 0.98 ? `${LETRAS[i]}'(${fmt(q.x)}, ${fmt(-q.z)})` : LETRAS[i];
      });
    },
  };
}
