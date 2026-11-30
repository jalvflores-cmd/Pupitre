// Deriva continental: de Pangea a hoy (Ciencias Naturales 7° básico OA 9). Propiedad de Javier Álvarez Flores.
// Esquema simplificado: contornos aproximados y posiciones de Pangea orientativas.
import * as THREE from "three";

const R = 5, W = 1024, H = 512;
// contornos aproximados [lon, lat]
const CONTINENTES = [
  { nombre: "Sudamérica", color: "#65a30d", ancla: [-60, -15], pangea: [-21, -19], giro: 22,
    puntos: [[-80, 10], [-75, 11], [-62, 10], [-50, 0], [-35, -5], [-38, -13], [-40, -22], [-48, -28], [-58, -38], [-65, -42],
      [-68, -55], [-75, -50], [-73, -40], [-71, -30], [-70, -18], [-76, -14], [-81, -5], [-80, 0]] },
  { nombre: "África", color: "#ca8a04", ancla: [20, 5], pangea: [20, 0], giro: 0,
    puntos: [[-17, 21], [-10, 30], [-5, 36], [10, 37], [20, 32], [32, 31], [35, 28], [43, 12], [51, 12], [40, -5], [40, -15],
      [35, -25], [26, -34], [18, -34], [12, -17], [9, -1], [5, 5], [-8, 5], [-17, 14]] },
  { nombre: "Norteamérica", color: "#0891b2", ancla: [-95, 45], pangea: [-44, 33], giro: 25,
    puntos: [[-165, 65], [-140, 70], [-95, 72], [-80, 65], [-60, 55], [-55, 48], [-70, 42], [-76, 35], [-81, 30], [-80, 25],
      [-97, 26], [-97, 18], [-87, 15], [-80, 9], [-85, 10], [-105, 20], [-112, 30], [-124, 40], [-125, 49], [-140, 60]] },
  { nombre: "Groenlandia", color: "#0e7490", ancla: [-40, 72], pangea: [-14, 62], giro: 20,
    puntos: [[-55, 60], [-45, 60], [-35, 66], [-22, 70], [-20, 80], [-35, 83], [-60, 80], [-70, 77], [-55, 70]] },
  { nombre: "Eurasia", color: "#9333ea", ancla: [60, 50], pangea: [50, 45], giro: -8,
    puntos: [[-10, 36], [-9, 43], [-5, 48], [5, 52], [10, 57], [5, 62], [15, 70], [30, 71], [60, 70], [80, 73], [110, 76],
      [140, 72], [180, 68], [170, 60], [160, 58], [142, 50], [130, 42], [122, 38], [120, 30], [108, 20], [105, 10],
      [100, 13], [97, 17], [92, 22], [89, 27], [80, 29], [74, 34], [70, 30], [66, 25], [57, 25], [56, 27], [50, 30],
      [48, 30], [35, 36], [28, 37], [26, 40], [20, 40], [15, 38], [12, 44], [8, 44], [3, 42], [-3, 37]] },
  { nombre: "India", color: "#e11d48", ancla: [78, 20], pangea: [52, -30], giro: -30,
    puntos: [[68, 24], [72, 21], [77, 8], [80, 13], [80, 16], [87, 22], [89, 26], [80, 28], [74, 33], [70, 28]] },
  { nombre: "Antártida", color: "#cbd5e1", ancla: [30, -80], pangea: [38, -64], giro: 0,
    puntos: [[-60, -63], [-30, -75], [0, -70], [40, -68], [80, -67], [120, -66], [165, -70], [170, -78], [100, -85],
      [0, -86], [-100, -85], [-150, -80], [-140, -75], [-100, -73], [-75, -70]] },
  { nombre: "Australia", color: "#ea580c", ancla: [134, -25], pangea: [92, -42], giro: -50,
    puntos: [[114, -22], [122, -18], [130, -12], [137, -12], [142, -11], [146, -19], [153, -26], [150, -37], [141, -38],
      [135, -35], [129, -32], [115, -34]] },
];

const rad = Math.PI / 180;
function vec(lon, lat) {
  const phi = (lon + 180) * rad, th = (90 - lat) * rad;
  return new THREE.Vector3(-Math.cos(phi) * Math.sin(th), Math.cos(th), Math.sin(phi) * Math.sin(th));
}
function lonlat(v) {
  const lat = Math.asin(THREE.MathUtils.clamp(v.y, -1, 1)) / rad;
  let lon = Math.atan2(v.z, -v.x) / rad - 180;
  if (lon < -180) lon += 360;
  return [lon, lat];
}
function densificar(ps) {
  const out = [];
  for (let i = 0; i < ps.length; i++) {
    const a = vec(...ps[i]), b = vec(...ps[(i + 1) % ps.length]);
    const n = Math.max(1, Math.ceil(a.angleTo(b) / (2 * rad)));
    for (let k = 0; k < n; k++) out.push(a.clone().lerp(b, k / n).normalize());
  }
  return out;
}

