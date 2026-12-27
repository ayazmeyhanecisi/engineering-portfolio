/* LUMISTEP simülasyonu. Işık: LED şeritten gerçek doğrusal kaynak + gölge hesabı (yüzey ışık haritaları).
   Karar: lumistep_core.js (ESP32'deki C çekirdeğinin birebir karşılığı). Birim: mm -> m; (x,y,z) -> (x, z, -y) */
import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';

const P = window.OLCU, MESH = window.MESH, N = P.N;
const x0 = i => i * P.G, top = i => (i + 1) * P.R, dep = i => i === N - 1 ? P.LAND_D : P.D, wid = i => i === N - 1 ? P.LAND_W : P.W;
const V = (x, y, z) => new THREE.Vector3(x / 1000, z / 1000, -y / 1000);
const BOXES = Array.from({ length: N }, (_, i) => [x0(i), 0, top(i) - P.T, x0(i) + dep(i), wid(i), top(i)]);
const XW = x0(N - 1) + P.LAND_D;               // arka duvar
const $ = id => document.getElementById(id);

// ------------------------------------------------------------ sahne
const canvas = $('c');
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true });
renderer.outputColorSpace = THREE.SRGBColorSpace; renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.0;
const scene = new THREE.Scene(); scene.background = new THREE.Color('#e9e5dd');
const cam = new THREE.PerspectiveCamera(38, 1, .03, 40);
const ctl = new OrbitControls(cam, canvas); ctl.enableDamping = true; ctl.maxDistance = 9; ctl.minDistance = .15;
const CAMS = {
  genel: [[-2700, 4900, 2350], [1180, 420, 1180], 40], foto: [[-1250, 2250, 1650], [900, 420, 720], 48],
  sensor: [[-10, 560, 1130], [660, 60, 730], 34], alt: [[250, 1500, 330], [960, 330, 610], 45], beyin: [[1790, 900, 700], [1815, 40, 662], 34]
};
function setCam(k) { const [a, b, f] = CAMS[k]; cam.position.copy(V(...a)); ctl.target.copy(V(...b)); cam.fov = f; cam.updateProjectionMatrix(); ctl.update(); S.cam = k; lidVis(); }

// dinamik parçalar (CAD ağları + kişi) için ışıklar; mimari yüzeyler ışık haritası kullanır
const hemi = new THREE.HemisphereLight('#ffffff', '#b9b2a6', 1.7), sun = new THREE.DirectionalLight('#fff4e2', 1.7); sun.position.set(-3, 5, -4); scene.add(hemi, sun);
const pool = [0, 1, 2, 3].map(() => { const l = new THREE.PointLight('#ffc27d', 0, 2.2, 1.6); scene.add(l); return l; });

// ------------------------------------------------------------ dokular
function tex(w, h, f) { const c = document.createElement('canvas'); c.width = w; c.height = h; f(c.getContext('2d'), w, h); const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; t.wrapS = t.wrapT = THREE.RepeatWrapping; return t; }
let seed = 11; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
const wood = tex(1024, 512, (g, w, h) => {      // u: 900 mm, v: 300 mm; 40 mm lameller, boy ekli kayın
  const lam = 8, lh = h / lam;
  for (let r = 0; r < lam; r++) {
    let x = -rnd() * 300;
    while (x < w) {
      const L = 220 + rnd() * 330, l = 63 + rnd() * 9, hu = 24 + rnd() * 4;
      g.fillStyle = `hsl(${hu},${40 + rnd() * 9}%,${l}%)`; g.fillRect(x, r * lh, L, lh);
      for (let k = 0; k < 26; k++) { g.strokeStyle = `hsla(${hu - 5},45%,${l - 14}%,${.05 + rnd() * .1})`; g.lineWidth = .6 + rnd() * 1.6; const y = r * lh + rnd() * lh; g.beginPath(); g.moveTo(x, y); g.bezierCurveTo(x + L * .3, y + rnd() * 6 - 3, x + L * .7, y + rnd() * 6 - 3, x + L, y); g.stroke(); }
      g.fillStyle = 'rgba(90,50,25,.16)'; g.fillRect(x + L - 1, r * lh, 1.4, lh); x += L;
    }
    g.fillStyle = 'rgba(90,50,25,.14)'; g.fillRect(0, r * lh, w, 1.2);
  }
});
const marble = tex(1024, 1024, (g, w, h) => {   // 1200 mm = 2x1 karo
  g.fillStyle = '#d3d7d1'; g.fillRect(0, 0, w, h); g.filter = 'blur(5px)';
  for (let k = 0; k < 46; k++) { g.strokeStyle = `rgba(${120 + rnd() * 40},${125 + rnd() * 35},${112 + rnd() * 30},${.08 + rnd() * .17})`; g.lineWidth = 2 + rnd() * 14; let x = rnd() * w, y = rnd() * h; g.beginPath(); g.moveTo(x, y); for (let j = 0; j < 5; j++) { x += rnd() * 220 - 60; y += rnd() * 200 - 60; g.lineTo(x, y); } g.stroke(); }
  g.filter = 'none'; g.strokeStyle = 'rgba(95,98,92,.65)'; g.lineWidth = 2.5; for (const q of [0, h / 2]) { g.beginPath(); g.moveTo(0, q + 1); g.lineTo(w, q + 1); g.stroke(); } g.beginPath(); g.moveTo(1, 0); g.lineTo(1, h); g.stroke();
});
const paint = tex(256, 256, (g, w, h) => { g.fillStyle = '#ddd6cb'; g.fillRect(0, 0, w, h); for (let k = 0; k < 5000; k++) { g.fillStyle = rnd() > .5 ? 'rgba(255,250,240,.05)' : 'rgba(110,104,95,.04)'; g.fillRect(rnd() * w, rnd() * h, 1.5, 1.5); } });

