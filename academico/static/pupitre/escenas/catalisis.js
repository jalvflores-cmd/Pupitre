// Velocidad de reacción y catalizadores (Ciencias Naturales I medio OA 17; electivo Química OA 2).
// Propiedad de Javier Álvarez Flores.
import * as THREE from "three";

const N = 34, LADO = 5.6, R = 0.2;

export default function (ctx) {
  const { scene, camera, controls } = ctx;
  const { std, translucido, azar } = ctx.util;
  scene.background = new THREE.Color("#0b1526");
  camera.position.set(1.6, 7, 18); controls.target.set(1.6, -0.3, 0);
  scene.add(new THREE.HemisphereLight("#ffffff", "#334155", 1.2));
  const luz = new THREE.DirectionalLight("#ffffff", 2); luz.position.set(5, 10, 8); scene.add(luz);
  const r = azar(21);

  const geoA = new THREE.SphereGeometry(R, 16, 12), geoB = new THREE.SphereGeometry(R * 1.1, 16, 12);
  const matA = std("#ef4444"), matB = std("#3b82f6"), matP = std("#a855f7");
  const destello = new THREE.SphereGeometry(1, 16, 12);

  let temperatura = 1;
  const recipiente = (cx, conCatalizador) => {
    const g = new THREE.Group(); g.position.x = cx; scene.add(g);
    g.add(new THREE.Mesh(new THREE.BoxGeometry(LADO, LADO, LADO), translucido("#93c5fd", 0.07)));
    g.add(new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(LADO, LADO, LADO)),
      new THREE.LineBasicMaterial({ color: "#93c5fd" })));
    let placa = null;
    if (conCatalizador) {
      placa = new THREE.Mesh(new THREE.BoxGeometry(LADO * 0.9, 0.15, LADO * 0.9), std("#9ca3af", { metalness: 0.8, roughness: 0.3 }));
      placa.position.y = -LADO / 2 + 0.1; g.add(placa);
    }
    const mols = [];
    const nueva = (tipo) => {
      const m = new THREE.Mesh(tipo === "A" ? geoA : geoB, tipo === "A" ? matA : matB);
      m.position.set((r() - 0.5) * (LADO - 1), (r() - 0.5) * (LADO - 1), (r() - 0.5) * (LADO - 1));
      const vel = new THREE.Vector3(r() - 0.5, r() - 0.5, r() - 0.5).normalize().multiplyScalar(1.2 + r() * 1.6);
      g.add(m); mols.push({ m, vel, tipo });
    };
    for (let i = 0; i < N; i++) { nueva("A"); nueva("B"); }
    return { g, mols, placa, conCatalizador, productos: 0, destellos: [], historia: [] };
  };
  const sin = recipiente(-3.6, false), con = recipiente(3.6, true);
  ctx.etiqueta("Sin catalizador", new THREE.Vector3(-3.6, LADO / 2 + 0.2, 0));
  ctx.etiqueta("Con catalizador", new THREE.Vector3(3.6, LADO / 2 + 0.2, 0));
  ctx.etiqueta("Catalizador", con.placa, "superficie que facilita la reacción: baja la energía de activación y no se gasta.", 0.2);
  const ejemplo = { A: null, B: null };
  ejemplo.A = ctx.etiqueta("Reactivo A", sin.mols[0].m, "molécula que reacciona: A + B → AB.", 0.35);
  ejemplo.B = ctx.etiqueta("Reactivo B", sin.mols[1].m, "molécula que reacciona: A + B → AB.", 0.35);

  // probabilidad de que un choque sea efectivo: depende de la energía de activación y de la temperatura
  const EA_SIN = 3.2, EA_CON = 1.2;
  const prob = (ea) => Math.exp(-ea / temperatura);

  const reaccionar = (rc, i, j) => {
    const a = rc.mols[i], b = rc.mols[j];
    a.tipo = "P"; a.m.material = matP; a.m.scale.setScalar(1.25);
    const pegada = new THREE.Mesh(geoB, matB); pegada.position.set(R * 1.4, 0, 0); pegada.scale.setScalar(0.8); a.m.add(pegada);
    a.vel.add(b.vel).multiplyScalar(0.5);
    rc.g.remove(b.m); rc.mols.splice(j, 1);
    rc.productos++;
    const d = new THREE.Mesh(destello, new THREE.MeshBasicMaterial({ color: "#fde047", transparent: true, opacity: 0.8 }));
    d.position.copy(a.m.position); d.scale.setScalar(0.1); rc.g.add(d); rc.destellos.push({ d, vida: 0 });
    if (ejemplo.B && ejemplo.B.objeto === b.m) { ctx.quitarEtiqueta(ejemplo.B); ejemplo.B = null; }
  };

  const paso = (rc, dt) => {
    const lim = LADO / 2 - R, piso = rc.conCatalizador ? -LADO / 2 + 0.25 + R : -lim;
    const vel = Math.sqrt(temperatura);
    for (const o of rc.mols) {
      o.m.position.addScaledVector(o.vel, dt * vel);
      for (const eje of ["x", "y", "z"]) {
        const min = eje === "y" ? piso : -lim;
        if (o.m.position[eje] > lim) { o.m.position[eje] = lim; o.vel[eje] *= -1; }
        if (o.m.position[eje] < min) {
          o.m.position[eje] = min; o.vel[eje] *= -1;
          // en la superficie del catalizador los reactivos quedan "activados" un momento
          if (rc.conCatalizador && eje === "y") o.activada = 0.6;
        }
      }
      if (o.activada) o.activada = Math.max(0, o.activada - dt);
      o.m.rotation.y += dt;
    }
    // choques A–B
    for (let i = 0; i < rc.mols.length; i++) {
      const a = rc.mols[i]; if (a.tipo !== "A") continue;
      for (let j = 0; j < rc.mols.length; j++) {
        const b = rc.mols[j]; if (b.tipo !== "B") continue;
        if (a.m.position.distanceToSquared(b.m.position) < (R * 2.2) ** 2) {
          const ea = rc.conCatalizador && (a.activada || b.activada) ? EA_CON : EA_SIN;
          if (Math.random() < prob(ea)) { reaccionar(rc, i, j); break; }
          // choque elástico simple: intercambian velocidades
          const tmp = a.vel.clone(); a.vel.copy(b.vel); b.vel.copy(tmp);
          a.m.position.addScaledVector(a.vel, 0.02); b.m.position.addScaledVector(b.vel, 0.02);
        }
      }
    }
    for (let k = rc.destellos.length - 1; k >= 0; k--) {
      const x = rc.destellos[k]; x.vida += dt;
      x.d.scale.setScalar(0.1 + x.vida * 1.2); x.d.material.opacity = Math.max(0, 0.8 - x.vida * 1.6);
      if (x.vida > 0.5) { rc.g.remove(x.d); rc.destellos.splice(k, 1); }
    }
  };

  let reloj = 0, muestra = 0;
  const reiniciar = () => {
    for (const rc of [sin, con]) {
      rc.mols.forEach((o) => rc.g.remove(o.m)); rc.mols.length = 0; rc.productos = 0; rc.historia = [];
      for (let i = 0; i < N; i++) for (const tipo of ["A", "B"]) {
        const m = new THREE.Mesh(tipo === "A" ? geoA : geoB, tipo === "A" ? matA : matB);
        m.position.set((r() - 0.5) * (LADO - 1), (r() - 0.5) * (LADO - 1), (r() - 0.5) * (LADO - 1));
        rc.g.add(m);
        rc.mols.push({ m, tipo, vel: new THREE.Vector3(r() - 0.5, r() - 0.5, r() - 0.5).normalize().multiplyScalar(1.2 + r() * 1.6) });
      }
    }
    [ejemplo.A, ejemplo.B].forEach((e) => e && ctx.quitarEtiqueta(e));
    ejemplo.A = ejemplo.B = null;
    reloj = 0; muestra = 0;
  };
  ctx.deslizador("Temperatura", 0.6, 1.8, 0.1, temperatura, (x) => { temperatura = x; },
    (x) => (x < 0.85 ? "baja" : x < 1.25 ? "media" : "alta"));
  ctx.boton('<i class="bi bi-arrow-counterclockwise"></i> Reiniciar reacción', reiniciar);

  // gráficos: energía de activación y productos formados
  const gE = ctx.lienzo(300, 170), gP = ctx.lienzo(300, 170, "derecha2");
  const dibujarEnergia = () => {
    const { g } = gE; g.clearRect(0, 0, 300, 170);
    g.fillStyle = "#e8eef8"; g.font = "600 12px Inter, sans-serif"; g.fillText("Energía durante la reacción", 10, 18);
    const x0 = 30, y0 = 150, w = 255;
    g.strokeStyle = "#ffffff55"; g.lineWidth = 1; g.beginPath(); g.moveTo(x0, 30); g.lineTo(x0, y0); g.lineTo(x0 + w, y0); g.stroke();
    const curva = (alto, color, texto) => {
      g.strokeStyle = color; g.lineWidth = 2.5; g.beginPath();
      for (let i = 0; i <= 80; i++) {
        const u = i / 80, base = 110 - u * 40, joroba = Math.exp(-((u - 0.5) ** 2) / 0.02) * alto;
        const px = x0 + u * w, py = y0 - base + 70 - joroba;
        i ? g.lineTo(px, py) : g.moveTo(px, py);
      }
      g.stroke(); g.fillStyle = color; g.font = "11px Inter, sans-serif"; g.fillText(texto, x0 + w / 2 + 14, y0 - 40 - alto + 14);
    };
    curva(70, "#f87171", "sin catalizador"); curva(28, "#4ade80", "con catalizador");
    g.fillStyle = "#9fb3cf"; g.font = "10px Inter, sans-serif";
    g.fillText("reactivos", x0 + 4, y0 - 44); g.fillText("productos", x0 + w - 52, y0 - 4);
  };
  const dibujarProductos = () => {
    const { g } = gP; g.clearRect(0, 0, 300, 170);
    g.fillStyle = "#e8eef8"; g.font = "600 12px Inter, sans-serif";
    g.fillText(`Productos AB formados (de ${N})`, 10, 18);
    const x0 = 30, y0 = 150, w = 255, h = 115, tmax = Math.max(30, reloj);
    g.strokeStyle = "#ffffff55"; g.lineWidth = 1; g.beginPath(); g.moveTo(x0, y0 - h); g.lineTo(x0, y0); g.lineTo(x0 + w, y0); g.stroke();
    for (const [rc, color] of [[sin, "#f87171"], [con, "#4ade80"]]) {
      g.strokeStyle = color; g.lineWidth = 2.5; g.beginPath();
      rc.historia.forEach(([t, n], i) => { const px = x0 + t / tmax * w, py = y0 - n / N * h; i ? g.lineTo(px, py) : g.moveTo(px, py); });
      g.stroke();
      g.fillStyle = color; g.font = "600 12px Inter, sans-serif";
      g.fillText(`${rc.productos}`, x0 + w - 20, rc === con ? 36 : 52);
    }
    g.fillStyle = "#9fb3cf"; g.font = "10px Inter, sans-serif"; g.fillText("tiempo →", x0 + w - 50, y0 + 14);
  };
  dibujarEnergia();
  ctx.mostrar("Las moléculas <b style='color:#f87171'>A</b> y <b style='color:#60a5fa'>B</b> reaccionan solo si chocan con energía suficiente (energía de activación) y forman <b style='color:#c084fc'>AB</b>. "
    + "El <b>catalizador</b> ofrece un camino con menor energía de activación: la reacción es más rápida y él no se consume. Pruebe también subir la temperatura.");

  return {
    actualizar(_, dt) {
      if (!dt) return;
      paso(sin, dt); paso(con, dt);
      reloj += dt; muestra += dt;
      if (muestra > 0.25) {
        muestra = 0;
        sin.historia.push([reloj, sin.productos]); con.historia.push([reloj, con.productos]);
        dibujarProductos();
      }
      if (sin.productos >= N && con.productos >= N) reiniciar();
    },
  };
}
