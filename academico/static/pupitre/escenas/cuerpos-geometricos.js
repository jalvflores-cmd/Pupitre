// Cuerpos geométricos, sus redes y su volumen (Matemática 1° OA 14, 4° OA 24, 6° OA 13 y OA 19; IV medio OA 4;
// electivo Geometría 3D OA 2). Propiedad de Javier Álvarez Flores.
import * as THREE from "three";

const COLORES = ["#60a5fa", "#f472b6", "#34d399", "#fbbf24", "#a78bfa", "#fb923c"];

// cara plana horizontal (en el plano XZ, mirando hacia +y) a partir de un contorno 2D [x, z]
function cara(contorno, color) {
  const forma = new THREE.Shape(contorno.map(([x, z]) => new THREE.Vector2(x, -z)));
  const geo = new THREE.ShapeGeometry(forma); geo.rotateX(-Math.PI / 2);
  const g = new THREE.Group();
  g.add(new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ color, side: THREE.DoubleSide, transparent: true, opacity: 0.88, roughness: 0.6 })));
  g.add(new THREE.LineSegments(new THREE.EdgesGeometry(geo), new THREE.LineBasicMaterial({ color: "#0f172a" })));
  return g;
}

// bisagra: grupo en una arista; gira desde plano (0) hasta doblado (angulo)
function bisagra(padre, pos, eje, angulo, contorno, color) {
  const b = new THREE.Group(); b.position.copy(pos); padre.add(b);
  const c = cara(contorno, color); b.add(c);
  return { b, eje, angulo, c };
}

const CUERPOS = {
  cubo: { nombre: "Cubo", caras: 6, aristas: 12, vertices: 8, volumen: "V = a · a · a = a³", dims: [3, 3, 3] },
  paralelepipedo: { nombre: "Paralelepípedo", caras: 6, aristas: 12, vertices: 8, volumen: "V = largo · ancho · alto", dims: [4, 3, 2] },
  prisma: { nombre: "Prisma triangular", caras: 5, aristas: 9, vertices: 6, volumen: "V = área de la base · altura" },
  piramide: { nombre: "Pirámide de base cuadrada", caras: 5, aristas: 8, vertices: 5, volumen: "V = (área de la base · altura) / 3" },
  cilindro: { nombre: "Cilindro", caras: "2 bases planas y 1 superficie curva", aristas: 2, vertices: 0, volumen: "V = π · r² · h" },
  cono: { nombre: "Cono", caras: "1 base plana y 1 superficie curva", aristas: 1, vertices: 1, volumen: "V = (π · r² · h) / 3" },
  esfera: { nombre: "Esfera", caras: "1 superficie curva", aristas: 0, vertices: 0, volumen: "V = 4/3 · π · r³" },
};