// ------------------------------------------------------------ ışık haritası
function occ(ox, oy, oz, dx, dy, dz, tmax, skip) {   // ışın bir basamağa çarpıyor mu
  for (let b = 0; b < N; b++) {
    if (b === skip) continue; const B = BOXES[b];
    let t0 = 1e-3, t1 = tmax, a, c;
    if (Math.abs(dx) < 1e-9) { if (ox <= B[0] || ox >= B[3]) continue; } else { a = (B[0] - ox) / dx; c = (B[3] - ox) / dx; if (a > c) [a, c] = [c, a]; if (a > t0) t0 = a; if (c < t1) t1 = c; if (t0 >= t1) continue; }
    if (Math.abs(dy) < 1e-9) { if (oy <= B[1] || oy >= B[4]) continue; } else { a = (B[1] - oy) / dy; c = (B[4] - oy) / dy; if (a > c) [a, c] = [c, a]; if (a > t0) t0 = a; if (c < t1) t1 = c; if (t0 >= t1) continue; }
    if (Math.abs(dz) < 1e-9) { if (oz <= B[2] || oz >= B[5]) continue; } else { a = (B[2] - oz) / dz; c = (B[5] - oz) / dz; if (a > c) [a, c] = [c, a]; if (a > t0) t0 = a; if (c < t1) t1 = c; if (t0 >= t1) continue; }
    return true;
  } return false;
}
const HEMI = Array.from({ length: 48 }, (_, k) => { const u = (k + .5) / 48, a = k * 2.39996, r = Math.sqrt(u); return [r * Math.cos(a), r * Math.sin(a), Math.sqrt(1 - u)]; });
const KEY = []; for (let a = 0; a < 5; a++) for (let b = 0; b < 4; b++) KEY.push([-3200 + a * 420, 4200 + b * 330, 2300 + ((a * 3 + b) % 5) * 330]);
const PHI = 560, NS = 9;                               // lm / basamak (8 W, difüzörden sonra ~70 lm/W kabulü)
const surf = [];
class Surf {                                           // o + u*a + v*b, normal n
  constructor(o, a, b, n, nu, nv, map, ru, rv) {
    Object.assign(this, { o, a, b, n, nu, nv }); const m = nu * nv;
    this.day = new Float32Array(m); this.led = Array.from({ length: N }, () => null); this.data = new Float32Array(m * 4).fill(1);
    this.t = new THREE.DataTexture(this.data, nu, nv, THREE.RGBAFormat, THREE.FloatType); this.t.minFilter = this.t.magFilter = THREE.LinearFilter; this.t.channel = 1;
    const g = new THREE.BufferGeometry(), p = [o, o.map((q, i) => q + a[i]), o.map((q, i) => q + a[i] + b[i]), o.map((q, i) => q + b[i])].map(q => V(...q));
    g.setAttribute('position', new THREE.Float32BufferAttribute(p.flatMap(q => [q.x, q.y, q.z]), 3));
    const h = .5 / nu, k = .5 / nv;
    g.setAttribute('uv1', new THREE.Float32BufferAttribute([h, k, 1 - h, k, 1 - h, 1 - k, h, 1 - k], 2));
    g.setAttribute('uv', new THREE.Float32BufferAttribute([ru[0], rv[0], ru[1], rv[0], ru[1], rv[1], ru[0], rv[1]], 2)); g.setIndex([0, 1, 2, 0, 2, 3]);
    this.mat = new THREE.MeshBasicMaterial({ map, lightMap: this.t, lightMapIntensity: Math.PI, side: THREE.DoubleSide }); this.mesh = new THREE.Mesh(g, this.mat); scene.add(this.mesh); surf.push(this);
  }
  bake(self) {
    const { o, a, b, n, nu, nv } = this; const t1 = a.map(q => q / Math.hypot(...a)), t2 = [n[1] * t1[2] - n[2] * t1[1], n[2] * t1[0] - n[0] * t1[2], n[0] * t1[1] - n[1] * t1[0]];
    for (let j = 0; j < nv; j++) for (let i = 0; i < nu; i++) {
      const u = (i + .5) / nu, w = (j + .5) / nv, k = j * nu + i, x = o[0] + u * a[0] + w * b[0] + n[0], y = o[1] + u * a[1] + w * b[1] + n[1], z = o[2] + u * a[2] + w * b[2] + n[2];
      let s = 0, q = 0;
      for (const h of HEMI) { const dx = t1[0] * h[0] + t2[0] * h[1] + n[0] * h[2], dy = t1[1] * h[0] + t2[1] * h[1] + n[1] * h[2], dz = t1[2] * h[0] + t2[2] * h[1] + n[2] * h[2]; if (!occ(x, y, z, dx, dy, dz, 1800, -1)) s += dy < 0 && y < 900 ? .72 : (dz < 0 ? .6 : 1); }
      for (const K of KEY) { const dx = K[0] - x, dy = K[1] - y, dz = K[2] - z, d = Math.hypot(dx, dy, dz), c = (dx * n[0] + dy * n[1] + dz * n[2]) / d; if (c > 0 && !occ(x, y, z, dx / d, dy / d, dz / d, d, -1)) q += c; }
      this.day[k] = .62 * s / HEMI.length + .62 * q / KEY.length;
      for (let L = 0; L < N; L++) {
        const lz = top(L) - P.T - 9.5; if (z >= lz) continue; const lx = x0(L) + P.LED_X + P.PROF[0] / 2; let e = 0;
        for (let m = 0; m < NS; m++) {
          const ly = P.LED_Y0 + (m + .5) / NS * P.LED_L, dx = lx - x, dy = ly - y, dz = lz - z, r2 = dx * dx + dy * dy + dz * dz; if (r2 > 1.2e7) continue; const r = Math.sqrt(r2), cr = (dx * n[0] + dy * n[1] + dz * n[2]) / r; if (cr <= 0) continue;
          if (!occ(x, y, z, dx / r, dy / r, dz / r, r, -1)) e += cr * (dz / r) / Math.max(r2, 900);
        }
        if (e > 0) { (this.led[L] ||= new Float32Array(nu * nv))[k] = e * PHI / (Math.PI * NS) * 1e6; }   // lüks
      }
    }
    for (let L = 0; L < N; L++) if (this.led[L]) this.led[L] = blur(this.led[L], nu, nv); this.day = blur(this.day, nu, nv);
  }
  update(day, on) {
    const d = this.data, A = this.day, m = A.length; const act = []; for (let L = 0; L < N; L++) if (this.led[L] && on[L] > .001) act.push([this.led[L], on[L] / 230]);
    const am = day, amb = .035 * on.reduce((s, q) => s + q, 0) * .35;
    for (let k = 0, p = 0; k < m; k++, p += 4) { let e = 0; for (const [q, g] of act) e += q[k] * g; e += amb; const a = A[k] * am; d[p] = a + e; d[p + 1] = a * .985 + e * .77; d[p + 2] = a * .96 + e * .50; }
    this.t.needsUpdate = true;
  }
}
function blur(a, w, h) { const o = new Float32Array(a.length); for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) { let s = 0, c = 0; for (let q = -1; q < 2; q++) for (let p = -1; p < 2; p++) { const x = i + p, y = j + q; if (x < 0 || y < 0 || x >= w || y >= h) continue; const k = (p ? 1 : 2) * (q ? 1 : 2); s += a[y * w + x] * k; c += k; } o[j * w + i] = s / c; } return o; }