export default function (ctx) {
  const { scene, camera, controls } = ctx;
  scene.background = new THREE.Color("#050914");
  const vista = vec(-5, 12).multiplyScalar(19);
  camera.position.copy(vista); controls.target.set(0, 0, 0);
  controls.minDistance = 7; controls.maxDistance = 30;
  scene.add(new THREE.AmbientLight("#ffffff", 0.9));
  const luz = new THREE.DirectionalLight("#ffffff", 1.6); luz.position.copy(vista).add(new THREE.Vector3(5, 8, 0)); scene.add(luz);

  const lienzo = document.createElement("canvas"); lienzo.width = W; lienzo.height = H;
  const g = lienzo.getContext("2d");
  const tex = new THREE.CanvasTexture(lienzo); tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 4;
  const globo = new THREE.Mesh(new THREE.SphereGeometry(R, 96, 64), new THREE.MeshStandardMaterial({ map: tex, roughness: 0.85 }));
  scene.add(globo);

  const conts = CONTINENTES.map((c) => {
    const a = vec(...c.ancla), p = vec(...c.pangea);
    const mover = new THREE.Quaternion().setFromUnitVectors(a, p);
    const girar = new THREE.Quaternion().setFromAxisAngle(p, c.giro * rad);
    const ancla = new THREE.Object3D(); globo.add(ancla);
    const e = ctx.etiqueta(c.nombre, ancla);
    e.mostrarSi = () => {
      const w = new THREE.Vector3(); ancla.getWorldPosition(w);
      return w.normalize().dot(camera.position.clone().normalize()) > 0.25;
    };
    return { ...c, base: densificar(c.puntos), a, q: girar.multiply(mover), ancla };
  });

  const ident = new THREE.Quaternion(), q = new THREE.Quaternion(), v = new THREE.Vector3();
  const dibujar = (s) => {
    g.fillStyle = "#1d4f91"; g.fillRect(0, 0, W, H);
    g.strokeStyle = "#ffffff18"; g.lineWidth = 1;
    for (let lo = 0; lo <= W; lo += W / 12) { g.beginPath(); g.moveTo(lo, 0); g.lineTo(lo, H); g.stroke(); }
    for (let la = 0; la <= H; la += H / 6) { g.beginPath(); g.moveTo(0, la); g.lineTo(W, la); g.stroke(); }
    for (const c of conts) {
      q.copy(ident).slerp(c.q, s);
      let prev = null, suma = 0;
      const pts = c.base.map((b) => {
        let [lon, lat] = lonlat(v.copy(b).applyQuaternion(q));
        if (prev !== null) { while (lon - prev > 180) lon -= 360; while (lon - prev < -180) lon += 360; suma += lon - prev; }
        prev = lon; return [lon, lat];
      });
      let ultimo = pts[0][0];
      while (ultimo - prev > 180) ultimo -= 360; while (ultimo - prev < -180) ultimo += 360;
      suma += ultimo - prev;
      if (Math.abs(suma) > 180) { // rodea un polo: se cierra pasando por el polo
        const polo = pts.reduce((m, p) => m + p[1], 0) < 0 ? -90 : 90, [l0, la0] = pts[0];
        pts.push([l0 + suma, la0], [l0 + suma, polo], [l0, polo]);
      }
      g.fillStyle = c.color; g.strokeStyle = "#0b1526aa"; g.lineWidth = 1.5;
      for (const d of [-360, 0, 360]) {
        g.beginPath();
        pts.forEach(([lon, lat], i) => {
          const x = (lon + 180 + d) / 360 * W, y = (90 - lat) / 180 * H;
          i ? g.lineTo(x, y) : g.moveTo(x, y);
        });
        g.closePath(); g.fill(); g.stroke();
      }
      c.ancla.position.copy(c.a).applyQuaternion(q).multiplyScalar(R * 1.01);
    }
    tex.needsUpdate = true;
  };
  let ma = 250, auto = true, espera = 0, dir = -1;
  const deslizador = ctx.deslizador("Hace", 0, 250, 5, ma, (x) => { ma = x; auto = false; bAnimar.classList.remove("activo"); dibujar(ma / 250); actualizarTexto(); },
    (x) => (x ? `${x} millones de años` : "hoy"));
  const bAnimar = ctx.boton('<i class="bi bi-play-circle"></i> Animar', (b) => { auto = !auto; b.classList.toggle("activo", auto); });
  bAnimar.classList.add("activo");
  const actualizarTexto = () => {
    const txt = ma > 200 ? "<b>Pangea:</b> hace unos 250 millones de años todos los continentes estaban unidos en un solo supercontinente rodeado por un único océano (Panthalassa)."
      : ma > 120 ? "<b>Pangea se divide:</b> se separan Laurasia (norte) y Gondwana (sur); entre ellas se abre un mar."
        : ma > 40 ? "<b>Se abre el océano Atlántico:</b> Sudamérica se separa de África y la India viaja hacia el norte."
          : "<b>Hoy:</b> los continentes siguen moviéndose unos centímetros al año, arrastrados por las placas tectónicas. Las costas de Sudamérica y África encajan como piezas de un rompecabezas, y en ambas hay los mismos fósiles (Mesosaurus): pruebas que usó Alfred Wegener.";
    ctx.mostrar(txt + " <span style='opacity:.7'>(Esquema simplificado.)</span>");
  };
  dibujar(1); actualizarTexto();

  return {
    actualizar(_, dt) {
      if (!auto || !dt) return;
      if (espera > 0) { espera -= dt; return; }
      ma += dir * dt * 22;
      if (ma <= 0 || ma >= 250) { ma = THREE.MathUtils.clamp(ma, 0, 250); dir *= -1; espera = 3; }
      deslizador.fijar(Math.round(ma / 5) * 5);
      dibujar(ma / 250); actualizarTexto();
    },
  };
}
