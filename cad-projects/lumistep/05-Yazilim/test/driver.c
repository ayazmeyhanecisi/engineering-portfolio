/* stdin: "C n mode range margin hit miss hold fin fout level night stuck fault led limit" | "K i mm" | "S i mm t" | "T t" */
#include <stdio.h>
#include "../Lumistep/lumistep_core.h"
int main(void) {
  static ls_state st; ls_config c; char k; int i, a, b; long t;
  ls_defaults(&c); ls_init(&st, &c);
  while (scanf(" %c", &k) == 1) {
    if (k == 'C') {
      if (scanf("%d %d %d %d %d %d %d %d %d %d %d %d %d %d %d", &c.n, &c.mode, &c.range_mm, &c.margin_mm, &c.hit_n, &c.miss_n, &c.hold_ms,
          &c.fade_in_ms, &c.fade_out_ms, &c.level_pm, &c.night_pm, &c.stuck_ms, &c.fault_n, &c.led_ma, &c.limit_ma) != 15) return 2;
      ls_init(&st, &c);
    } else if (k == 'K') { if (scanf("%d %d", &a, &b) != 2) return 2; ls_calibrate(&st, a, b); }
    else if (k == 'S') { if (scanf("%d %d %ld", &a, &b, &t) != 3) return 2; ls_sample(&st, a, b, t); }
    else if (k == 'T') {
      if (scanf("%ld", &t) != 1) return 2;
      ls_tick(&st, t);
      printf("%d", st.total_ma);
      for (i = 0; i < st.c.n; i++) printf(" %d", st.s[i].pwm + 10000 * st.s[i].occupied + 100000 * st.s[i].fault);
      printf("\n");
    }
  }
  return 0;
}