const FX0 = -3400, FX1 = XW, FY1 = 5600, H = 4300;
new Surf([FX0, 0, 0], [FX1 - FX0, 0, 0], [0, 0, H], [0, 1, 0], 190, 120, paint, [0, 5], [0, 3]);                 // yan duvar
new Surf([XW, 0, 0], [0, FY1, 0], [0, 0, H], [-1, 0, 0], 130, 110, paint, [0, 5], [0, 4]);                       // arka duvar
new Surf([FX0, 0, 0], [FX1 - FX0, 0, 0], [0, FY1, 0], [0, 0, 1], 170, 130, marble, [0, (FX1 - FX0) / 1200], [0, FY1 / 1200]);
const treadSurf = [];
for (let i = 0; i < N; i++) {
  const [a, b, c, d, e, f] = BOXES[i], D = d - a, W = e - b, T = f - c, ou = rnd(), ov = Math.floor(rnd() * 8) / 8, uw = W / 900, vd = D / 300, vt = T / 300, nd = i === N - 1 ? 40 : 20, nw = i === N - 1 ? 60 : 44;
  const add = (...q) => { const s = new Surf(...q); s.mesh.userData.step = i; treadSurf.push(s); };
  add([a, b, f], [0, W, 0], [D, 0, 0], [0, 0, 1], nw, nd, wood, [ou, ou + uw], [ov, ov + vd]);
  add([a, b, c], [0, W, 0], [D, 0, 0], [0, 0, -1], nw, nd, wood, [ou + .4, ou + .4 + uw], [ov, ov + vd]);
  add([a, b, c], [0, W, 0], [0, 0, T], [-1, 0, 0], nw, 10, wood, [ou + .2, ou + .2 + uw], [ov + .25, ov + .25 + vt]);
  add([d, b, c], [0, W, 0], [0, 0, T], [1, 0, 0], nw, 10, wood, [ou + .7, ou + .7 + uw], [ov + .25, ov + .25 + vt]);
  add([a, e, c], [D, 0, 0], [0, 0, T], [0, 1, 0], nd, 10, wood, [ou, ou + D / 900], [ov + .5, ov + .5 + vt]);
}

