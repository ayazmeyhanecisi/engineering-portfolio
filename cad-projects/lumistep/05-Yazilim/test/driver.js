require('../../06-Simulasyon/lumistep_core.js');
const t = require('fs').readFileSync(0, 'utf8').split('\n'); let st = LS.init(LS.defaults()); const o = [];
for (const l of t) {
  const a = l.trim().split(/\s+/), k = a.shift(), v = a.map(Number);
  if (k === 'C') { const key = Object.keys(LS.defaults()), c = {}; key.forEach((x, i) => c[x] = v[i]); st = LS.init(c); }
  else if (k === 'K') LS.calibrate(st, v[0], v[1]); else if (k === 'S') LS.sample(st, v[0], v[1], v[2]);
  else if (k === 'T') { LS.tick(st, v[0]); o.push(st.total_ma + st.s.slice(0, st.c.n).map(s => ' ' + (s.pwm + 10000 * s.occupied + 100000 * s.fault)).join('')); }
}
console.log(o.join('\n'));
