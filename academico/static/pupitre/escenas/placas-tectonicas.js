// Placas tectónicas, volcanes y sismos (Ciencias Naturales 4° básico OA 16 y 7° básico OA 9; Historia 5° básico
// OA 12; Ciencias para la Ciudadanía OA 5). Propiedad de Javier Álvarez Flores.
import * as THREE from "three";

const PROF = 8; // fondo del bloque (eje z)

function franjas(base, linea) {
  const c = document.createElement("canvas"); c.width = c.height = 64;
  const g = c.getContext("2d");
  g.fillStyle = base; g.fillRect(0, 0, 64, 64);
  g.fillStyle = linea; g.fillRect(0, 0, 10, 64);
  const t = new THREE.CanvasTexture(c);
  t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(0.5, 0.5); t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

function prisma(puntos, material, prof = PROF) {
  const forma = new THREE.Shape(puntos.map(([x, y]) => new THREE.Vector2(x, y)));
  const geo = new THREE.ExtrudeGeometry(forma, { depth: prof, bevelEnabled: false });
  geo.translate(0, 0, -prof / 2);
  return new THREE.Mesh(geo, material);
}

function flecha(color, largo = 2.4) {
  const g = new THREE.Group(), mat = new THREE.MeshStandardMaterial({ color, emissive: color, emissiveIntensity: 0.3 });
  const cuerpo = new THREE.Mesh(new THREE.CylinderGeometry(0.12, 0.12, largo, 12), mat);
  cuerpo.rotation.z = -Math.PI / 2; g.add(cuerpo);
  const punta = new THREE.Mesh(new THREE.ConeGeometry(0.32, 0.7, 16), mat);
  punta.rotation.z = -Math.PI / 2; punta.position.x = largo / 2 + 0.3; g.add(punta);
  return g;
}

export default function (ctx) {
  const { scene, camera, controls } = ctx;
  const { std, translucido, puntos, azar } = ctx.util;
  const r = azar(9);
  scene.background = new THREE.Color("#9fd0ef");
  controls.maxDistance = 45;
  scene.add(new THREE.HemisphereLight("#ffffff", "#553322", 1.3));
  const luz = new THREE.DirectionalLight("#ffffff", 2); luz.position.set(6, 12, 14); scene.add(luz);

  const matManto = std("#d9480f", { emissive: "#b4320a", emissiveIntensity: 0.35, roughness: 0.9 });
  const texOce = franjas("#3f4a5a", "#2b3340"), texCon = franjas("#8b6a43", "#6f5232");
  const matOce = std("#ffffff", { map: texOce, roughness: 0.9 }), matCon = std("#ffffff", { map: texCon, roughness: 0.9 });
  const matAgua = translucido("#2f7fd1", 0.55);
  const matMagma = new THREE.MeshBasicMaterial({ color: "#ff5a1f" });

  // ================= convergente (subducción) =================
  const conv = new THREE.Group(); scene.add(conv);
  const mantoC = new THREE.Mesh(new THREE.BoxGeometry(24, 8, PROF - 0.1), matManto); mantoC.position.y = -5.8; conv.add(mantoC);
  const tan = Math.tan(Math.PI / 6);
  const yLosa = (x) => -0.6 - (x + 1) * tan; // cara superior de la placa que se hunde
  const oceanica = prisma([[-12, -0.6], [-1, -0.6], [8, yLosa(8)], [7.4, yLosa(8) - 1.04], [-1.6, -1.8], [-12, -1.8]], matOce);
  conv.add(oceanica);
  const continente = new THREE.Group(); conv.add(continente);
  const bordeC = [[-0.7, yLosa(-0.7) + 0.02], [-0.7, 0.1], [1.5, 0.8], [12, 0.8], [12, -3.6], [4.6, -3.6]];
  const placaC = prisma(bordeC.concat([[4.6, yLosa(4.6)], [2, yLosa(2)]]), matCon); continente.add(placaC);
  const pasto = prisma([[1.5, 0.8], [12, 0.8], [12, 0.95], [1.5, 0.95]], std("#5f9c4a")); continente.add(pasto);
  const agua = new THREE.Mesh(new THREE.BoxGeometry(11.2, 1.3, PROF - 0.05), matAgua); agua.position.set(-6.4, 0.05, 0); conv.add(agua);
  // volcán en corte (medio cono) con chimenea y cámara magmática
  const volcan = new THREE.Group(); volcan.position.set(3.6, 0.9, PROF / 2); continente.add(volcan);
  const conoMat = std("#6b5a4a", { flatShading: true, side: THREE.DoubleSide });
  volcan.add(new THREE.Mesh(new THREE.ConeGeometry(2.4, 2.8, 24, 1, true, Math.PI / 2, Math.PI), conoMat).translateY(1.4));
  const caraV = prisma([[-2.4, 0], [2.4, 0], [0.35, 2.8], [-0.35, 2.8]], std("#7a6654"), 0.02); caraV.position.z = 0.01; volcan.add(caraV);
  const chimenea = prisma([[-0.18, -0.9], [0.18, -0.9], [0.22, 2.8], [-0.22, 2.8]], matMagma, 0.02); chimenea.position.z = 0.03; volcan.add(chimenea);
  const camara = new THREE.Mesh(new THREE.CircleGeometry(1, 32), matMagma);
  camara.scale.set(1.1, 0.55, 1); camara.position.set(3.8, -1.2, PROF / 2 + 0.03); continente.add(camara);
  for (const [x, z, h] of [[7.5, -0.5, 2.6], [9.6, -2, 2], [6, -2.6, 1.8]]) {
    const cerro = new THREE.Mesh(new THREE.ConeGeometry(h * 0.85, h, 7), std("#7b8a6a", { flatShading: true }));
    cerro.position.set(x, 0.95 + h / 2, z); continente.add(cerro);
    const nieve = new THREE.Mesh(new THREE.ConeGeometry(h * 0.85 * 0.28, h * 0.28, 7), std("#ffffff", { flatShading: true }));
    nieve.position.set(x, 0.95 + h * 0.86 + 0.01, z); continente.add(nieve);
  }
  const f1 = flecha("#22d3ee"); f1.position.set(-8, 1.3, PROF / 2 - 1); conv.add(f1);
  const f2 = flecha("#fbbf24", 1.8); f2.rotation.y = Math.PI; f2.position.set(10.5, 1.6, PROF / 2 - 1); conv.add(f2);
  // magma que sube desde la placa que se hunde
  const magma = puntos(60, "#ffb347", 0.32); conv.add(magma);
  const caminoMagma = new THREE.CatmullRomCurve3([[4.9, yLosa(4.9) + 0.1], [4.4, -2.4], [3.9, -1.3], [3.6, 0.2], [3.6, 2.6]]
    .map(([x, y]) => new THREE.Vector3(x, y, PROF / 2 + 0.08)));
  const uMag = Array.from({ length: 60 }, () => r());
  // erupción: ceniza y lava
  const ceniza = puntos(160, "#4b5563", 0.5), lava = puntos(70, "#ff7b22", 0.3);
  conv.add(ceniza); conv.add(lava);
  const crater = new THREE.Vector3(3.6, 3.7, PROF / 2 - 0.8);
  const partVel = (n) => Array.from({ length: n }, () => new THREE.Vector3());
  const vCen = partVel(160), vLav = partVel(70);
  const ocultar = (p) => { const a = p.geometry.attributes.position; for (let i = 0; i < a.count; i++) a.setXYZ(i, 0, -99, 0); a.needsUpdate = true; };
  ocultar(ceniza); ocultar(lava);
  // sismo
  const hipocentro = new THREE.Vector3(1.4, yLosa(1.4) - 0.2, PROF / 2 + 0.06);
  const ondas = [0, 1, 2].map(() => {
    const o = new THREE.Mesh(new THREE.RingGeometry(0.9, 1, 48), new THREE.MeshBasicMaterial({ color: "#fde047", transparent: true, opacity: 0 }));
    o.position.copy(hipocentro); conv.add(o); return o;
  });
  const estrella = new THREE.Mesh(new THREE.CircleGeometry(0.22, 5), new THREE.MeshBasicMaterial({ color: "#facc15" }));
  estrella.position.copy(hipocentro); conv.add(estrella);

  const etC = [
    ctx.etiqueta("Placa oceánica (Nazca)", new THREE.Vector3(-8, -1.2, PROF / 2), "Placa delgada y densa, bajo el océano. Avanza unos 7 cm al año hacia el continente."),
    ctx.etiqueta("Placa continental (Sudamericana)", new THREE.Vector3(8.5, -1.8, PROF / 2), "Placa gruesa y menos densa: sobre ella está Chile."),
    ctx.etiqueta("Fosa", new THREE.Vector3(-0.9, -0.4, PROF / 2), "Zanja muy profunda donde la placa oceánica empieza a hundirse (fosa de Atacama, más de 8.000 m)."),
    ctx.etiqueta("Subducción", new THREE.Vector3(5.5, yLosa(5.5) - 0.5, PROF / 2), "La placa oceánica se hunde bajo la continental y se derrite en el manto."),
    ctx.etiqueta("Manto", new THREE.Vector3(-6, -6, PROF / 2), "Roca caliente que fluye lentamente bajo las placas."),
    ctx.etiqueta("Magma", camara, "Roca fundida que sube y se acumula en la cámara magmática; cuando sale a la superficie se llama lava."),
    ctx.etiqueta("Volcán", new THREE.Vector3(3.6, 3.9, PROF / 2), "Por donde sale el magma: así se formaron los volcanes de la cordillera de los Andes."),
    ctx.etiqueta("Sismo", estrella, "Las placas se traban; cuando se liberan de golpe, la energía viaja en ondas y la tierra tiembla. Por eso Chile es tan sísmico."),
  ];

  // ================= divergente (dorsal) =================
  const div = new THREE.Group(); scene.add(div);
  const mantoD = new THREE.Mesh(new THREE.BoxGeometry(24, 8, PROF - 0.1), matManto); mantoD.position.y = -5.8; div.add(mantoD);
  const texIzq = franjas("#3f4a5a", "#2b3340"), texDer = franjas("#3f4a5a", "#2b3340");
  const izq = prisma([[-12, -0.6], [-0.35, -0.3], [-0.35, -1.8], [-12, -1.8]], std("#ffffff", { map: texIzq }));
  const der = prisma([[0.35, -0.3], [12, -0.6], [12, -1.8], [0.35, -1.8]], std("#ffffff", { map: texDer }));
  div.add(izq, der);
  const grieta = prisma([[-0.36, -0.3], [0.36, -0.3], [0.36, -1.8], [-0.36, -1.8]], matMagma.clone()); div.add(grieta);
  const aguaD = new THREE.Mesh(new THREE.BoxGeometry(24, 1.6, PROF - 0.05), matAgua); aguaD.position.y = 0.2; div.add(aguaD);
  const fI = flecha("#22d3ee"); fI.rotation.y = Math.PI; fI.position.set(-5, 1.4, PROF / 2 - 1); div.add(fI);
  const fD = flecha("#22d3ee"); fD.position.set(5, 1.4, PROF / 2 - 1); div.add(fD);
  const convD = puntos(120, "#ffd2a6", 0.25); div.add(convD);
  const uConv = Array.from({ length: 120 }, (_, i) => i / 120);
  const etD = [
    ctx.etiqueta("Dorsal oceánica", new THREE.Vector3(0, -0.2, PROF / 2), "Cordillera submarina donde las placas se separan y el magma forma nuevo fondo marino."),
    ctx.etiqueta("Nuevo fondo marino", new THREE.Vector3(-4, -1.2, PROF / 2), "La roca recién enfriada se aleja a ambos lados: el océano se ensancha unos centímetros al año."),
    ctx.etiqueta("Corrientes del manto", new THREE.Vector3(5, -5, PROF / 2), "El manto caliente sube bajo la dorsal y separa las placas."),
  ];

  // ================= transformante (falla) =================
  const tra = new THREE.Group(); scene.add(tra);
  const bloque = (z) => {
    const g = new THREE.Group(); g.position.z = z; tra.add(g);
    const b = new THREE.Mesh(new THREE.BoxGeometry(22, 3.6, PROF / 2 - 0.05), std("#8b6a43")); b.position.y = -1; g.add(b);
    const p = new THREE.Mesh(new THREE.BoxGeometry(22, 0.15, PROF / 2 - 0.05), std("#5f9c4a")); p.position.y = 0.85; g.add(p);
    const camino = new THREE.Mesh(new THREE.BoxGeometry(1.2, 0.06, PROF / 2 - 0.05), std("#374151")); camino.position.y = 0.95; g.add(camino);
    const linea = new THREE.Mesh(new THREE.BoxGeometry(0.12, 0.07, PROF / 2 - 0.05), new THREE.MeshBasicMaterial({ color: "#fde047" })); linea.position.y = 0.97; g.add(linea);
    for (let i = 0; i < 5; i++) {
      const arbol = new THREE.Mesh(new THREE.ConeGeometry(0.35, 1, 6), std("#2f7d32"));
      arbol.position.set(-9 + r() * 18, 1.4, (r() - 0.5) * (PROF / 2 - 1)); g.add(arbol);
    }
    return g;
  };
  const bN = bloque(-PROF / 4 - 0.03), bS = bloque(PROF / 4 + 0.03);
  const mantoT = new THREE.Mesh(new THREE.BoxGeometry(22, 4, PROF), matManto); mantoT.position.y = -4.8; tra.add(mantoT);
  const fN = flecha("#22d3ee"); fN.position.set(-7, 2.2, -PROF / 4); tra.add(fN);
  const fS = flecha("#22d3ee"); fS.rotation.y = Math.PI; fS.position.set(7, 2.2, PROF / 4); tra.add(fS);
  const ondaT = new THREE.Mesh(new THREE.RingGeometry(0.9, 1, 48), new THREE.MeshBasicMaterial({ color: "#fde047", transparent: true, opacity: 0, side: THREE.DoubleSide }));
  ondaT.rotation.x = -Math.PI / 2; ondaT.position.y = 1.05; tra.add(ondaT);
  const etT = [
    ctx.etiqueta("Falla transformante", new THREE.Vector3(9, 1, 0), "Dos placas se deslizan en sentidos opuestos, una al lado de la otra (como la falla de San Andrés, en California)."),
    ctx.etiqueta("Sismo", ondaT, "La falla se traba; cuando la tensión se libera, las placas se mueven de golpe y el camino queda desplazado."),
  ];

  // ================= modos =================
  const textos = {
    conv: "<b>Borde convergente:</b> la placa de Nazca se hunde bajo la Sudamericana (subducción). Al hundirse se derrite y forma magma que alimenta los volcanes; el roce entre placas acumula energía que se libera en sismos y levanta la cordillera de los Andes.",
    div: "<b>Borde divergente:</b> dos placas se separan; el magma sube por la grieta, se enfría y forma nuevo fondo marino en una dorsal oceánica (por ejemplo, en el centro del océano Atlántico o en Islandia).",
    tra: "<b>Borde transformante:</b> dos placas se deslizan una al lado de la otra. Se traban, acumulan tensión y se mueven de golpe: un sismo que deja desplazados caminos y cercos.",
  };
  const vistas = {
    conv: [[2, 4, 21], [1, -1.5, 0]], div: [[0, 6, 27], [0, -2.5, 0]], tra: [[4, 13, 15], [0, 0, 0]],
  };
  let modo = "conv";
  const grupos = { conv, div, tra }, etiquetas = { conv: etC, div: etD, tra: etT };
  const elegir = (m) => {
    modo = m;
    for (const k in grupos) { grupos[k].visible = k === m; etiquetas[k].forEach((e) => { e.mostrarSi = () => modo === k; }); }
    camera.position.set(...vistas[m][0]); controls.target.set(...vistas[m][1]);
    ctx.destacar(null); ctx.mostrar(textos[m]);
  };
  ctx.opciones([["Convergente (Chile)", "conv"], ["Divergente", "div"], ["Transformante", "tra"]], elegir);
  elegir("conv");

  let proxSismo = 4, tSismo = -10, proxErup = 2, tErup = -10, tensionT = 0, tSismoT = -10;
  const avanceT = { n: 0, s: 0 };
  return {
    alVolver() { elegir(modo); },
    actualizar(t, dt) {
      if (!dt) return;
      // --- convergente ---
      texOce.offset.x -= dt * 0.12; texCon.offset.x += dt * 0.03;
      const pm = magma.geometry.attributes.position;
      for (let i = 0; i < pm.count; i++) {
        uMag[i] = (uMag[i] + dt * 0.08 * (0.7 + (i % 4) * 0.1)) % 1;
        const p = caminoMagma.getPointAt(uMag[i]); pm.setXYZ(i, p.x + Math.sin(i + t) * 0.06, p.y, p.z);
      }
      pm.needsUpdate = true;
      if (t > proxErup) {
        tErup = t; proxErup = t + 9;
        vCen.forEach((v) => v.set((r() - 0.5) * 1.6, 3 + r() * 3, (r() - 0.5) * 1.6));
        vLav.forEach((v) => v.set((r() - 0.5) * 2.6, 2.5 + r() * 2.5, (r() - 0.5) * 2.6));
        for (const [p, vs] of [[ceniza, vCen], [lava, vLav]]) {
          const a = p.geometry.attributes.position;
          for (let i = 0; i < a.count; i++) a.setXYZ(i, crater.x, crater.y - r() * 0.3, crater.z);
          p.userData.salida = vs.map((_, i) => r() * 2.5);
        }
      }
      const te = t - tErup;
      for (const [p, vs, g] of [[ceniza, vCen, -0.6], [lava, vLav, -6]]) {
        const a = p.geometry.attributes.position;
        if (te > 6) { if (a.getY(0) > -50) ocultar(p); continue; }
        for (let i = 0; i < a.count; i++) {
          if (te < p.userData.salida[i]) continue;
          vs[i].y += g * dt;
          let x = a.getX(i) + vs[i].x * dt, y = a.getY(i) + vs[i].y * dt, z = a.getZ(i) + vs[i].z * dt;
          if (y < 1) { y = -99; vs[i].set(0, 0, 0); }
          if (p === ceniza) { vs[i].x += dt * 0.6; }
          a.setXYZ(i, x, y, z);
        }
        a.needsUpdate = true;
      }
      if (t > proxSismo) { tSismo = t; proxSismo = t + 7; }
      const ts = t - tSismo;
      continente.position.set(ts < 1.2 ? (r() - 0.5) * 0.12 * (1.2 - ts) : 0, ts < 1.2 ? (r() - 0.5) * 0.08 * (1.2 - ts) : 0, 0);
      ondas.forEach((o, i) => {
        const u = ts - i * 0.35;
        o.material.opacity = u > 0 && u < 2 ? 0.9 * (1 - u / 2) : 0;
        o.scale.setScalar(0.2 + Math.max(0, u) * 3);
      });
      estrella.scale.setScalar(ts < 2 ? 1 + Math.sin(ts * 12) * 0.3 : 1);

      // --- divergente ---
      texIzq.offset.x += dt * 0.1; texDer.offset.x -= dt * 0.1;
      const pd = convD.geometry.attributes.position;
      for (let i = 0; i < pd.count; i++) {
        uConv[i] = (uConv[i] + dt * 0.04) % 1;
        const lado = i % 2 ? 1 : -1, a = uConv[i] * Math.PI * 2;
        pd.setXYZ(i, lado * (4.5 - Math.cos(a) * 3.8), -5.6 + Math.sin(a) * 2.9 * lado * lado, PROF / 2 + 0.05);
      }
      pd.needsUpdate = true;
      grieta.material.color.setHSL(0.05, 1, 0.5 + Math.sin(t * 3) * 0.08);

      // --- transformante: se traba, acumula tensión y se libera de golpe ---
      tensionT += dt;
      if (tensionT > 5) {
        tensionT = 0; tSismoT = t;
        avanceT.n += 0.7; avanceT.s -= 0.7;
        if (avanceT.n > 3.5) { avanceT.n = 0; avanceT.s = 0; }
      }
      const tt = t - tSismoT, sac = tt < 1 ? (r() - 0.5) * 0.15 * (1 - tt) : 0;
      bN.position.x = avanceT.n + sac; bS.position.x = avanceT.s - sac;
      ondaT.material.opacity = tt < 1.6 ? 0.9 * (1 - tt / 1.6) : 0; ondaT.scale.setScalar(0.2 + tt * 4);
    },
  };
}