// ------------------------------------------------------------ CAD ağları
const cad = [], stripMat = [];
for (const m of MESH) {
  const raw = Uint8Array.from(atob(m.v), c => c.charCodeAt(0)), f = new Float32Array(raw.buffer), q = new Float32Array(f.length);
  for (let i = 0; i < f.length; i += 3) { q[i] = f[i] / 1000; q[i + 1] = f[i + 2] / 1000; q[i + 2] = -f[i + 1] / 1000; }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(q, 3)); g.computeVertexNormals();
  const metal = /LedProfile|Clip|Screw|PSU$/.test(m.k); const mat = new THREE.MeshStandardMaterial({ color: new THREE.Color().setRGB(...m.c, THREE.SRGBColorSpace), roughness: metal ? .38 : .62, metalness: metal ? .35 : 0 });
  if (/Diffuser|LedStrip/.test(m.k)) { mat.emissive = new THREE.Color('#ffc583'); mat.emissiveIntensity = 0; stripMat[m.s - 1] = [...(stripMat[m.s - 1] || []), mat]; }
  const o = new THREE.Mesh(g, mat); o.userData = { k: m.k, g: m.g, s: m.s }; scene.add(o); cad.push(o);
}
const lidVis = () => cad.forEach(o => { if (/BrainBoxLid|ModeButton|AmbientSensor/.test(o.userData.k)) o.visible = !(S.cam === 'beyin' || S.xray); });

// kablo güzergâhı (iç görünümde)
const wires = new THREE.Group(); scene.add(wires); wires.visible = false;
const slope = Math.atan2(P.R, P.G), tz = x => top(0) - P.T - P.KAN[1] + (x - P.D) * P.R / P.G - P.KAN[0] / 2 / Math.cos(slope), xb = P.BOX_X + P.BOX[0] / 2;
for (let i = 0; i < N; i++) {
  const zb = top(i) - P.T, xr = x0(i) + P.D - 8;
  const son = [[xr, 8 + i % 3, tz(xr)], [xb, 8 + i % 3, tz(xb)], [xb, 8 + i % 3, P.BOX_Z + P.BOX[1] - 30]];
  for (const [pts, col, r] of [[[[x0(i) + P.SX, 12, top(i) + 20], [x0(i) + P.SX, 13, zb - 6], [xr - 10, 10, zb - 6], ...son], '#1f6fd6', 2], [[[x0(i) + P.LED_X + 8, 52, zb - 5], [x0(i) + P.LED_X + 8, 17, zb - 9], [xr - 10, 15, zb - 10], ...son.map(q => [q[0] + 4, q[1], q[2] - 3])], '#d33a2c', 2.2]]) {
    const cv = new THREE.CurvePath(); for (let k = 1; k < pts.length; k++) cv.add(new THREE.LineCurve3(V(...pts[k - 1]), V(...pts[k])));
    wires.add(new THREE.Mesh(new THREE.TubeGeometry(cv, 90, r / 1000, 6), new THREE.MeshStandardMaterial({ color: col, roughness: .5 })));
  }
}
// sensör konileri
const cones = Array.from({ length: N }, (_, i) => {
  const L = .9, r = L * Math.tan(P.FOV / 2 * Math.PI / 180), g = new THREE.ConeGeometry(r, L, 40, 1, true); g.translate(0, -L / 2, 0);
  const m = new THREE.Mesh(g, new THREE.MeshBasicMaterial({ color: '#e86a16', transparent: true, opacity: .13, depthWrite: false, side: THREE.DoubleSide }));
  const t = P.TILT * Math.PI / 180; m.position.copy(V(x0(i) + P.SX, P.POD[1] - 6, top(i) + P.SZ)); m.quaternion.setFromUnitVectors(new THREE.Vector3(0, -1, 0), V(0, Math.cos(t) * 1000, Math.sin(t) * 1000).normalize()); m.visible = false; scene.add(m); return m;
});

