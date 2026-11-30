// Teorema de Pitágoras con cuadrados unidad (Matemática 8° básico OA 12). Propiedad de Javier Álvarez Flores.
import * as THREE from "three";

export default function (ctx) {
  const { scene, camera, controls } = ctx;
  const { std } = ctx.util;
  scene.background = new THREE.Color("#0f1b2e");
  scene.add(new THREE.HemisphereLight("#ffffff", "#334155", 1.4));
  const luz = new THREE.DirectionalLight("#ffffff", 1.6); luz.position.set(3, 12, 8); scene.add(luz);

  let raiz = new THREE.Group(); scene.add(raiz);
  let fichas = [], t0 = 0, terna = [3, 4, 5];
  const AZUL = "#3b82f6", VERDE = "#22c55e", AMARILLO = "#facc15";

  // plano del dibujo: (x, y) → (x, 0, -y)
  const P = (x, y, h = 0) => new THREE.Vector3(x, h, -y);
  const contorno = (pts, color) => {
    const l = new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints(pts.map(([x, y]) => P(x, y, 0.02))), new THREE.LineBasicMaterial({ color }));
    raiz.add(l);
  };

  const armar = ([a, b, c]) => {
    scene.remove(raiz); raiz = new THREE.Group(); scene.add(raiz); fichas = []; t0 = 0;
    // triángulo rectángulo con catetos a (vertical, en x = 0) y b (horizontal, en y = 0)
    const tri = new THREE.Shape([new THREE.Vector2(0, 0), new THREE.Vector2(b, 0), new THREE.Vector2(0, a)]);
    const g = new THREE.ShapeGeometry(tri); g.rotateX(-Math.PI / 2);
    const m = new THREE.Mesh(g, std("#e2e8f0", { side: THREE.DoubleSide })); m.position.y = 0.01; raiz.add(m);
    contorno([[0, 0], [b, 0], [0, a]], "#ffffff");
    // cuadrado sobre a (a la izquierda), sobre b (abajo) y sobre la hipotenusa (hacia afuera)
    contorno([[0, 0], [-a, 0], [-a, a], [0, a]], AZUL);
    contorno([[0, 0], [b, 0], [b, -b], [0, -b]], VERDE);
    const ux = b / c, uy = -a / c; // dirección de la hipotenusa desde (0, a) hacia (b, 0)
    const nx = a / c, ny = b / c;  // normal hacia afuera
    const h0 = [0, a], h1 = [b, 0], h2 = [b + nx * c, ny * c], h3 = [nx * c, a + ny * c];
    contorno([h0, h1, h2, h3], AMARILLO);
    // fichas: a² azules y b² verdes, que viajan a las c² casillas del cuadrado de la hipotenusa
    const destinos = [];
    for (let i = 0; i < c; i++) for (let j = 0; j < c; j++) {
      const s = i + 0.5, t = j + 0.5;
      destinos.push([h0[0] + ux * s + nx * t, h0[1] + uy * s + ny * t]);
    }
    const ficha = (x, y, color, ang) => {
      const f = new THREE.Mesh(new THREE.BoxGeometry(0.9, 0.2, 0.9), std(color, { roughness: 0.5 }));
      f.position.copy(P(x, y, 0.1)); raiz.add(f);
      f.userData = { origen: f.position.clone(), ang };
      fichas.push(f);
    };
    for (let i = 0; i < a; i++) for (let j = 0; j < a; j++) ficha(-a + i + 0.5, j + 0.5, AZUL, 0);
    for (let i = 0; i < b; i++) for (let j = 0; j < b; j++) ficha(i + 0.5, -b + j + 0.5, VERDE, 0);
    const giro = Math.atan2(uy, ux);
    fichas.forEach((f, k) => { const [x, y] = destinos[k]; f.userData.destino = P(x, y, 0.1); f.userData.giro = giro; });
    rot.a.objeto = P(-a / 2, a / 2, 0.4); rot.b.objeto = P(b / 2, -b / 2, 0.4); rot.c.objeto = P(...[(h0[0] + h2[0]) / 2, (h0[1] + h2[1]) / 2], 0.4);
    rot.a.div.textContent = `a² = ${a * a}`; rot.b.div.textContent = `b² = ${b * b}`; rot.c.div.textContent = `c² = ?`;
    const centro = P((b - a) / 2 + nx * c / 2, (a - b) / 2 + ny * c / 2);
    controls.target.copy(centro); camera.position.copy(centro).add(new THREE.Vector3(0, 14 + c * 1.1, 6 + c * 0.9));
    ctx.mostrar(`Triángulo rectángulo de catetos <b>a = ${a}</b> y <b>b = ${b}</b>. Mire cómo los cuadraditos de los catetos llenan exactamente el cuadrado de la hipotenusa: <b>a² + b² = c²</b>.`);
  };
  const rot = {
    a: ctx.etiqueta("", new THREE.Vector3()), b: ctx.etiqueta("", new THREE.Vector3()), c: ctx.etiqueta("", new THREE.Vector3()),
  };
  rot.a.div.style.background = AZUL; rot.b.div.style.background = "#15803d"; rot.c.div.style.cssText += `background:${AMARILLO};color:#111`;
  ctx.opciones([["3, 4, 5", [3, 4, 5]], ["6, 8, 10", [6, 8, 10]], ["5, 12, 13", [5, 12, 13]]], (v) => { terna = v; armar(v); });
  ctx.boton('<i class="bi bi-arrow-counterclockwise"></i> Repetir', () => armar(terna));
  armar(terna);

  return {
    actualizar(_, dt) {
      t0 += dt;
      const [a, b, c] = terna, n = fichas.length, dur = Math.min(0.25, 6 / n);
      let llegadas = 0;
      fichas.forEach((f, k) => {
        const u = THREE.MathUtils.clamp((t0 - 2 - k * dur) / 1.1, 0, 1), e = u * u * (3 - 2 * u);
        f.position.lerpVectors(f.userData.origen, f.userData.destino, e);
        f.position.y = 0.1 + Math.sin(Math.PI * e) * 2.5;
        f.rotation.y = f.userData.giro * e;
        if (u >= 1) llegadas++;
      });
      rot.c.div.textContent = llegadas < n ? `c² = ${llegadas}` : `c² = ${c * c}`;
      if (llegadas === n && !this.listo) {
        this.listo = true;
        ctx.mostrar(`<b>${a}² + ${b}² = ${a * a} + ${b * b} = ${c * c} = ${c}²</b>. En todo triángulo rectángulo, el área del cuadrado de la hipotenusa es igual a la suma de las áreas de los cuadrados de los catetos.`);
      }
      if (llegadas < n) this.listo = false;
    },
  };
}
