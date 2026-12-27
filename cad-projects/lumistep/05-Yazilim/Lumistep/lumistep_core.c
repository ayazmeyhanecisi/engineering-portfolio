#include "lumistep_core.h"

static int clampi(int v, int lo, int hi) { return v < lo ? lo : (v > hi ? hi : v); }

void ls_defaults(ls_config *c) {
  c->n = 10;          c->mode = 0;
  c->range_mm = 900;  c->margin_mm = 60;
  c->hit_n = 2;       c->miss_n = 3;
  c->hold_ms = 1200;  c->fade_in_ms = 150;  c->fade_out_ms = 900;
  c->level_pm = 1000; c->night_pm = 0;
  c->stuck_ms = 300000L;
  c->fault_n = 10;
  c->led_ma = 333;    c->limit_ma = 3600;
}

void ls_init(ls_state *st, const ls_config *c) {
  int i;
  st->c = *c;
  st->c.n = clampi(st->c.n, 1, LS_MAX);
  st->t_ms = 0;
  st->total_ma = 0;
  for (i = 0; i < LS_MAX; i++) {
    ls_step *s = &st->s[i];
    s->base_mm = LS_EMPTY; s->last_mm = LS_EMPTY;
    s->hits = s->misses = s->errors = 0;
    s->occupied = s->fault = s->ever = 0;
    s->since_ms = s->last_on_ms = 0;
    s->level = 0; s->pwm = 0;
  }
}

void ls_calibrate(ls_state *st, int i, int empty_mm) {
  ls_step *s;
  if (i < 0 || i >= st->c.n) return;
  s = &st->s[i];
  s->base_mm = empty_mm < 0 ? LS_EMPTY : clampi(empty_mm, 0, LS_EMPTY);
  s->hits = s->misses = 0;
  s->occupied = 0;
  s->ever = 0;
}

void ls_sample(ls_state *st, int i, int mm, long now_ms) {
  ls_step *s;
  int near_limit, seen;
  if (i < 0 || i >= st->c.n) return;
  s = &st->s[i];
  if (mm < 0) {                       /* okunamadi: son karari bozma, say */
    if (s->errors < st->c.fault_n) s->errors++;
    if (s->errors >= st->c.fault_n) { s->fault = 1; s->occupied = 0; s->hits = 0; }
    return;
  }
  s->errors = 0; s->fault = 0;
  s->last_mm = mm;
  near_limit = s->base_mm - st->c.margin_mm;
  if (near_limit > st->c.range_mm) near_limit = st->c.range_mm;
  seen = mm < near_limit;
  if (seen) {
    s->misses = 0;
    if (s->hits < st->c.hit_n) s->hits++;
    if (!s->occupied && s->hits >= st->c.hit_n) { s->occupied = 1; s->since_ms = now_ms; }
    if (s->occupied) {
      s->last_on_ms = now_ms; s->ever = 1;
      if (now_ms - s->since_ms >= st->c.stuck_ms) {  /* saksi, kutu...: yeni "bos" bu */
        s->base_mm = mm; s->occupied = 0; s->hits = 0;
      }
    }
  } else {
    s->hits = 0;
    if (s->misses < st->c.miss_n) s->misses++;
    if (s->misses >= st->c.miss_n) {
      s->occupied = 0;
      if (mm > s->base_mm + st->c.margin_mm) s->base_mm = mm;  /* esya kalkti: bos olcumu geri ac */
    }
  }
}

static int lit(const ls_state *st, int i, long now_ms) {
  const ls_step *s = &st->s[i];
  if (s->fault) return 0;
  return s->occupied || (s->ever && now_ms - s->last_on_ms < st->c.hold_ms);
}

void ls_tick(ls_state *st, long now_ms) {
  int i, any = 0, n = st->c.n;
  int on[LS_MAX];
  long dt = now_ms - st->t_ms;
  long sum = 0;
  if (dt < 0) dt = 0;
  if (dt > 100) dt = 100;
  st->t_ms = now_ms;
  for (i = 0; i < n; i++) { on[i] = lit(st, i, now_ms); any |= on[i]; }
  for (i = 0; i < n; i++) {
    ls_step *s = &st->s[i];
    int nb = (i > 0 && on[i - 1]) || (i < n - 1 && on[i + 1]);
    int want = on[i];
    int target, d, lv;
    if (st->c.mode == 1 && nb) want = 1;
    if (st->c.mode == 2 && any) want = 1;
    if (s->fault && nb) want = 1;      /* sensoru bozuk basamak karanlik kalmasin */
    target = (want ? st->c.level_pm : st->c.night_pm) * 100;
    if (target > s->level) {
      d = (int)(100000L * dt / (st->c.fade_in_ms > 0 ? st->c.fade_in_ms : 1));
      s->level = s->level + d > target ? target : s->level + d;
    } else if (target < s->level) {
      d = (int)(100000L * dt / (st->c.fade_out_ms > 0 ? st->c.fade_out_ms : 1));
      s->level = s->level - d < target ? target : s->level - d;
    }
    lv = s->level / 100;               /* 0..1000; goz icin karesel egri */
    s->pwm = (int)((long)(lv * lv / 100) * LS_PWM_MAX / 10000L);
    sum += (long)s->pwm * st->c.led_ma / LS_PWM_MAX;
  }
  if (sum > st->c.limit_ma) {          /* guc kaynagini koru: hepsini ayni oranda kis */
    long lim = st->c.limit_ma, tot = 0;
    for (i = 0; i < n; i++) {
      st->s[i].pwm = (int)((long)st->s[i].pwm * lim / sum);
      tot += (long)st->s[i].pwm * st->c.led_ma / LS_PWM_MAX;
    }
    sum = tot;
  }
  st->total_ma = (int)sum;
}