// ------------------------------------------------------------ kişi
const man = new THREE.Group(); scene.add(man);
const mk = (g, c, r = .75) => { const m = new THREE.Mesh(g, new THREE.MeshStandardMaterial({ color: c, roughness: r })); man.add(m); return m; };
const limb = (r0, r1, c) => { const m = mk(new THREE.CylinderGeometry(r1, r0, 1, 20), c); m.geometry.translate(0, .5, 0); return m; };
function shoe() { const s = new THREE.Shape(); s.moveTo(-.07, 0); s.lineTo(.205, 0); s.quadraticCurveTo(.222, .03, .19, .043); s.quadraticCurveTo(.10, .055, .06, .088); s.lineTo(-.06, .092); s.quadraticCurveTo(-.085, .05, -.07, 0); const g = new THREE.ExtrudeGeometry(s, { depth: .062, bevelSize: .014, bevelThickness: .014, bevelSegments: 4, curveSegments: 10 }); g.translate(0, .012, -.031); return g; }
const legs = [0, 1].map(() => ({ foot: mk(shoe(), '#23262c', .5), sh: limb(.043, .056, '#3a4760'), th: limb(.06, .08, '#3a4760'), kn: mk(new THREE.SphereGeometry(.058, 20, 14), '#3a4760') }));
const torso = mk(new THREE.CapsuleGeometry(.135, .36, 8, 24), '#e2ded6'), pelvis = mk(new THREE.SphereGeometry(.13, 24, 16), '#3a4760'), head = mk(new THREE.SphereGeometry(.105, 28, 20), '#c9a58a'), neck = limb(.045, .045, '#c9a58a'), hair = mk(new THREE.SphereGeometry(.109, 28, 14, 0, 6.3, 0, 1.45), '#3b2a20');
const arms = [0, 1].map(() => ({ u: limb(.04, .046, '#e2ded6'), f: limb(.032, .04, '#c9a58a'), h: mk(new THREE.SphereGeometry(.042, 16, 12), '#c9a58a') }));
const UPV = new THREE.Vector3(0, 1, 0);
const span = (m, a, b) => { const d = b.clone().sub(a), L = d.length(); m.position.copy(a); m.scale.set(1, L, 1); m.quaternion.setFromUnitVectors(UPV, d.divideScalar(L)); };
const shadowTex = tex(128, 128, (g) => { const r = g.createRadialGradient(64, 64, 4, 64, 64, 62); r.addColorStop(0, 'rgba(0,0,0,.62)'); r.addColorStop(1, 'rgba(0,0,0,0)'); g.fillStyle = r; g.fillRect(0, 0, 128, 128); });
const blobs = [0, 1].map(() => { const m = new THREE.Mesh(new THREE.PlaneGeometry(.42, .2), new THREE.MeshBasicMaterial({ map: shadowTex, transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2 })); m.rotation.x = -Math.PI / 2; scene.add(m); return m; });

