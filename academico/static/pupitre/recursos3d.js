// Recursos 3D animados para los OA de Ciencias Naturales (Pupitre).
// Propiedad de Javier Álvarez Flores.
// Las escenas se arman con geometría simple en el navegador: no hay modelos ni videos que descargar.
import * as THREE from "three";
import { OrbitControls } from "three/addons/OrbitControls.js";

// ---------- utilidades ----------
function azar(semilla) {
  return function () {
    semilla |= 0; semilla = (semilla + 0x6d2b79f5) | 0;
    let t = Math.imul(semilla ^ (semilla >>> 15), 1 | semilla);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function texturaPunto() {
  const c = document.createElement("canvas"); c.width = c.height = 64;
  const g = c.getContext("2d"), r = g.createRadialGradient(32, 32, 0, 32, 32, 32);
  r.addColorStop(0, "rgba(255,255,255,1)"); r.addColorStop(0.5, "rgba(255,255,255,.8)"); r.addColorStop(1, "rgba(255,255,255,0)");
  g.fillStyle = r; g.fillRect(0, 0, 64, 64);
  return new THREE.CanvasTexture(c);
}

function puntos(n, color, tam) {
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(n * 3), 3));
  const mat = new THREE.PointsMaterial({ color, size: tam, map: texturaPunto(), transparent: true, depthWrite: false });
  const p = new THREE.Points(geo, mat); p.frustumCulled = false;
  return p;
}

const std = (color, extra = {}) => new THREE.MeshStandardMaterial({ color, roughness: 0.6, ...extra });
const translucido = (color, opacity, extra = {}) =>
  std(color, { transparent: true, opacity, depthWrite: false, side: THREE.DoubleSide, ...extra });

export const util = { azar, texturaPunto, puntos, std, translucido };

function visibleReal(o) {
  for (; o; o = o.parent) if (!o.visible) return false;
  return true;
}

// ---------- marco común ----------
export function iniciar(slug, cont, escenaExterna) {
  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  cont.appendChild(renderer.domElement);
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 1000);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  const panel = document.getElementById("panel");
  const textoInicial = panel.innerHTML;
  const etiquetas = [];

  const ctx = {
    scene, camera, controls, panel,
    mostrar(html) { panel.innerHTML = html; },
    restaurarTexto() { panel.innerHTML = textoInicial; },
    etiqueta(texto, objeto, info, alto = 0) {
      const div = document.createElement("div");
      div.className = "etiqueta"; div.textContent = texto;
      if (info) div.title = "Clic para ver su función";
      div.addEventListener("pointerenter", () => { ctx.sobreEtiqueta = true; });
      div.addEventListener("pointerleave", () => { ctx.sobreEtiqueta = false; });
      div.addEventListener("click", () => {
        etiquetas.forEach((e) => e.div.classList.remove("destacada"));
        div.classList.add("destacada");
        if (info) ctx.mostrar(`<b>${texto}:</b> ${info}`);
      });
      document.body.appendChild(div);
      const e = { div, objeto, alto, texto, mostrarSi: null };
      etiquetas.push(e);
      return e;
    },
    util,
    quitarEtiqueta(e) { e.div.remove(); const i = etiquetas.indexOf(e); if (i >= 0) etiquetas.splice(i, 1); },
    destacar(e) { etiquetas.forEach((x) => x.div.classList.toggle("destacada", x === e)); },
    // panel de controles a la izquierda (deslizadores y opciones de cada escena)
    controles() {
      let c = document.getElementById("controles");
      if (!c) { c = document.createElement("div"); c.id = "controles"; c.className = "controles"; document.body.appendChild(c); }
      return c;
    },
    deslizador(texto, min, max, paso, valor, alCambiar, formato = (x) => x) {
      const caja = document.createElement("label"); caja.className = "deslizador";
      const tit = document.createElement("span"), inp = document.createElement("input");
      inp.type = "range"; inp.min = min; inp.max = max; inp.step = paso; inp.value = valor;
      const pintar = () => { tit.innerHTML = `${texto}: <b>${formato(Number(inp.value))}</b>`; };
      inp.addEventListener("input", () => { pintar(); alCambiar(Number(inp.value)); });
      pintar(); caja.append(tit, inp); ctx.controles().appendChild(caja);
      return { fijar(x) { inp.value = x; pintar(); }, get valor() { return Number(inp.value); } };
    },
    opciones(lista, alElegir, inicial = 0) {  // grupo de botones excluyentes en el panel de controles
      const g = document.createElement("div"); g.className = "opciones";
      const bs = lista.map(([html, valor], i) => {
        const b = document.createElement("button"); b.innerHTML = html;
        b.addEventListener("click", () => { bs.forEach((x) => x.classList.toggle("activo", x === b)); alElegir(valor, i); });
        g.appendChild(b); return b;
      });
      ctx.controles().appendChild(g);
      if (inicial !== null) { bs[inicial].classList.add("activo"); }
      return { elegir(i) { bs[i].click(); }, botones: bs };
    },
    // lienzo 2D sobre la escena (gráficos)
    lienzo(ancho, alto, posicion = "derecha") {
      const c = document.createElement("canvas"), r = Math.min(window.devicePixelRatio, 2);
      c.width = ancho * r; c.height = alto * r; c.className = "grafico " + posicion;
      c.style.width = ancho + "px"; c.style.height = alto + "px";
      document.body.appendChild(c);
      const g = c.getContext("2d"); g.scale(r, r);
      return { canvas: c, g, ancho, alto };
    },
    boton(html, alHacerClic) {
      const b = document.createElement("button");
      b.innerHTML = html; b.addEventListener("click", () => alHacerClic(b));
      const barra = document.getElementById("botones");
      barra.insertBefore(b, barra.firstChild);
      return b;
    },
  };

  const escena = (escenaExterna || ESCENAS[slug])(ctx);
  const inicio = { pos: camera.position.clone(), obj: controls.target.clone() };
  controls.update();

  function ajustar() {
    const w = cont.clientWidth || window.innerWidth, h = cont.clientHeight || window.innerHeight;
    renderer.setSize(w, h); camera.aspect = w / h; camera.updateProjectionMatrix();
  }
  window.addEventListener("resize", ajustar); ajustar();

  let pausado = false, t = 0;
  const reloj = new THREE.Clock();
  const bPausa = document.getElementById("pausa");
  bPausa.addEventListener("click", () => {
    pausado = !pausado;
    bPausa.innerHTML = pausado ? '<i class="bi bi-play-fill"></i> Seguir' : '<i class="bi bi-pause-fill"></i> Pausa';
    if (escena.alPausar) escena.alPausar(pausado);
  });
  document.getElementById("vista").addEventListener("click", () => {
    if (escena.alVolver) escena.alVolver();
    camera.position.copy(inicio.pos); controls.target.copy(inicio.obj);
  });
  const bCompleta = document.getElementById("completa");
  if (bCompleta) bCompleta.addEventListener("click", () =>
    document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen());

  const v = new THREE.Vector3();
  renderer.setAnimationLoop(() => {
    const dt = Math.min(reloj.getDelta(), 0.1);
    if (!pausado) t += dt;
    escena.actualizar(t, pausado ? 0 : dt);
    controls.update();
    renderer.render(scene, camera);
    const w = renderer.domElement.clientWidth, h = renderer.domElement.clientHeight;
    for (const e of etiquetas) {
      if (e.objeto.isVector3) v.copy(e.objeto); else e.objeto.getWorldPosition(v);
      v.y += e.alto;
      v.project(camera);
      const ver = v.z < 1 && Math.abs(v.x) < 1.1 && Math.abs(v.y) < 1.1 && (e.objeto.isVector3 || visibleReal(e.objeto))
        && (!e.mostrarSi || e.mostrarSi());
      e.div.style.display = ver ? "" : "none";
      if (ver) e.div.style.transform = `translate(${(v.x + 1) / 2 * w}px, ${(1 - v.y) / 2 * h}px) translate(-50%, -130%)`;
    }
  });
}