export default function (ctx) {
  const { scene, camera, controls } = ctx;
  const { std } = ctx.util;
  scene.background = new THREE.Color("#0f1b2e");
  camera.position.set(7, 8, 11); controls.target.set(0, 1, 0);
  scene.add(new THREE.HemisphereLight("#ffffff", "#334155", 1.4));
  const luz = new THREE.DirectionalLight("#ffffff", 1.8); luz.position.set(5, 10, 7); scene.add(luz);
  const grilla = new THREE.GridHelper(24, 24, "#334155", "#1e293b"); grilla.position.y = -0.01; scene.add(grilla);

  let raiz = new THREE.Group(); scene.add(raiz);
  let bisagras = [], curvas = null, cubos = [], tipo = "cubo";
  let objetivo = 0, abierto = 0; // 0 = cuerpo armado, 1 = red desplegada
  let modoVolumen = false, tVol = 0;

  const limpiar = () => { scene.remove(raiz); raiz = new THREE.Group(); scene.add(raiz); bisagras = []; curvas = null; cubos = []; };

  const caja = (a, b, c) => { // a = largo (x), b = ancho (z), c = alto
    raiz.add(cara([[-a / 2, -b / 2], [a / 2, -b / 2], [a / 2, b / 2], [-a / 2, b / 2]], COLORES[0]));
    const rect = (w, l) => [[-w / 2, 0], [w / 2, 0], [w / 2, l], [-w / 2, l]];
    bisagras.push(bisagra(raiz, new THREE.Vector3(0, 0, b / 2), "x", -Math.PI / 2, rect(a, c), COLORES[1]));
    const atras = bisagra(raiz, new THREE.Vector3(0, 0, -b / 2), "x", Math.PI / 2, rect(a, c).map(([x, z]) => [x, -z]), COLORES[2]);
    bisagras.push(atras);
    const rectX = (w, l, s) => [[0, -w / 2], [s * l, -w / 2], [s * l, w / 2], [0, w / 2]];
    bisagras.push(bisagra(raiz, new THREE.Vector3(a / 2, 0, 0), "z", Math.PI / 2, rectX(b, c, 1), COLORES[3]));
    bisagras.push(bisagra(raiz, new THREE.Vector3(-a / 2, 0, 0), "z", -Math.PI / 2, rectX(b, c, -1), COLORES[4]));
    // la tapa cuelga de la cara de atrás
    bisagras.push(bisagra(atras.b, new THREE.Vector3(0, 0, -c), "x", Math.PI / 2, rect(a, b).map(([x, z]) => [x, -z]), COLORES[5]));
  };

  const piramide = (a, h) => {
    raiz.add(cara([[-a / 2, -a / 2], [a / 2, -a / 2], [a / 2, a / 2], [-a / 2, a / 2]], COLORES[0]));
    const s = Math.hypot(h, a / 2), dobl = Math.PI - Math.atan2(h, a / 2);
    const tri = [[-a / 2, 0], [a / 2, 0], [0, s]];
    bisagras.push(bisagra(raiz, new THREE.Vector3(0, 0, a / 2), "x", -dobl, tri, COLORES[1]));
    bisagras.push(bisagra(raiz, new THREE.Vector3(0, 0, -a / 2), "x", dobl, tri.map(([x, z]) => [x, -z]), COLORES[2]));
    bisagras.push(bisagra(raiz, new THREE.Vector3(a / 2, 0, 0), "z", dobl, tri.map(([x, z]) => [z, x]), COLORES[3]));
    bisagras.push(bisagra(raiz, new THREE.Vector3(-a / 2, 0, 0), "z", -dobl, tri.map(([x, z]) => [-z, x]), COLORES[4]));
  };

  const prisma = (a, L) => { // triángulo equilátero de lado a, largo L
    raiz.add(cara([[-L / 2, -a / 2], [L / 2, -a / 2], [L / 2, a / 2], [-L / 2, a / 2]], COLORES[0]));
    const dobl = Math.PI - Math.PI / 3, rect = [[-L / 2, 0], [L / 2, 0], [L / 2, a], [-L / 2, a]];
    const frente = bisagra(raiz, new THREE.Vector3(0, 0, a / 2), "x", -dobl, rect, COLORES[1]); bisagras.push(frente);
    bisagras.push(bisagra(raiz, new THREE.Vector3(0, 0, -a / 2), "x", dobl, rect.map(([x, z]) => [x, -z]), COLORES[2]));
    const h = a * Math.sqrt(3) / 2, tri = (sg) => [[0, -a / 2], [sg * h, 0], [0, a / 2]];
    bisagras.push(bisagra(raiz, new THREE.Vector3(L / 2, 0, 0), "z", Math.PI / 2, tri(1), COLORES[3]));
    bisagras.push(bisagra(raiz, new THREE.Vector3(-L / 2, 0, 0), "z", -Math.PI / 2, tri(-1), COLORES[4]));
  };

  // superficie curva que se "desenrolla": cilindro → rectángulo
  const cilindro = (r, h) => {
    const N = 64, M = 2, geo = new THREE.BufferGeometry();
    const pos = new Float32Array((N + 1) * (M + 1) * 3), idx = [];
    for (let i = 0; i < N; i++) for (let j = 0; j < M; j++) {
      const a = i * (M + 1) + j, b = (i + 1) * (M + 1) + j;
      idx.push(a, b, a + 1, b, b + 1, a + 1);
    }
    geo.setIndex(idx); geo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    const malla = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ color: COLORES[1], side: THREE.DoubleSide, transparent: true, opacity: 0.9 }));
    raiz.add(malla);
    const tapa = (s) => {
      const b = new THREE.Group(); b.position.set(0, s > 0 ? h : 0, r); raiz.add(b);
      const disco = new THREE.Mesh(new THREE.CircleGeometry(r, 48), new THREE.MeshStandardMaterial({ color: s > 0 ? COLORES[3] : COLORES[0], side: THREE.DoubleSide }));
      disco.rotation.x = -Math.PI / 2; disco.position.z = -r; b.add(disco);
      return { b, eje: "x", angulo: 0, s };
    };
    const tapas = [tapa(1), tapa(-1)];
    curvas = (f) => {
      const k = Math.min(f, 0.999), R = r / (1 - k);
      for (let i = 0; i <= N; i++) for (let j = 0; j <= M; j++) {
        const s = (i / N - 0.5) * 2 * Math.PI * r, psi = s / R, y = (j / M) * h;
        pos.set([R * Math.sin(psi), y, R * Math.cos(psi) - R + r], (i * (M + 1) + j) * 3);
      }
      geo.attributes.position.needsUpdate = true; geo.computeVertexNormals();
      tapas.forEach((t) => { t.b.rotation.x = t.s * (Math.PI / 2) * f; });
    };
  };

  const cono = (r, h) => {
    const N = 64, M = 8, L = Math.hypot(r, h), sector = (2 * Math.PI * r) / L;
    const geo = new THREE.BufferGeometry(), pos = new Float32Array((N + 1) * (M + 1) * 3), idx = [];
    for (let i = 0; i < N; i++) for (let j = 0; j < M; j++) {
      const a = i * (M + 1) + j, b = (i + 1) * (M + 1) + j; idx.push(a, b, a + 1, b, b + 1, a + 1);
    }
    geo.setIndex(idx); geo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    raiz.add(new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ color: COLORES[2], side: THREE.DoubleSide, transparent: true, opacity: 0.9 })));
    const base = new THREE.Group(); base.position.set(0, 0, r); raiz.add(base);
    const disco = new THREE.Mesh(new THREE.CircleGeometry(r, 48), new THREE.MeshStandardMaterial({ color: COLORES[0], side: THREE.DoubleSide }));
    disco.rotation.x = -Math.PI / 2; disco.position.z = -r; base.add(disco);
    curvas = (f) => {
      for (let i = 0; i <= N; i++) for (let j = 0; j <= M; j++) {
        const u = i / N - 0.5, t = j / M; // t: 0 en la base, 1 en el vértice
        const phi = u * 2 * Math.PI;
        const armado = new THREE.Vector3(r * (1 - t) * Math.sin(phi), h * t, r * (1 - t) * Math.cos(phi));
        // red: sector circular de radio L, vertical (plano z = r), con el vértice arriba
        const a = u * sector, d = L * (1 - t), vy = L;
        const plano = new THREE.Vector3(d * Math.sin(a), vy - d * Math.cos(a), r);
        pos.set(armado.lerp(plano, f).toArray(), (i * (M + 1) + j) * 3);
      }
      geo.attributes.position.needsUpdate = true; geo.computeVertexNormals();
      base.rotation.x = -(Math.PI / 2) * f;
    };
  };

  const llenar = (a, b, c) => { // cubos unidad que caen en orden
    for (let y = 0; y < c; y++) for (let z = 0; z < b; z++) for (let x = 0; x < a; x++) {
      const m = new THREE.Mesh(new THREE.BoxGeometry(0.94, 0.94, 0.94), std(COLORES[(x + z + y) % 6], { roughness: 0.5 }));
      m.userData.destino = new THREE.Vector3(x - a / 2 + 0.5, y + 0.5, z - b / 2 + 0.5);
      m.position.copy(m.userData.destino).setY(12); m.visible = false; raiz.add(m); cubos.push(m);
    }
  };

  const contador = ctx.etiqueta("", new THREE.Vector3(0, 4.6, 0)); contador.div.style.fontSize = "1rem";
  contador.mostrarSi = () => modoVolumen;

  const describir = () => {
    const c = CUERPOS[tipo];
    let t = `<b>${c.nombre}:</b> caras ${c.caras} · aristas ${c.aristas} · vértices ${c.vertices}. ${c.volumen}.`;
    if (modoVolumen) { const [a, b, h] = c.dims; t = `<b>Volumen del ${c.nombre.toLowerCase()}:</b> ${a} · ${b} · ${h} = <b>${a * b * h} cubos unidad</b> (${a * b * h} cm³ si cada cubo mide 1 cm de arista).`; }
    else if (curvas || bisagras.length) t += " Use «Desplegar red» para ver todas sus caras en el plano (área total = suma de las caras).";
    ctx.mostrar(t);
  };

  const elegir = (k) => {
    tipo = k; limpiar(); modoVolumen = false; objetivo = 0; abierto = 0;
    if (k === "cubo") caja(3, 3, 3);
    else if (k === "paralelepipedo") caja(4, 3, 2);
    else if (k === "piramide") piramide(3.2, 3);
    else if (k === "prisma") prisma(3, 4.4);
    else if (k === "cilindro") cilindro(1.3, 3.2);
    else if (k === "cono") cono(1.5, 3.2);
    else {
      const esf = new THREE.Mesh(new THREE.SphereGeometry(2, 48, 32), std(COLORES[4], { roughness: 0.4 }));
      esf.position.y = 2; raiz.add(esf);
      const ecuador = new THREE.Mesh(new THREE.TorusGeometry(2.01, 0.03, 8, 80), std("#0f172a")); ecuador.rotation.x = Math.PI / 2; ecuador.position.y = 2; raiz.add(ecuador);
    }
    bRed.disabled = k === "esfera"; bVol.disabled = !CUERPOS[k].dims;
    bRed.classList.remove("activo"); bVol.classList.remove("activo");
    bRed.innerHTML = '<i class="bi bi-box-arrow-up-right"></i> Desplegar red';
    describir();
  };

  ctx.opciones(Object.entries(CUERPOS).map(([k, c]) => [c.nombre.replace(" de base cuadrada", ""), k]), elegir);
  const acciones = document.createElement("div"); acciones.className = "opciones"; ctx.controles().appendChild(acciones);
  const bRed = document.createElement("button"); bRed.innerHTML = '<i class="bi bi-box-arrow-up-right"></i> Desplegar red';
  const bVol = document.createElement("button"); bVol.innerHTML = '<i class="bi bi-boxes"></i> Llenar con cubos';
  acciones.append(bRed, bVol);
  bRed.addEventListener("click", () => {
    if (modoVolumen) elegir(tipo);
    objetivo = objetivo ? 0 : 1; bRed.classList.toggle("activo", !!objetivo);
    bRed.innerHTML = objetivo ? '<i class="bi bi-box"></i> Armar cuerpo' : '<i class="bi bi-box-arrow-up-right"></i> Desplegar red';
  });
  bVol.addEventListener("click", () => {
    const [a, b, c] = CUERPOS[tipo].dims; elegir(tipo); modoVolumen = true; tVol = 0;
    raiz.children.forEach((o) => { o.traverse((x) => { if (x.material) { x.material = x.material.clone(); x.material.opacity = 0.18; x.material.transparent = true; } }); });
    llenar(a, b, c); bVol.classList.add("activo"); describir();
  });
  elegir("cubo");

  return {
    actualizar(t, dt) {
      abierto += (objetivo - abierto) * Math.min(1, dt * 2.2);
      if (Math.abs(objetivo - abierto) < 0.001) abierto = objetivo;
      const doblado = 1 - abierto;
      for (const b of bisagras) b.b.rotation[b.eje] = b.angulo * doblado;
      if (curvas) curvas(abierto);
      raiz.rotation.y = abierto > 0.5 ? raiz.rotation.y * 0.95 : raiz.rotation.y + dt * 0.25 * (1 - abierto);
      if (modoVolumen) {
        tVol += dt;
        let puestos = 0;
        cubos.forEach((m, i) => {
          const inicio = i * 0.18;
          if (tVol < inicio) return;
          m.visible = true;
          const u = Math.min(1, (tVol - inicio) / 0.5);
          m.position.y = 12 + (m.userData.destino.y - 12) * (1 - Math.pow(1 - u, 2));
          if (u >= 1) puestos++;
        });
        contador.div.textContent = `${puestos} cubos`;
      }
    },
  };
}