// adım planı: [x bilek, z, yön]
const YC = 470, YS = 95, AN = 80;              // bilek topuktan 80 mm
const zAt = k => k < 0 ? 0 : top(Math.min(k, N - 1));
function plan() {                               // her öğe: hangi ayak nereye
  const F = []; let side = 0; const push = (x, z, dir) => { F.push({ side, x, z, dir }); side ^= 1; };
  push(-1500, 0, 1); push(-1150, 0, 1); push(-750, 0, 1); push(-330, 0, 1);
  for (let i = 0; i < N; i++) push(x0(i) + 10 + AN, top(i), 1);
  push(x0(N - 1) + 430, top(N - 1), 1); push(x0(N - 1) + 430, top(N - 1), 1);
  push(x0(N - 1) + 430, top(N - 1), -1); push(x0(N - 1) + 430, top(N - 1), -1);
  for (let i = N - 1; i >= 0; i--) push(x0(i) + 195, top(i), -1);
  push(-330, 0, -1); push(-750, 0, -1); push(-1150, 0, -1); push(-1500, 0, -1); push(-1500, 0, -1); push(-1500, 0, 1); push(-1500, 0, 1);
  return F;
}
const PLAN = plan();
const walk = { k: 2, t: 0, feet: [{ x: -1500, z: 0, dir: 1, down: true }, { x: -1150, z: 0, dir: 1, down: true }], yaw: 0, hip: null };
const TS = .68;
const ease = t => t * t * (3 - 2 * t);
function stepWalk(dt) {
  walk.t += dt / TS; while (walk.t >= 1) { walk.t -= 1; const f = PLAN[walk.k]; walk.feet[f.side] = { x: f.x, z: f.z, dir: f.dir, down: true }; walk.k = (walk.k + 1) % PLAN.length; }
  const f = PLAN[walk.k], prev = walk.feet[f.side]; walk.from ??= {}; if (walk.key !== walk.k) { walk.key = walk.k; walk.a = { ...prev }; }
  const a = walk.a, sw = Math.min(1, Math.max(0, (walk.t - .16) / .84)), e = ease(sw), up = Math.max(a.z, f.z) - (a.z + (f.z - a.z) * e);
  const moving = sw > 0 && sw < 1, still = a.x === f.x && a.z === f.z;
  const cur = { x: a.x + (f.x - a.x) * e, z: a.z + (f.z - a.z) * e + (moving ? (up * Math.sin(Math.PI * Math.min(1, sw * 1.1)) * .95 + Math.sin(Math.PI * sw) * (still ? 25 : 75)) : 0), dir: a.dir + (f.dir - a.dir) * e, down: !moving };
  const feet = []; feet[f.side] = cur; feet[f.side ^ 1] = walk.feet[f.side ^ 1]; return feet;
}
function poseMan(feet, t) {
  const dir = (feet[0].dir + feet[1].dir) / 2, yaw = (1 - dir) / 2 * Math.PI;
  const place = (o, q, k) => { const s = (k ? 1 : -1) * YS; return s; };
  const ank = feet.map((q, k) => { const s = (k ? 1 : -1) * YS, yw = (1 - q.dir) / 2 * Math.PI; return { p: V(q.x + Math.sin(yw) * s, YC + Math.cos(yw) * s, q.z + 85), yw, q }; });
  const low = Math.min(feet[0].z, feet[1].z), hi = Math.max(feet[0].z, feet[1].z), mx = (feet[0].x + feet[1].x) / 2;
  const goal = { x: mx + 25 * dir, z: low + (hi - low) * .36 + 892 }; walk.hip ??= { ...goal }; walk.hip.x += (goal.x - walk.hip.x) * .16; walk.hip.z += (goal.z - walk.hip.z) * .14;
  const H = V(walk.hip.x, YC, walk.hip.z), fw = new THREE.Vector3(Math.cos(yaw), 0, Math.sin(yaw)), rt = new THREE.Vector3(-fw.z, 0, fw.x);
  ank.forEach((A, k) => {
    const L = legs[k], hipP = H.clone().addScaledVector(rt, (k ? -1 : 1) * .085), l1 = .44, l2 = .43, d = A.p.clone().sub(hipP); let D = Math.min(d.length(), l1 + l2 - .002); const u = d.normalize(), ax = (l1 * l1 - l2 * l2 + D * D) / (2 * D), h = Math.sqrt(Math.max(0, l1 * l1 - ax * ax)), bend = fw.clone().addScaledVector(u, -fw.dot(u)).normalize();
    const knee = hipP.clone().addScaledVector(u, ax).addScaledVector(bend, h); span(L.th, knee, hipP); span(L.sh, A.p, knee); L.kn.position.copy(knee); L.foot.position.copy(A.p).y -= .085; L.foot.rotation.y = -A.yw;
    const z = A.q.z, sup = support(A.q.x, z); blobs[k].position.set(A.p.x + Math.cos(A.yw) * .065, sup / 1000 + .002, A.p.z); blobs[k].material.opacity = Math.max(0, 1 - (z - sup) / 160);
  });
  pelvis.position.copy(H); const lean = fw.clone().multiplyScalar(.05), ch = H.clone().add(new THREE.Vector3(0, .33, 0)).add(lean); torso.position.copy(ch); torso.quaternion.setFromUnitVectors(UPV, ch.clone().sub(H).normalize());
  const nk = ch.clone().add(new THREE.Vector3(0, .27, 0)).add(lean.clone().multiplyScalar(.5)); span(neck, nk, nk.clone().add(new THREE.Vector3(0, .12, 0))); head.position.copy(nk).add(new THREE.Vector3(0, .2, 0)).add(fw.clone().multiplyScalar(.02)); hair.position.copy(head.position).add(fw.clone().multiplyScalar(-.012)).y += .008;
  const dif = (feet[0].x - feet[1].x) / 1000 * (dir >= 0 ? 1 : -1);
  arms.forEach((A, k) => { const s = k ? -1 : 1, sh = ch.clone().add(new THREE.Vector3(0, .2, 0)).addScaledVector(rt, s * .185), sw = Math.max(-.5, Math.min(.5, (k ? 1 : -1) * dif * 1.1)), el = sh.clone().add(new THREE.Vector3(0, -.27, 0)).addScaledVector(fw, sw * .4).addScaledVector(rt, s * .03), ha = el.clone().add(new THREE.Vector3(0, -.22, 0)).addScaledVector(fw, .1 + sw * .5); span(A.u, el, sh); span(A.f, ha, el); A.h.position.copy(ha); });
}
function support(x, z) { let s = 0; for (const B of BOXES) if (x + 60 > B[0] && x - 60 < B[3] && B[5] <= z + 5 && B[5] > s) s = B[5]; return s; }