// ---------- escenas ----------
const ESCENAS = {
  // Ciencias Naturales 2° básico OA 11 (y OA 9)
  "ciclo-del-agua"(ctx) {
    const { scene, camera, controls } = ctx;
    scene.background = new THREE.Color("#8ec9f0");
    scene.fog = new THREE.Fog("#8ec9f0", 40, 90);
    camera.position.set(0, 9, 23); controls.target.set(0, 2.5, 0);
    controls.maxPolarAngle = Math.PI * 0.49; controls.minDistance = 8; controls.maxDistance = 45;
    scene.add(new THREE.HemisphereLight("#ffffff", "#5b7a4a", 1.2));
    const luz = new THREE.DirectionalLight("#fff6d8", 2.2); luz.position.set(-10, 12, 6); scene.add(luz);

    // mar con olas
    const marGeo = new THREE.PlaneGeometry(13, 12, 40, 36); marGeo.rotateX(-Math.PI / 2);
    const mar = new THREE.Mesh(marGeo, std("#1f6fc5", { roughness: 0.25, metalness: 0.1 }));
    mar.position.set(-6.5, 0.15, 0); scene.add(mar);
    const marBase = marGeo.attributes.position.array.slice();
    const fondoMar = new THREE.Mesh(new THREE.BoxGeometry(13, 0.6, 12), std("#174f8a"));
    fondoMar.position.set(-6.5, -0.2, 0); scene.add(fondoMar);

    // tierra (con corte frontal para ver el agua subterránea) y cordillera
    const suelo = new THREE.Mesh(new THREE.BoxGeometry(13, 0.8, 12), [
      std("#8b6a43"), std("#8b6a43"), std("#5fa04e"), std("#8b6a43"), std("#9a7a50"), std("#8b6a43")]);
    suelo.position.set(6.5, 0.2, 0); scene.add(suelo);
    const cerros = new THREE.Group(); scene.add(cerros);
    const cerro = (x, z, h, r) => {
      const m = new THREE.Mesh(new THREE.ConeGeometry(r, h, 7), std("#6b7c5a", { flatShading: true }));
      m.position.set(x, 0.6 + h / 2, z); cerros.add(m);
      const nieve = new THREE.Mesh(new THREE.ConeGeometry(r * 0.32, h * 0.32, 7), std("#ffffff", { flatShading: true }));
      nieve.position.set(x, 0.6 + h * 0.84 + 0.02, z); cerros.add(nieve);
      return m;
    };
    const cumbre = cerro(8.5, -2.5, 7, 3.2); cerro(11, 1, 4.5, 2.2); cerro(5.5, -4, 4, 2);
    // árboles
    const r = azar(7);
    for (let i = 0; i < 14; i++) {
      const x = 1.5 + r() * 10, z = 1.5 + r() * 4;
      const copa = new THREE.Mesh(new THREE.ConeGeometry(0.35, 1, 6), std("#2f7d32"));
      copa.position.set(x, 1.25, z); scene.add(copa);
    }

    // río desde la cordillera al mar
    const curva = new THREE.CatmullRomCurve3([
      new THREE.Vector3(7.2, 1.6, -0.6), new THREE.Vector3(6, 0.66, 1.2), new THREE.Vector3(4, 0.64, 0.4),
      new THREE.Vector3(2, 0.64, 2.2), new THREE.Vector3(0.3, 0.5, 1.6), new THREE.Vector3(-1.2, 0.2, 1.8)]);
    const rio = new THREE.Mesh(new THREE.TubeGeometry(curva, 80, 0.22, 8), std("#2b86d9", { roughness: 0.2 }));
    rio.scale.y = 0.5; rio.position.y = 0.33; scene.add(rio);

    // Sol
    const sol = new THREE.Mesh(new THREE.SphereGeometry(1.4, 32, 16), new THREE.MeshBasicMaterial({ color: "#ffd84a" }));
    sol.position.set(-10, 8.2, -6); scene.add(sol);
    const halo = new THREE.Sprite(new THREE.SpriteMaterial({ map: texturaPunto(), color: "#ffe680", transparent: true, opacity: 0.6, depthWrite: false }));
    halo.scale.set(6, 6, 1); sol.add(halo);

    // nube
    const nube = new THREE.Group(); scene.add(nube);
    const matNube = std("#ffffff", { roughness: 1 });
    [[0, 0, 0, 1.2], [1.2, 0.2, 0.2, 1], [-1.2, 0.1, -0.1, 0.95], [0.5, 0.7, -0.3, 0.9], [-0.5, 0.6, 0.4, 0.85], [2.1, -0.1, 0, 0.7], [-2, -0.1, 0.2, 0.7]]
      .forEach(([x, y, z, s]) => { const b = new THREE.Mesh(new THREE.SphereGeometry(s, 16, 12), matNube); b.position.set(x, y, z); nube.add(b); });

    // partículas: vapor, lluvia, escorrentía e infiltración
    const vapor = puntos(140, "#ffffff", 0.35); scene.add(vapor);
    const lluvia = puntos(220, "#1d5fbf", 0.22); scene.add(lluvia);
    const corriente = puntos(70, "#bfe3ff", 0.3); scene.add(corriente);
    const subte = puntos(40, "#3fa0ff", 0.3); scene.add(subte);
    const pv = vapor.geometry.attributes.position, pl = lluvia.geometry.attributes.position;
    const pc = corriente.geometry.attributes.position, ps = subte.geometry.attributes.position;
    for (let i = 0; i < pv.count; i++) pv.setXYZ(i, -11 + r() * 9, 0.3 + r() * 6, -4 + r() * 8);
    for (let i = 0; i < pl.count; i++) pl.setXYZ(i, 0, -50, 0);
    const uCorr = Array.from({ length: pc.count }, () => r());
    const uSub = Array.from({ length: ps.count }, () => r());
    const caminoSub = new THREE.CatmullRomCurve3([
      new THREE.Vector3(9, 0.55, 6.05), new THREE.Vector3(7, 0.25, 6.05), new THREE.Vector3(3, 0.0, 6.05),
      new THREE.Vector3(0.2, -0.05, 6.05), new THREE.Vector3(-0.8, 0.0, 6.05)]);

    // etiquetas y fases
    const eSol = ctx.etiqueta("Sol", sol, "Su calor evapora el agua de mares, lagos y ríos.", 1.6);
    const eEva = ctx.etiqueta("Evaporación", new THREE.Vector3(-6.5, 3.2, 0), "El agua líquida se calienta y sube como vapor.");
    const eCon = ctx.etiqueta("Condensación", nube, "El vapor se enfría en lo alto y forma gotitas: las nubes.", 1.6);
    const ePre = ctx.etiqueta("Precipitación", new THREE.Vector3(7, 3.4, 0.8), "Las gotas crecen y caen como lluvia, nieve o granizo.");
    const eEsc = ctx.etiqueta("Escorrentía", curva.getPointAt(0.55), "El agua corre por la superficie en ríos y vuelve al mar.");
    const eInf = ctx.etiqueta("Infiltración", new THREE.Vector3(4, 0.2, 6.1), "Parte del agua entra al suelo y forma napas subterráneas.");
    const fases = [
      { e: eEva, txt: "<b>1. Evaporación.</b> El Sol calienta el agua del mar; esta se transforma en vapor y sube." },
      { e: eCon, txt: "<b>2. Condensación.</b> En lo alto hace frío: el vapor se convierte en gotitas y forma nubes que el viento lleva hacia la cordillera." },
      { e: ePre, txt: "<b>3. Precipitación.</b> Las gotas se juntan, pesan más y caen como lluvia; en las cumbres, como nieve." },
      { e: eEsc, txt: "<b>4. Escorrentía e infiltración.</b> El agua baja por los ríos hasta el mar y parte se filtra bajo tierra. ¡Y el ciclo vuelve a empezar!" },
    ];
    void eSol; void eInf; void cumbre;
    const DUR = 6, CICLO = DUR * fases.length;
    let faseActual = -1;
    const gris = new THREE.Color("#8a94a6"), blanco = new THREE.Color("#ffffff");

    return {
      actualizar(t, dt) {
        const tc = t % CICLO, f = Math.floor(tc / DUR), u = (tc % DUR) / DUR;
        if (f !== faseActual) { faseActual = f; ctx.destacar(fases[f].e); ctx.mostrar(fases[f].txt); }
        // olas
        const a = marGeo.attributes.position;
        for (let i = 0; i < a.count; i++) {
          const x = marBase[i * 3], z = marBase[i * 3 + 2];
          a.setY(i, Math.sin(x * 1.3 + t * 1.6) * 0.06 + Math.cos(z * 1.7 + t * 1.2) * 0.05);
        }
        a.needsUpdate = true;
        halo.material.opacity = 0.5 + Math.sin(t * 2) * 0.12;
        // nube: se forma sobre el mar, viaja a la cordillera, llueve y se disipa
        let x = -5, s = 0.55, oscuro = 0;
        if (f === 0) { s = 0.45 + u * 0.25; }
        else if (f === 1) { x = -5 + 12 * u * u * (3 - 2 * u); s = 0.7 + u * 0.55; oscuro = u * 0.6; }
        else if (f === 2) { x = 7; s = 1.25 - u * 0.15; oscuro = 0.6 + Math.sin(u * Math.PI) * 0.3; }
        else { x = 7 - 12 * u; s = 1.1 - u * 0.65; oscuro = 0.6 * (1 - u); }
        nube.position.set(x, 8, -0.6 + Math.sin(t * 0.7) * 0.3); nube.scale.setScalar(s);
        matNube.color.copy(blanco).lerp(gris, oscuro);
        // vapor (más intenso en la evaporación)
        const vel = f === 0 ? 2.2 : 1.1;
        vapor.material.opacity = f === 0 || f === 1 ? 0.85 : 0.35;
        for (let i = 0; i < pv.count; i++) {
          let y = pv.getY(i) + dt * vel * (0.6 + (i % 5) * 0.12);
          let px = pv.getX(i) + Math.sin(t * 2 + i) * dt * 0.3;
          if (y > 7.2) { y = 0.3; px = -11 + r() * 9; pv.setZ(i, -4 + r() * 8); }
          pv.setXY(i, px, y);
        }
        pv.needsUpdate = true;
        // lluvia sólo con la nube sobre la cordillera
        const llueve = f === 2;
        for (let i = 0; i < pl.count; i++) {
          let y = pl.getY(i);
          if (y < 0.7) {
            if (llueve && r() < 0.25) pl.setXYZ(i, x - 2.6 * s + r() * 5.2 * s, 7.4 + r() * 0.6, -1.8 + r() * 2.4);
            else { pl.setY(i, -50); continue; }
          } else pl.setY(i, y - dt * 9);
        }
        pl.needsUpdate = true;
        // ríos y napas (más caudal en la última fase)
        const caudal = f === 3 ? 0.16 : f === 2 ? 0.1 : 0.05;
        corriente.material.opacity = f >= 2 ? 0.95 : 0.5;
        for (let i = 0; i < pc.count; i++) {
          uCorr[i] = (uCorr[i] + dt * caudal * (0.8 + (i % 3) * 0.15)) % 1;
          const p = curva.getPointAt(uCorr[i]);
          pc.setXYZ(i, p.x, p.y * 0.5 + 0.48, p.z + Math.sin(i * 3.1) * 0.08);
        }
        pc.needsUpdate = true;
        subte.material.opacity = f === 3 ? 1 : 0.4;
        for (let i = 0; i < ps.count; i++) {
          uSub[i] = (uSub[i] + dt * caudal * 0.6) % 1;
          const p = caminoSub.getPointAt(uSub[i]);
          ps.setXYZ(i, p.x, p.y + Math.sin(i * 1.7) * 0.12, p.z);
        }
        ps.needsUpdate = true;
      },
    };
  },

  // Ciencias Naturales 3° básico OA 11 y OA 12 (y 1° básico OA 11)
  "sistema-solar"(ctx) {
    const { scene, camera, controls } = ctx;
    scene.background = new THREE.Color("#02040a");
    camera.position.set(0, 26, 44); controls.target.set(0, 0, 0);
    controls.minDistance = 3; controls.maxDistance = 120;
    scene.add(new THREE.AmbientLight("#ffffff", 0.18));
    const luz = new THREE.PointLight("#fff3d6", 3, 0, 0); scene.add(luz);
    const r = azar(11);

    // estrellas de fondo
    const estrellas = puntos(1500, "#ffffff", 0.6); scene.add(estrellas);
    const pe = estrellas.geometry.attributes.position;
    for (let i = 0; i < pe.count; i++) {
      const v = new THREE.Vector3(r() - 0.5, r() - 0.5, r() - 0.5).normalize().multiplyScalar(250 + r() * 100);
      pe.setXYZ(i, v.x, v.y, v.z);
    }

    const sol = new THREE.Mesh(new THREE.SphereGeometry(3, 48, 24), new THREE.MeshBasicMaterial({ color: "#ffc933" }));
    scene.add(sol);
    const halo = new THREE.Sprite(new THREE.SpriteMaterial({ map: texturaPunto(), color: "#ffb52e", transparent: true, opacity: 0.7, depthWrite: false }));
    halo.scale.set(13, 13, 1); sol.add(halo);
    ctx.etiqueta("Sol", sol, "Es una estrella: produce luz y calor. Es mucho más grande que todos los planetas juntos.", 3.4);

    const textura = (dibujar) => {
      const c = document.createElement("canvas"); c.width = 256; c.height = 128;
      dibujar(c.getContext("2d")); const tx = new THREE.CanvasTexture(c); tx.colorSpace = THREE.SRGBColorSpace; return tx;
    };
    const tierraTx = textura((g) => {
      g.fillStyle = "#1e5bb8"; g.fillRect(0, 0, 256, 128);
      const rr = azar(3);
      for (let i = 0; i < 26; i++) {
        g.fillStyle = rr() < 0.7 ? "#3f9b4a" : "#b59a62";
        g.beginPath(); g.ellipse(rr() * 256, 20 + rr() * 88, 8 + rr() * 22, 5 + rr() * 14, rr() * 3, 0, 7); g.fill();
      }
      g.fillStyle = "#f4f8ff"; g.fillRect(0, 0, 256, 9); g.fillRect(0, 119, 256, 9);
    });
    const bandas = (colores) => textura((g) => {
      for (let y = 0; y < 128; y += 8) { g.fillStyle = colores[(y / 8) % colores.length]; g.fillRect(0, y, 256, 8); }
    });

    const datos = [
      ["Mercurio", 0.35, 5.5, 0.24, "#a3a3a3", "El planeta más pequeño y el más cercano al Sol. Su año dura 88 días."],
      ["Venus", 0.6, 7.5, 0.62, "#e3c27a", "El planeta más caliente: sus nubes atrapan el calor. Se ve brillante al atardecer."],
      ["Tierra", 0.65, 10, 1, tierraTx, "Nuestro planeta: tiene agua líquida y vida. Gira sobre su eje en 1 día y alrededor del Sol en 1 año (365 días)."],
      ["Marte", 0.45, 12.5, 1.88, "#c1440e", "El planeta rojo, por el óxido de hierro de su suelo. Tiene dos lunas pequeñas."],
      ["Júpiter", 1.6, 17, 11.86, bandas(["#d8b48a", "#c58f5d", "#e8d2b0", "#b9794a", "#efe0c4"]), "El planeta más grande: es gaseoso y tiene una gran tormenta (la Gran Mancha Roja)."],
      ["Saturno", 1.3, 22, 29.46, bandas(["#e8d7a8", "#d6bf86", "#efe3bf"]), "Planeta gaseoso famoso por sus anillos de hielo y roca."],
      ["Urano", 0.9, 26.5, 84, "#9fe3ec", "Planeta helado que gira «acostado», muy inclinado sobre su eje."],
      ["Neptuno", 0.85, 30, 164.8, "#4466e0", "El planeta más lejano: frío y con los vientos más fuertes del Sistema Solar."],
    ];
    const planetas = [];
    let tierra = null;
    for (const [nombre, radio, dist, periodo, color, info] of datos) {
      const orbita = new THREE.LineLoop(
        new THREE.BufferGeometry().setFromPoints(Array.from({ length: 160 }, (_, i) =>
          new THREE.Vector3(Math.cos(i / 160 * Math.PI * 2) * dist, 0, Math.sin(i / 160 * Math.PI * 2) * dist))),
        new THREE.LineBasicMaterial({ color: "#5b6b8c", transparent: true, opacity: 0.45 }));
      scene.add(orbita);
      const pivote = new THREE.Group(); pivote.position.x = dist;
      const mat = typeof color === "string" ? std(color, { roughness: 0.9 }) : std("#ffffff", { map: color, roughness: 0.9 });
      const esfera = new THREE.Mesh(new THREE.SphereGeometry(radio, 32, 16), mat);
      pivote.add(esfera);
      const angulo = r() * Math.PI * 2;
      const p = { nombre, pivote, esfera, dist, w: 0.55 / Math.pow(periodo, 0.55), a: angulo };
      if (nombre === "Saturno") {
        const anillo = new THREE.Mesh(new THREE.RingGeometry(radio * 1.3, radio * 2.2, 64),
          std("#d9c79a", { side: THREE.DoubleSide, transparent: true, opacity: 0.75 }));
        anillo.rotation.x = -Math.PI / 2 + 0.45; pivote.add(anillo);
      }
      if (nombre === "Tierra") {
        pivote.rotation.z = THREE.MathUtils.degToRad(23.4);
        const luna = new THREE.Mesh(new THREE.SphereGeometry(0.18, 16, 8), std("#cfcfcf"));
        const brazo = new THREE.Group(); brazo.add(luna); luna.position.x = 1.3;
        const centro = new THREE.Group(); centro.add(brazo); scene.add(centro);
        p.luna = { centro, brazo }; tierra = p;
        ctx.etiqueta("Luna", luna, "Satélite natural de la Tierra: da una vuelta a nuestro planeta en unos 27 días.", 0.35);
        // eje de rotación
        const eje = new THREE.Mesh(new THREE.CylinderGeometry(0.025, 0.025, 2.1, 6), new THREE.MeshBasicMaterial({ color: "#ffffff" }));
        pivote.add(eje);
      }
      scene.add(pivote);
      ctx.etiqueta(nombre, esfera, info, radio + 0.25);
      planetas.push(p);
    }

    // seguir a la Tierra para ver rotación (día y noche) y traslación (año)
    let siguiendo = false;
    const antes = new THREE.Vector3(), ahora = new THREE.Vector3();
    const bSeguir = ctx.boton('<i class="bi bi-globe-americas"></i> Seguir la Tierra', (b) => {
      siguiendo = !siguiendo; b.classList.toggle("activo", siguiendo);
      if (siguiendo) {
        tierra.pivote.getWorldPosition(antes);
        controls.target.copy(antes);
        camera.position.copy(antes).add(new THREE.Vector3(2.5, 2.2, 5.5));
        ctx.mostrar("<b>Rotación:</b> la Tierra gira sobre su eje inclinado; la mitad que mira al Sol tiene día y la otra, noche (1 vuelta = 1 día). <b>Traslación:</b> al mismo tiempo viaja alrededor del Sol (1 vuelta = 1 año).");
      } else ctx.restaurarTexto();
    });

    return {
      alVolver() { if (siguiendo) bSeguir.click(); },
      actualizar(t, dt) {
        halo.material.opacity = 0.6 + Math.sin(t * 1.5) * 0.08;
        sol.rotation.y += dt * 0.1;
        for (const p of planetas) {
          p.a += dt * p.w * 0.9;
          p.pivote.position.set(Math.cos(p.a) * p.dist, 0, -Math.sin(p.a) * p.dist);
          p.esfera.rotation.y += dt * (p === tierra ? 1.6 : 0.5);
          if (p.luna) {
            p.luna.centro.position.copy(p.pivote.position);
            p.luna.brazo.rotation.y += dt * 1.2;
          }
        }
        if (siguiendo) {
          tierra.pivote.getWorldPosition(ahora);
          const d = ahora.clone().sub(antes);
          camera.position.add(d); controls.target.add(d);
        }
        tierra.pivote.getWorldPosition(antes);
      },
    };
  },

  // Ciencias Naturales 5° básico OA 1 y 8° básico OA 2
  celula(ctx) {
    const { scene, camera, controls } = ctx;
    scene.background = new THREE.Color("#0b1526");
    camera.position.set(9, 6, 15); controls.target.set(0, 0, 0);
    controls.minDistance = 5; controls.maxDistance = 40;
    controls.autoRotate = true; controls.autoRotateSpeed = 0.6;
    scene.add(new THREE.HemisphereLight("#ffffff", "#30324a", 1.1));
    const luz = new THREE.DirectionalLight("#ffffff", 2); luz.position.set(6, 10, 8); scene.add(luz);
    const r = azar(5);
    const INFO = {
      membrana: "Envuelve la célula y controla qué sustancias entran y salen.",
      citoplasma: "Medio acuoso donde están los organelos y ocurren muchas reacciones de la célula.",
      nucleo: "Contiene el material genético (ADN) y dirige el funcionamiento de la célula.",
      nucleolo: "Zona dentro del núcleo donde se fabrican las piezas de los ribosomas.",
      mitocondria: "Obtiene energía de los nutrientes mediante la respiración celular.",
      re: "Red de membranas que fabrica y transporta proteínas (rugoso, con ribosomas) y lípidos (liso).",
      golgi: "Modifica, empaqueta y distribuye las proteínas dentro y fuera de la célula.",
      lisosoma: "Contiene enzimas que digieren sustancias y restos de la célula.",
      ribosoma: "Estructuras diminutas que fabrican las proteínas.",
      pared: "Capa rígida de celulosa por fuera de la membrana: da forma y protección a la célula vegetal.",
      cloroplasto: "Realiza la fotosíntesis: con la luz del Sol fabrica alimento (glucosa) y libera oxígeno.",
      vacuola: "Gran saco que almacena agua y sustancias; mantiene firme a la planta.",
    };

    const nucleo = (grupo, pos, radio) => {
      const n = new THREE.Mesh(new THREE.SphereGeometry(radio, 40, 24), translucido("#8b5cf6", 0.55));
      n.position.copy(pos); grupo.add(n);
      const nl = new THREE.Mesh(new THREE.SphereGeometry(radio * 0.35, 24, 16), std("#4c1d95"));
      nl.position.set(radio * 0.25, radio * 0.15, 0); n.add(nl);
      return { n, nl };
    };
    const mitocondria = (grupo, pos, esc = 1) => {
      const m = new THREE.Mesh(new THREE.CapsuleGeometry(0.33 * esc, 0.9 * esc, 8, 16), std("#f97316"));
      m.position.copy(pos); m.rotation.set(r() * 3, r() * 3, r() * 3); grupo.add(m);
      const cresta = new THREE.Mesh(new THREE.TorusGeometry(0.2 * esc, 0.05 * esc, 6, 20), std("#fdba74"));
      cresta.rotation.y = Math.PI / 2; m.add(cresta);
      return m;
    };
    const golgi = (grupo, pos) => {
      const g = new THREE.Group(); g.position.copy(pos); grupo.add(g);
      for (let i = 0; i < 4; i++) {
        const c = new THREE.Mesh(new THREE.TorusGeometry(0.95 - i * 0.1, 0.11, 8, 28, Math.PI * 0.95), std("#facc15"));
        c.position.y = i * 0.3; c.rotation.x = Math.PI / 2; c.rotation.z = Math.PI * 0.03; g.add(c);
      }
      g.rotation.set(0.4, 0.8, 0.2);
      return g;
    };
    const reticulo = (grupo, centro, radio) => {
      const g = new THREE.Group(); g.position.copy(centro); grupo.add(g);
      for (let i = 0; i < 4; i++) {
        const c = new THREE.Mesh(new THREE.TorusGeometry(radio + i * 0.38, 0.09, 8, 60, Math.PI * (1.1 - i * 0.12)), std("#60a5fa"));
        c.rotation.set(Math.PI / 2 + (i % 2 ? 0.25 : -0.2), 0, i * 0.5 + 2.6); g.add(c);
      }
      const rib = puntos(160, "#1e3a8a", 0.14); g.add(rib);
      const pr = rib.geometry.attributes.position;
      for (let i = 0; i < pr.count; i++) {
        const k = i % 4, ang = (k * 0.5 + 2.6) + r() * Math.PI * (1.1 - k * 0.12), rad = radio + k * 0.38 + 0.1;
        pr.setXYZ(i, Math.cos(ang) * rad, (k % 2 ? -0.25 : 0.2) * Math.sin(ang) * rad * 0.1, Math.sin(ang) * rad);
      }
      return g;
    };
    const ribosomas = (grupo, n, dentro) => {
      const p = puntos(n, "#cbd5e1", 0.12); grupo.add(p);
      const a = p.geometry.attributes.position;
      for (let i = 0; i < n; i++) { const v = dentro(); a.setXYZ(i, v.x, v.y, v.z); }
      return p;
    };
    const enEsfera = (rmin, rmax) => () => {
      for (;;) {
        const v = new THREE.Vector3(r() * 2 - 1, r() * 2 - 1, r() * 2 - 1);
        const l = v.length(); if (l > 1 || l < 0.01) continue;
        return v.normalize().multiplyScalar(rmin + (rmax - rmin) * r());
      }
    };

    // --- célula animal: membrana irregular con un corte para ver el interior ---
    const animal = new THREE.Group(); scene.add(animal);
    const memGeo = new THREE.SphereGeometry(6, 72, 48, 0, Math.PI * 1.5);
    const pm = memGeo.attributes.position;
    for (let i = 0; i < pm.count; i++) {
      const v = new THREE.Vector3().fromBufferAttribute(pm, i);
      const d = 1 + 0.06 * Math.sin(v.x * 0.9) * Math.cos(v.y * 1.1) + 0.04 * Math.sin(v.z * 1.4 + v.y);
      pm.setXYZ(i, v.x * d * 1.1, v.y * d * 0.85, v.z * d);
    }
    memGeo.computeVertexNormals();
    const membrana = new THREE.Mesh(memGeo, translucido("#f9a8d4", 0.32)); animal.add(membrana);
    const citoA = new THREE.Mesh(new THREE.SphereGeometry(5.7, 48, 32, 0, Math.PI * 1.5), translucido("#fde7f3", 0.08, { side: THREE.BackSide }));
    citoA.scale.set(1.1, 0.85, 1); animal.add(citoA);
    const nA = nucleo(animal, new THREE.Vector3(-0.6, 0.2, -0.4), 1.7);
    const mitA = [[3, 1.5, -2], [-3.5, -1.5, 1.5], [2, -2.2, 2.5], [-2.8, 2, -2], [3.8, -0.5, 0.5], [0.5, -3, -2.5]]
      .map((p) => mitocondria(animal, new THREE.Vector3(...p)));
    const reA = reticulo(animal, nA.n.position, 2.2);
    const goA = golgi(animal, new THREE.Vector3(2.6, 1, 2.6));
    const lisos = [[-2, -1, 3.4], [3.6, 2.2, 0.8], [-3.8, 0.6, -1.6], [1, 2.8, -2.4]].map((p) => {
      const l = new THREE.Mesh(new THREE.SphereGeometry(0.34, 16, 12), std("#ec4899")); l.position.set(...p); animal.add(l); return l;
    });
    const ribA = ribosomas(animal, 260, enEsfera(2.3, 5.2));

    // --- célula vegetal: pared y membrana con la cara frontal abierta ---
    const vegetal = new THREE.Group(); vegetal.visible = false; scene.add(vegetal);
    const caja = (w, h, d, color, op) => {
      const mats = Array.from({ length: 6 }, (_, i) => i === 4 ? new THREE.MeshBasicMaterial({ visible: false }) : translucido(color, op));
      return new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mats);
    };
    const pared = caja(13, 9, 9, "#65a30d", 0.35); vegetal.add(pared);
    const bordes = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(13, 9, 9)), new THREE.LineBasicMaterial({ color: "#a3e635" }));
    vegetal.add(bordes);
    const memV = caja(12.4, 8.4, 8.4, "#f9a8d4", 0.22); vegetal.add(memV);
    const vacuola = new THREE.Mesh(new THREE.SphereGeometry(1, 40, 24), translucido("#7dd3fc", 0.5));
    vacuola.scale.set(3.6, 2.7, 2.6); vacuola.position.set(-1.2, -0.3, -0.6); vegetal.add(vacuola);
    const nV = nucleo(vegetal, new THREE.Vector3(3.6, 2, -1.6), 1.3);
    const cloros = [[4.4, -2.4, 2], [-4.8, 2.7, 2.2], [-5, -2.6, -2.4], [0.5, 3, 3], [4.6, 0, -3], [-0.5, -3.1, 2.8], [2.2, -3, -3], [-3.6, 3.1, -3]]
      .map((p) => {
        const c = new THREE.Mesh(new THREE.SphereGeometry(0.75, 24, 16), std("#16a34a"));
        c.scale.set(1.2, 0.55, 0.65); c.position.set(...p); c.rotation.set(r() * 3, r() * 3, r() * 3); vegetal.add(c);
        for (let k = -1; k <= 1; k++) {
          const tila = new THREE.Mesh(new THREE.CylinderGeometry(0.2, 0.2, 0.5, 12), std("#14532d"));
          tila.position.x = k * 0.45; c.add(tila);
        }
        return c;
      });
    const mitV = [[4.5, 2.6, 2.5], [-4.6, 0.2, 3], [2, 3.2, -3.2]].map((p) => mitocondria(vegetal, new THREE.Vector3(...p), 0.8));
    const goV = golgi(vegetal, new THREE.Vector3(3, -0.8, 2.8)); goV.scale.setScalar(0.75);
    const reV = reticulo(vegetal, nV.n.position, 1.7); reV.scale.setScalar(0.8);
    const ribV = ribosomas(vegetal, 180, () => new THREE.Vector3(-5.8 + r() * 11.6, -3.8 + r() * 7.6, -3.8 + r() * 7.6));

    // etiquetas (cada una sigue a su organelo y se oculta si la otra célula está a la vista)
    const et = (txt, obj, clave, alto) => ctx.etiqueta(txt, obj, INFO[clave], alto);
    const anclaMem = new THREE.Object3D(); anclaMem.position.set(-3.8, 4.3, 0.8); animal.add(anclaMem);
    const anclaMemV = new THREE.Object3D(); anclaMemV.position.set(-6.2, 4.2, 1); vegetal.add(anclaMemV);
    const anclaCito = new THREE.Object3D(); anclaCito.position.set(0.8, -1.2, 3.6); animal.add(anclaCito);
    const anclaRib = new THREE.Object3D(); anclaRib.position.set(-3, -3, 0.5); animal.add(anclaRib);
    const anclaPared = new THREE.Object3D(); anclaPared.position.set(6.5, 4.5, -4.5); vegetal.add(anclaPared);
    et("Membrana plasmática", anclaMem, "membrana");
    et("Membrana plasmática", anclaMemV, "membrana");
    et("Citoplasma", anclaCito, "citoplasma");
    et("Núcleo", nA.n, "nucleo", 1.8); et("Núcleo", nV.n, "nucleo", 1.4);
    et("Nucléolo", nA.nl, "nucleolo", -0.9);
    et("Mitocondria", mitA[0], "mitocondria", 0.7); et("Mitocondria", mitV[0], "mitocondria", 0.6);
    et("Retículo endoplasmático", reA.children[3], "re", 0.2); et("Retículo endoplasmático", reV.children[2], "re", 0.2);
    et("Aparato de Golgi", goA, "golgi", 1.3); et("Aparato de Golgi", goV, "golgi", 1.1);
    et("Lisosoma", lisos[0], "lisosoma", 0.4);
    et("Ribosomas", anclaRib, "ribosoma");
    et("Pared celular", anclaPared, "pared");
    et("Cloroplasto", cloros[0], "cloroplasto", 0.6); et("Cloroplasto", cloros[1], "cloroplasto", 0.6);
    et("Vacuola central", vacuola, "vacuola", 2.8);
    void ribA; void ribV;

    const textos = {
      animal: "<b>Célula animal</b> (eucarionte): forma irregular, sin pared celular ni cloroplastos. Haga clic en un nombre para ver su función.",
      vegetal: "<b>Célula vegetal</b> (eucarionte): tiene pared celular, cloroplastos y una gran vacuola central. Haga clic en un nombre para ver su función.",
    };
    let bAnimal, bVegetal;
    const elegir = (cual) => {
      animal.visible = cual === "animal"; vegetal.visible = cual === "vegetal";
      bAnimal.classList.toggle("activo", animal.visible); bVegetal.classList.toggle("activo", vegetal.visible);
      ctx.destacar(null); ctx.mostrar(textos[cual]);
    };
    bVegetal = ctx.boton('<i class="bi bi-flower1"></i> Célula vegetal', () => elegir("vegetal"));
    bAnimal = ctx.boton('<i class="bi bi-circle"></i> Célula animal', () => elegir("animal"));
    elegir(new URLSearchParams(location.search).get("celula") === "vegetal" ? "vegetal" : "animal");

    const todasMit = [...mitA, ...mitV];
    const base = todasMit.map((m) => m.position.clone());
    let quieta = false;
    return {
      alPausar(p) { quieta = p; },
      actualizar(t) {
        controls.autoRotate = !quieta && !ctx.sobreEtiqueta;  // se detiene al pasar sobre un nombre, para poder hacer clic
        todasMit.forEach((m, i) => {
          m.position.y = base[i].y + Math.sin(t * 0.9 + i) * 0.12;
          m.rotation.z += 0.002;
        });
        cloros.forEach((c, i) => { c.rotation.y = Math.sin(t * 0.4 + i) * 0.5; });
        nA.n.scale.setScalar(1 + Math.sin(t * 1.2) * 0.015);
        vacuola.scale.set(3.6 + Math.sin(t) * 0.05, 2.7, 2.6);
      },
    };
  },
};
