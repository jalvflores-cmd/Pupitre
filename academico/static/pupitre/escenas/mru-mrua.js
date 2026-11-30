// MRU y MRUA (Ciencias Naturales II medio OA 9; electivo Física OA 1). Propiedad de Javier Álvarez Flores.
import * as THREE from "three";

const LARGO = 60; // metros de pista

export default function (ctx) {
  const { scene, camera, controls } = ctx;
  const { std } = ctx.util;
  scene.background = new THREE.Color("#a9d6f5");
  camera.position.set(27, 24, 26); controls.target.set(27, 0, 1);
  controls.maxPolarAngle = Math.PI * 0.48;
  scene.add(new THREE.HemisphereLight("#ffffff", "#667755", 1.3));
  const sol = new THREE.DirectionalLight("#ffffff", 2); sol.position.set(20, 30, 20); scene.add(sol);

  // pasto, pista y marcas cada 5 m
  const pasto = new THREE.Mesh(new THREE.PlaneGeometry(140, 70), std("#7fb069"));
  pasto.rotation.x = -Math.PI / 2; pasto.position.set(30, -0.02, 0); scene.add(pasto);
  const pista = new THREE.Mesh(new THREE.BoxGeometry(LARGO + 8, 0.1, 7), std("#4b5563"));
  pista.position.set(LARGO / 2 + 1, 0.03, 0); scene.add(pista);
  const blanco = new THREE.MeshBasicMaterial({ color: "#ffffff" });
  const linea = new THREE.Mesh(new THREE.BoxGeometry(LARGO + 8, 0.02, 0.08), blanco);
  linea.position.set(LARGO / 2 + 1, 0.1, 0); scene.add(linea);
  for (let x = 0; x <= LARGO; x += 5) {
    const m = new THREE.Mesh(new THREE.BoxGeometry(0.12, 0.02, 7), new THREE.MeshBasicMaterial({ color: x % 10 ? "#9ca3af" : "#f9fafb" }));
    m.position.set(x, 0.1, 0); scene.add(m);
    if (x % 10 === 0) ctx.etiqueta(`${x} m`, new THREE.Vector3(x, 0.1, 4.2));
  }
  const meta = new THREE.Mesh(new THREE.BoxGeometry(0.4, 0.03, 7), std("#111827"));
  meta.position.set(LARGO, 0.1, 0); scene.add(meta);

  const auto = (color) => {
    const g = new THREE.Group();
    const cuerpo = new THREE.Mesh(new THREE.BoxGeometry(2.6, 0.7, 1.4), std(color, { roughness: 0.4 }));
    cuerpo.position.y = 0.65; g.add(cuerpo);
    const cab = new THREE.Mesh(new THREE.BoxGeometry(1.3, 0.55, 1.2), std("#dbeafe", { roughness: 0.2 }));
    cab.position.set(-0.2, 1.25, 0); g.add(cab);
    const ruedas = [];
    for (const [x, z] of [[0.85, 0.72], [-0.85, 0.72], [0.85, -0.72], [-0.85, -0.72]]) {
      const r = new THREE.Mesh(new THREE.CylinderGeometry(0.33, 0.33, 0.25, 16), std("#111827"));
      r.rotation.x = Math.PI / 2; r.position.set(x, 0.33, z); g.add(r); ruedas.push(r);
    }
    scene.add(g);
    return { g, ruedas };
  };
  const AZUL = "#2563eb", NARANJO = "#f97316";
  const a1 = auto(AZUL), a2 = auto(NARANJO);
  a1.g.position.z = -1.75; a2.g.position.z = 1.75;
  ctx.etiqueta("MRU", a1.g, "velocidad constante: avanza la misma distancia cada segundo.", 1.9);
  ctx.etiqueta("MRUA", a2.g, "aceleración constante: cada segundo su velocidad aumenta lo mismo.", 1.9);

  // parámetros
  let v = 5, v0 = 0, a = 1.5;
  let t = 0, espera = 0, huellas = [], ultimo = -1;
  const reiniciar = () => {
    t = 0; espera = 0; ultimo = -1;
    huellas.forEach((h) => { scene.remove(h); if (h.userData.etiqueta) ctx.quitarEtiqueta(h.userData.etiqueta); });
    huellas = [];
  };
  ctx.deslizador("Velocidad MRU", 1, 12, 0.5, v, (x) => { v = x; reiniciar(); }, (x) => `${x.toLocaleString("es-CL")} m/s`);
  ctx.deslizador("Velocidad inicial MRUA", 0, 8, 0.5, v0, (x) => { v0 = x; reiniciar(); }, (x) => `${x.toLocaleString("es-CL")} m/s`);
  ctx.deslizador("Aceleración MRUA", 0, 5, 0.25, a, (x) => { a = x; reiniciar(); }, (x) => `${x.toLocaleString("es-CL")} m/s²`);
  ctx.boton('<i class="bi bi-arrow-counterclockwise"></i> Partir de nuevo', reiniciar);

  const pos1 = (s) => v * s, pos2 = (s) => v0 * s + 0.5 * a * s * s;
  const tLlegada = () => {
    const t1 = LARGO / v;
    const t2 = a > 0 ? (-v0 + Math.sqrt(v0 * v0 + 2 * a * LARGO)) / a : (v0 > 0 ? LARGO / v0 : Infinity);
    return Math.min(Math.max(t1, t2), 20);
  };

  // gráficos posición-tiempo y velocidad-tiempo
  const gr = ctx.lienzo(300, 300);
  const dibujar = () => {
    const { g } = gr, T = tLlegada(), vmax = Math.max(v, v0 + a * T, 1);
    g.clearRect(0, 0, 300, 300);
    const panel = (y0, titulo, maxY, unidad, f1, f2) => {
      const x0 = 38, w = 248, h = 100;
      g.fillStyle = "#e8eef8"; g.font = "600 12px Inter, sans-serif"; g.fillText(titulo, 10, y0 - 8);
      g.strokeStyle = "#ffffff55"; g.lineWidth = 1;
      g.beginPath(); g.moveTo(x0, y0); g.lineTo(x0, y0 + h); g.lineTo(x0 + w, y0 + h); g.stroke();
      g.fillStyle = "#9fb3cf"; g.font = "10px Inter, sans-serif";
      g.fillText(`${Math.round(maxY)} ${unidad}`, 2, y0 + 8); g.fillText("0", 26, y0 + h);
      g.fillText(`${T.toFixed(0)} s`, x0 + w - 18, y0 + h + 12); g.fillText("t", x0 + w / 2, y0 + h + 12);
      const curva = (f, color) => {
        g.strokeStyle = color; g.lineWidth = 2.5; g.beginPath();
        const fin = Math.min(t, T);
        for (let i = 0; i <= 60; i++) {
          const s = fin * i / 60, y = Math.min(f(s), maxY);
          const px = x0 + s / T * w, py = y0 + h - y / maxY * h;
          i ? g.lineTo(px, py) : g.moveTo(px, py);
        }
        g.stroke();
      };
      curva(f1, AZUL); curva(f2, NARANJO);
    };
    panel(26, "Posición (x) en el tiempo", LARGO, "m", pos1, pos2);
    panel(168, "Velocidad (v) en el tiempo", vmax, "m/s", () => v, (s) => v0 + a * s);
    g.fillStyle = "#e8eef8"; g.font = "600 12px Inter, sans-serif";
    g.fillText(`t = ${Math.min(t, T).toFixed(1).replace(".", ",")} s`, 220, 18);
  };

  ctx.mostrar("<b>MRU</b> (azul): la velocidad no cambia, las marcas de cada segundo quedan a igual distancia (x = v·t). "
    + "<b>MRUA</b> (naranjo): la velocidad aumenta lo mismo cada segundo, las marcas se separan cada vez más (x = v₀·t + ½·a·t²).");

  const huella = (x, z, color, seg) => {
    const m = new THREE.Mesh(new THREE.CylinderGeometry(0.22, 0.22, 0.06, 16), new THREE.MeshBasicMaterial({ color }));
    m.position.set(x, 0.12, z); scene.add(m); huellas.push(m);
    if (seg > 0 && z < 0) {
      const e = ctx.etiqueta(`${seg} s`, new THREE.Vector3(x, 0.15, -3.4));
      e.div.style.fontSize = ".65rem"; e.div.style.padding = "0 5px"; m.userData.etiqueta = e;
    }
  };
  return {
    actualizar(_, dt) {
      const T = tLlegada();
      if (t >= T) { espera += dt; if (espera > 3) reiniciar(); }
      else t = Math.min(t + dt, T);
      const x1 = Math.min(pos1(t), LARGO + 3), x2 = Math.min(pos2(t), LARGO + 3);
      const giro = (au, x) => { au.ruedas.forEach((r) => { r.rotation.y = -x / 0.33; }); };
      a1.g.position.x = x1; a2.g.position.x = x2; giro(a1, x1); giro(a2, x2);
      const seg = Math.floor(t + 1e-6);
      if (seg !== ultimo && t < T) {
        ultimo = seg;
        if (pos1(seg) <= LARGO) huella(pos1(seg), -1.75, AZUL, seg);
        if (pos2(seg) <= LARGO) huella(pos2(seg), 1.75, NARANJO, seg);
      }
      dibujar();
    },
  };
}