// ------------------------------------------------------------ sanal sensör
const RAYS = (() => { const h = P.FOV / 2 * Math.PI / 180, t = P.TILT * Math.PI / 180, o = [[0, 0]]; for (let r = 1; r < 4; r++) for (let k = 0; k < 6 * r; k++) o.push([h * r / 3 * Math.cos(k / r / 6 * 2 * Math.PI), h * r / 3 * Math.sin(k / r / 6 * 2 * Math.PI)]); return o.map(([a, b]) => { const v = [Math.tan(a), 1, Math.tan(b)], y = v[1] * Math.cos(t) - v[2] * Math.sin(t), z = v[1] * Math.sin(t) + v[2] * Math.cos(t), l = Math.hypot(v[0], y, z); return [v[0] / l, y / l, z / l]; }); })();
function feetBoxes(feet) {
  const o = []; if (S.walk) feet.forEach((q, k) => { const c = Math.cos((1 - q.dir) / 2 * Math.PI), s = (k ? 1 : -1) * YS * c, a = c >= 0 ? q.x - AN : q.x - 200, y = YC + s; o.push([a, y - 45, q.z, a + 280, y + 45, q.z + 90], [q.x - 50, y - 50, q.z + 90, q.x + 50, y + 50, q.z + 430]); });
  for (let i = 0; i < N; i++) if (S.manual[i]) { const a = x0(i) + 10; o.push([a, 330, top(i), a + 280, 425, top(i) + 90], [a, 515, top(i), a + 280, 610, top(i) + 90]); } return o;
}
function measure(i, B) {
  const o = [x0(i) + P.SX, P.POD[1] - 6, top(i) + P.SZ]; let best = [];
  for (const d of RAYS) { let m = 1e9; for (const b of B) { let a = 0, c = 1e9; for (let k = 0; k < 3; k++) { let p = (b[k] - o[k]) / d[k], q = (b[k + 3] - o[k]) / d[k]; if (p > q) [p, q] = [q, p]; a = Math.max(a, p); c = Math.min(c, q); } if (c >= a && a > 0 && a < m) m = a; } best.push(m); }
  best.sort((a, b) => a - b); const r = best[1]; return r > 1300 ? LS.EMPTY : Math.max(0, Math.round(r + (Math.random() + Math.random() - 1) * 8));
}

