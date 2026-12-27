/* lumistep_core.c'nin satır satır JS karşılığı. Eşitliği 05-Yazilim/test ile sınanır. */
(function (g) {
  const EMPTY = 2000, PMAX = 4095, q = Math.trunc, cl = (v, a, b) => v < a ? a : (v > b ? b : v);
  const defaults = () => ({ n: 10, mode: 0, range_mm: 900, margin_mm: 60, hit_n: 2, miss_n: 3, hold_ms: 1200, fade_in_ms: 150, fade_out_ms: 900,
    level_pm: 1000, night_pm: 0, stuck_ms: 300000, fault_n: 10, led_ma: 333, limit_ma: 3600 });
  const step = () => ({ base_mm: EMPTY, last_mm: EMPTY, hits: 0, misses: 0, errors: 0, occupied: 0, fault: 0, since_ms: 0, last_on_ms: 0, ever: 0, level: 0, pwm: 0 });
  function init(c) { c = { ...c }; c.n = cl(c.n, 1, 16); return { c, s: Array.from({ length: 16 }, step), t_ms: 0, total_ma: 0 }; }
  function calibrate(st, i, mm) {
    if (i < 0 || i >= st.c.n) return; const s = st.s[i];
    s.base_mm = mm < 0 ? EMPTY : cl(mm, 0, EMPTY); s.hits = s.misses = 0; s.occupied = 0; s.ever = 0;
  }
  function sample(st, i, mm, now) {
    if (i < 0 || i >= st.c.n) return; const s = st.s[i], c = st.c;
    if (mm < 0) { if (s.errors < c.fault_n) s.errors++; if (s.errors >= c.fault_n) { s.fault = 1; s.occupied = 0; s.hits = 0; } return; }
    s.errors = 0; s.fault = 0; s.last_mm = mm;
    let lim = s.base_mm - c.margin_mm; if (lim > c.range_mm) lim = c.range_mm;
    if (mm < lim) {
      s.misses = 0; if (s.hits < c.hit_n) s.hits++;
      if (!s.occupied && s.hits >= c.hit_n) { s.occupied = 1; s.since_ms = now; }
      if (s.occupied) { s.last_on_ms = now; s.ever = 1; if (now - s.since_ms >= c.stuck_ms) { s.base_mm = mm; s.occupied = 0; s.hits = 0; } }
    } else {
      s.hits = 0; if (s.misses < c.miss_n) s.misses++;
      if (s.misses >= c.miss_n) { s.occupied = 0; if (mm > s.base_mm + c.margin_mm) s.base_mm = mm; }
    }
  }
  const lit = (st, i, now) => { const s = st.s[i]; return s.fault ? 0 : (s.occupied || (s.ever && now - s.last_on_ms < st.c.hold_ms)) ? 1 : 0; };
  function tick(st, now) {
    const c = st.c, n = c.n, on = []; let any = 0, sum = 0, dt = cl(now - st.t_ms, 0, 100); st.t_ms = now;
    for (let i = 0; i < n; i++) { on[i] = lit(st, i, now); any |= on[i]; }
    for (let i = 0; i < n; i++) {
      const s = st.s[i], nb = (i > 0 && on[i - 1]) || (i < n - 1 && on[i + 1]); let want = on[i];
      if (c.mode === 1 && nb) want = 1; if (c.mode === 2 && any) want = 1; if (s.fault && nb) want = 1;
      const target = (want ? c.level_pm : c.night_pm) * 100;
      if (target > s.level) { const d = q(100000 * dt / (c.fade_in_ms > 0 ? c.fade_in_ms : 1)); s.level = Math.min(target, s.level + d); }
      else if (target < s.level) { const d = q(100000 * dt / (c.fade_out_ms > 0 ? c.fade_out_ms : 1)); s.level = Math.max(target, s.level - d); }
      const lv = q(s.level / 100); s.pwm = q(q(lv * lv / 100) * PMAX / 10000); sum += q(s.pwm * c.led_ma / PMAX);
    }
    if (sum > c.limit_ma) { let tot = 0; for (let i = 0; i < n; i++) { st.s[i].pwm = q(st.s[i].pwm * c.limit_ma / sum); tot += q(st.s[i].pwm * c.led_ma / PMAX); } sum = tot; }
    st.total_ma = sum;
  }
  g.LS = { EMPTY, PMAX, defaults, init, calibrate, sample, tick };
})(typeof window !== 'undefined' ? window : globalThis);
