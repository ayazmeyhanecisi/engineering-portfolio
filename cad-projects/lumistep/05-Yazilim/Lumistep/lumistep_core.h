/* LUMISTEP karar cekirdegi - donanimdan bagimsiz C.
   Ayni dosya hem ESP32'de calisir hem bilgisayarda test edilir. Tum hesap tam sayi. */
#ifndef LUMISTEP_CORE_H
#define LUMISTEP_CORE_H
#ifdef __cplusplus
extern "C" {
#endif

#define LS_MAX 16            /* en cok basamak */
#define LS_EMPTY 2000        /* "hedef yok" mesafesi, mm */
#define LS_PWM_MAX 4095      /* 12 bit */

typedef struct {
  int n;            /* basamak sayisi */
  int mode;         /* 0: yalniz basilan  1: basilan + komsulari  2: biri basinca hepsi */
  int range_mm;     /* basamak genisligi; bundan uzagi gorme */
  int margin_mm;    /* bos olcumden en az bu kadar yakinsa "ayak var" */
  int hit_n;        /* yakmak icin arka arkaya olcum */
  int miss_n;       /* "ayak gitti" icin arka arkaya olcum */
  int hold_ms;      /* ayak gidince bekleme */
  int fade_in_ms;
  int fade_out_ms;
  int level_pm;     /* tam parlaklik, binde */
  int night_pm;     /* bosta gece isigi, binde (0 = kapali) */
  int stuck_ms;     /* bu kadar kesintisiz dolu = birakilmis esya */
  int fault_n;      /* arka arkaya bu kadar okuma hatasi = arizali sensor */
  int led_ma;       /* bir basamagin tam parlaklik akimi */
  int limit_ma;     /* toplam akim siniri */
} ls_config;

typedef struct {
  int base_mm;      /* bos basamak olcumu */
  int last_mm;
  int hits, misses, errors;
  int occupied;     /* ayak var */
  int fault;
  long since_ms;    /* dolu olma ani */
  long last_on_ms;  /* son dolu gorulen an */
  int ever;         /* en az bir kez doldu */
  int level;        /* 0..100000 dogrusal parlaklik */
  int pwm;          /* 0..LS_PWM_MAX */
} ls_step;

typedef struct {
  ls_config c;
  ls_step s[LS_MAX];
  long t_ms;
  int total_ma;
} ls_state;

void ls_defaults(ls_config *c);
void ls_init(ls_state *st, const ls_config *c);
void ls_calibrate(ls_state *st, int i, int empty_mm);
/* mm < 0: haberlesme hatasi. mm >= LS_EMPTY: hedef yok (basamak bos). */
void ls_sample(ls_state *st, int i, int mm, long now_ms);
/* 10-20 ms'de bir cagirin; s[i].pwm degerlerini gunceller. */
void ls_tick(ls_state *st, long now_ms);

#ifdef __cplusplus
}
#endif
#endif