// ------------------------------------------------------------ durum + arayüz
const S = window.S = { walk: true, speed: 1, day: .16, manual: Array(N).fill(false), broken: false, xray: false, cones: false, cam: 'genel', t: 0, log: [] };
let st = LS.init(LS.defaults()); window.LSstate = () => st;
let tick = 0, feet = [{ x: -1500, z: 0, dir: 1 }, { x: -1150, z: 0, dir: 1 }];
const rows = $('rows'); for (let i = N - 1; i >= 0; i--) { const d = document.createElement('div'); d.className = 'row'; d.innerHTML = `<b>${i + 1}</b><span class="mm"></span><span class="bar"><i></i></span><span class="pw"></span>`; d.onclick = () => toggleStep(i); rows.append(d); }
const rowEl = i => rows.children[N - 1 - i];
const shoesM = Array.from({ length: N }, (_, i) => { const g = new THREE.Group(); [377, 562].forEach(y => { const m = new THREE.Mesh(legs[0].foot.geometry, legs[0].foot.material); m.position.copy(V(x0(i) + 90, y, top(i))); g.add(m); }); g.visible = false; scene.add(g); return g; });
function toggleStep(i) { S.manual[i] = !S.manual[i]; shoesM[i].visible = S.manual[i]; }
function advance(dt) {                           // dt: sn (simülasyon zamanı)
  dt = Math.min(dt, .1); let left = dt;
  while (left > 1e-6) {
    const h = Math.min(.01, left); left -= h; S.t += h; if (S.walk) feet = stepWalk(h);
    const now = Math.round(S.t * 1000), n = Math.floor(now / 10);
    while (tick < n) { tick++; const ms = tick * 10, B = feetBoxes(feet); for (let i = 0; i < N; i++) if ((ms + i * 5) % 50 < 10) LS.sample(st, i, S.broken && i === 4 ? -1 : measure(i, B), ms); LS.tick(st, ms); }
    if (S.walk) { man.visible = true; poseMan(feet, S.t); } else { man.visible = false; blobs.forEach(b => b.material.opacity = 0); }
  }
}
const on = new Array(N).fill(0);
function draw() {
  for (let i = 0; i < N; i++) { on[i] = st.s[i].pwm / LS.PMAX; (stripMat[i] || []).forEach(m => m.emissiveIntensity = on[i] * 2.4); cones[i].visible = S.cones; cones[i].material.opacity = st.s[i].occupied ? .34 : .11; }
  surf.forEach(s => s.update(S.day, on));
  const act = on.map((v, i) => [v, i]).filter(q => q[0] > .02).sort((a, b) => b[0] - a[0]); pool.forEach((l, k) => { const q = act[k]; l.intensity = q ? q[0] * .55 : 0; if (q) l.position.copy(V(x0(q[1]) + 20, 470, top(q[1]) - P.T - 60)); });
  hemi.intensity = .10 + 2.0 * S.day; sun.intensity = 1.9 * S.day; scene.background.setRGB(.02 + .80 * S.day, .021 + .78 * S.day, .025 + .74 * S.day);
  renderer.render(scene, cam); ui();
}
function ui() {
  let c = 0; for (let i = 0; i < N; i++) { const s = st.s[i], r = rowEl(i); r.classList.toggle('on', !!s.occupied); r.classList.toggle('f', !!s.fault); r.children[1].textContent = s.fault ? 'ARIZA' : (s.last_mm >= LS.EMPTY ? 'boş' : s.last_mm + ' mm'); r.children[2].firstChild.style.width = on[i] * 100 + '%'; r.children[3].textContent = Math.round(on[i] * 100) + '%'; c += on[i] > .001; }
  $('ma').textContent = (st.total_ma / 1000).toFixed(2).replace('.', ',') + ' A'; $('w').textContent = (st.total_ma * .024).toFixed(1).replace('.', ',') + ' W'; $('cnt').textContent = c;
}
function xray() { treadSurf.forEach(s => { s.mat.transparent = S.xray; s.mat.opacity = S.xray ? .22 : 1; s.mat.depthWrite = !S.xray; s.mat.needsUpdate = true; }); cad.forEach(o => { if (/Duct|Trunk/.test(o.userData.k)) { o.material.transparent = S.xray; o.material.opacity = S.xray ? .25 : 1; o.material.depthWrite = !S.xray; o.material.needsUpdate = true; } }); wires.visible = S.xray; lidVis(); }
document.querySelectorAll('[data-cam]').forEach(b => b.onclick = () => setCam(b.dataset.cam));
document.querySelectorAll('[data-mode]').forEach(b => b.onclick = () => { st.c.mode = +b.dataset.mode; document.querySelectorAll('[data-mode]').forEach(q => q.classList.toggle('sel', q === b)); });
const tog = (id, f) => { const b = $(id); b.onclick = () => { b.classList.toggle('sel'); f(b.classList.contains('sel')); }; };
tog('bwalk', v => S.walk = v); tog('bx', v => { S.xray = v; xray(); }); tog('bc', v => S.cones = v); tog('bf', v => S.broken = v);
$('day').oninput = e => S.day = e.target.value / 100; $('spd').oninput = e => S.speed = e.target.value / 100;
const ray = new THREE.Raycaster(); let dn = null; canvas.addEventListener('pointerdown', e => dn = [e.clientX, e.clientY]);
canvas.addEventListener('pointerup', e => { if (!dn || Math.hypot(e.clientX - dn[0], e.clientY - dn[1]) > 5) return; const r = canvas.getBoundingClientRect(); ray.setFromCamera(new THREE.Vector2((e.clientX - r.left) / r.width * 2 - 1, 1 - (e.clientY - r.top) / r.height * 2), cam); const h = ray.intersectObjects(treadSurf.map(s => s.mesh))[0]; if (h) toggleStep(h.object.userData.step); });
function size() { const w = canvas.clientWidth, h = canvas.clientHeight; renderer.setPixelRatio(window.CAP ? 1 : Math.min(devicePixelRatio, 2)); renderer.setSize(w, h, false); cam.aspect = w / h; cam.updateProjectionMatrix(); }
addEventListener('resize', size);

// lüks özeti (rapor için): i. LED yanınca bir alttaki basamak üstü ve zemin
window.lux = () => { const f = (a) => { let s = 0, m = 0; for (const q of a) { s += q; m = Math.max(m, q); } return [Math.round(s / a.length), Math.round(m)]; }; const tp = i => treadSurf[i * 5]; return { alt_basamak: f(tp(3).led[4]), zemin_ilk: Math.round(Math.max(...surf[2].led[0])), basilan_basamak_ustune_ust: f(tp(4).led[5]) }; };
window.PLANW = i => { const f = PLAN[walk.k]; return Math.abs(f.z - top(i)) < 1; };   // havadaki ayağın hedefi bu basamak mı
window.api = { cad, surf, wires, V, x0, top, setCam, advance, draw, size, toggleStep, xray, walk, THREE, cam, ctl, reset() { st = LS.init({ ...LS.defaults(), mode: st.c.mode }); } };

size(); setCam('genel');
let q = 0; const jobs = surf.slice(); (function bake() { const t0 = performance.now(); while (q < jobs.length && performance.now() - t0 < 60) jobs[q++].bake(); $('ld').firstElementChild.style.width = q / jobs.length * 100 + '%'; if (q < jobs.length) return setTimeout(bake, 0); $('ld').remove(); advance(.01); window.READY = true; let last = performance.now(); if (!window.CAP) (function loop(now) { requestAnimationFrame(loop); const dt = Math.min(.1, (now - last) / 1000 || 0); last = now; advance(dt * S.speed); ctl.update(); draw(); })(last); })();
