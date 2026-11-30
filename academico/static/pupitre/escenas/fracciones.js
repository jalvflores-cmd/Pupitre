// Fracciones: partes de un todo, comparación y equivalencia (Matemática 3° OA 11, 4° OA 8, 5° OA 7, 6° OA 5).
// Propiedad de Javier Álvarez Flores.
import * as THREE from "three";

const COLORES = ["#f97316", "#3b82f6"];

export default function (ctx) {
  const { scene, camera, controls } = ctx;
  const { std } = ctx.util;
  scene.background = new THREE.Color("#0f1b2e");
  camera.position.set(0, 9.5, 12.5); controls.target.set(0, 0, 0.6);
  scene.add(new THREE.HemisphereLight("#ffffff", "#334155", 1.3));
  const luz = new THREE.DirectionalLight("#ffffff", 2); luz.position.set(4, 10, 6); scene.add(luz);
  const mesa = new THREE.Mesh(new THREE.CylinderGeometry(11, 11, 0.2, 64), std("#1e293b"));
  mesa.position.y = -0.6; scene.add(mesa);

  // cada fracción: un círculo (pizza) y una barra, ambos divididos en partes iguales
  const fr = [{ n: 3, d: 4 }, { n: 6, d: 8 }];
  const grupos = fr.map((_, i) => { const g = new THREE.Group(); g.position.x = i ? 3.6 : -3.6; scene.add(g); return g; });
  const tituloFr = fr.map((_, i) => ctx.etiqueta("", new THREE.Vector3(i ? 3.6 : -3.6, 1.2, -3.1)));
  let piezas = [[], []], animando = [0, 0];

  const construir = (i) => {
    const g = grupos[i], { n, d } = fr[i], color = COLORES[i];
    while (g.children.length) g.remove(g.children[0]);
    piezas[i] = [];
    const ang = (Math.PI * 2) / d;
    for (let k = 0; k < d; k++) {
      const lleno = k < n;
      const geo = new THREE.CylinderGeometry(2.6, 2.6, 0.5, 48, 1, false, k * ang + 0.015, ang - 0.03);
      const m = new THREE.Mesh(geo, lleno ? std(color, { roughness: 0.5 }) : std("#e2e8f0", { transparent: true, opacity: 0.25 }));
      const medio = k * ang + ang / 2, dir = new THREE.Vector3(Math.sin(medio), 0, Math.cos(medio));
      m.userData = { dir, lleno };
      g.add(m); piezas[i].push(m);
      // barra: la misma fracción como rectángulo
      const ancho = 5.2 / d;
      const b = new THREE.Mesh(new THREE.BoxGeometry(ancho - 0.06, 0.35, 0.9),
        lleno ? std(color, { roughness: 0.5 }) : std("#e2e8f0", { transparent: true, opacity: 0.25 }));
      b.position.set(-2.6 + ancho * (k + 0.5), -0.1, 4); g.add(b);
    }
    tituloFr[i].div.innerHTML = `<span style="font-size:1.6rem">${n}/${d}</span>`;
    animando[i] = 0;
    comparar();
  };

  const signo = ctx.etiqueta("", new THREE.Vector3(0, 0.6, 0));
  signo.div.style.fontSize = "2rem"; signo.div.style.padding = "0 14px";
  const comparar = () => {
    const a = fr[0].n / fr[0].d, b = fr[1].n / fr[1].d, eps = 1e-9;
    const s = Math.abs(a - b) < eps ? "=" : a > b ? ">" : "<";
    signo.div.textContent = s;
    const dec = (x) => x.toLocaleString("es-CL", { maximumFractionDigits: 3 });
    const pct = (x) => (x * 100).toLocaleString("es-CL", { maximumFractionDigits: 1 }) + " %";
    let txt = `<b style="color:${COLORES[0]}">${fr[0].n}/${fr[0].d}</b> = ${dec(a)} = ${pct(a)} &nbsp; ${s} &nbsp; <b style="color:#60a5fa">${fr[1].n}/${fr[1].d}</b> = ${dec(b)} = ${pct(b)}. `;
    if (s === "=") {
      const f = fr[1].d / fr[0].d;
      txt += Number.isInteger(f) && f > 1 ? `Son <b>equivalentes</b>: se amplifica por ${f} (${fr[0].n}·${f} / ${fr[0].d}·${f}).`
        : Number.isInteger(1 / f) && f < 1 ? `Son <b>equivalentes</b>: se simplifica por ${1 / f}.` : "Son <b>equivalentes</b>: representan la misma parte del entero.";
    } else txt += `La fracción ${s === ">" ? "naranja" : "azul"} representa una parte mayor del entero.`;
    ctx.mostrar(txt);
  };

  const ctl = (i, nombre) => {
    const dD = ctx.deslizador(`${nombre}: denominador (partes)`, 1, 12, 1, fr[i].d, (x) => { fr[i].d = x; if (fr[i].n > x) { fr[i].n = x; dN.fijar(x); } construir(i); });
    const dN = ctx.deslizador(`${nombre}: numerador (partes pintadas)`, 0, 12, 1, fr[i].n, (x) => { fr[i].n = Math.min(x, fr[i].d); dN.fijar(fr[i].n); construir(i); });
    return { dN, dD };
  };
  const c0 = ctl(0, "Naranja"), c1 = ctl(1, "Azul");
  ctx.opciones([["Amplificar ×2", 2], ["Simplificar", 0], ["Ejemplo 1/2 y 2/4", 1]], (v) => {
    if (v === 2 && fr[0].d * 2 <= 12) { fr[1].n = fr[0].n * 2; fr[1].d = fr[0].d * 2; }
    else if (v === 0) {
      const mcd = (a, b) => (b ? mcd(b, a % b) : a), m = mcd(fr[0].n, fr[0].d) || 1;
      fr[1].n = fr[0].n / m; fr[1].d = fr[0].d / m;
    } else if (v === 1) { fr[0].n = 1; fr[0].d = 2; fr[1].n = 2; fr[1].d = 4; c0.dN.fijar(1); c0.dD.fijar(2); construir(0); }
    c1.dN.fijar(fr[1].n); c1.dD.fijar(fr[1].d); construir(1);
  }, null);
  construir(0); construir(1);

  return {
    actualizar(t, dt) {
      for (let i = 0; i < 2; i++) {
        animando[i] = Math.min(1, animando[i] + dt * 1.5);
        const e = 1 - Math.pow(1 - animando[i], 3);
        piezas[i].forEach((m, k) => {
          const sep = m.userData.lleno ? 0.35 * e : 0.05;
          m.position.copy(m.userData.dir).multiplyScalar(sep);
          m.position.y = m.userData.lleno ? 0.15 * e + Math.sin(t * 2 + k * 0.6) * 0.04 : 0;
        });
        grupos[i].rotation.y = Math.sin(t * 0.3 + i) * 0.15;
      }
    },
  };
}
