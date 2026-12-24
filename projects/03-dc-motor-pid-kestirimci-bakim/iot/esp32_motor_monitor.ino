// ESP32 – DC motor hız PID + durum izleme TASLAĞI
// !!! DERLENMEDİ ve DONANIMDA DENENMEDİ. Simülasyondaki algoritmanın gömülü karşılığıdır.
// Donanım (varsayım): enkoderli DC motor, H-köprü sürücü (PWM + DIR), ACS712 akım sensörü, ADXL335 ivmeölçer.
// Kazançlar run_all.py'nin optimize sonucundan alınmalı ve gerçek motor için yeniden tanılanmalıdır.

#include <Arduino.h>

const int PIN_PWM = 25, PIN_DIR = 26, PIN_ENC_A = 34, PIN_CUR = 35, PIN_VIB = 32;
const float DT = 0.001f;           // 1 ms kontrol periyodu
const float V_MAX = 12.0f;
const float COUNTS_PER_RAD = 1000.0f / (2 * PI);   // enkoder çözünürlüğüne göre düzenle
float Kp = 45.2f, Ki = 158.6f, Kd = 1.96f, Tf = 0.01f;   // optimize kazançlar (simülasyon)

volatile long encCount = 0;
void IRAM_ATTR onEnc() { encCount++; }

float I_term = 0, D_term = 0, y_prev = 0, ref = 1.0f;
long lastCount = 0;
float curBase = 0, curSum = 0; int curN = 0;

void setup() {
  Serial.begin(115200);
  pinMode(PIN_DIR, OUTPUT);
  pinMode(PIN_ENC_A, INPUT);
  attachInterrupt(digitalPinToInterrupt(PIN_ENC_A), onEnc, RISING);
  ledcAttach(PIN_PWM, 20000, 10);
}

void loop() {
  static uint32_t t0 = micros();
  if (micros() - t0 < DT * 1e6) return;
  t0 += DT * 1e6;

  long c = encCount;
  float w = (c - lastCount) / COUNTS_PER_RAD / DT;
  lastCount = c;

  float e = ref - w;
  D_term = (Tf * D_term - Kd * (w - y_prev)) / (Tf + DT);
  y_prev = w;
  float v_unsat = Kp * e + I_term + D_term;
  float v = constrain(v_unsat, -V_MAX, V_MAX);
  bool sat = (v != v_unsat);
  if (!sat || (v_unsat > V_MAX && e < 0) || (v_unsat < -V_MAX && e > 0)) I_term += Ki * e * DT;  // anti-windup

  digitalWrite(PIN_DIR, v >= 0);
  ledcWrite(PIN_PWM, (int)(fabs(v) / V_MAX * 1023));

  // durum izleme: 1 s ortalama akım → seri port (sunucu/MQTT tarafında RUL modeli)
  float cur = (analogRead(PIN_CUR) / 4095.0f * 3.3f - 1.65f) / 0.185f;
  curSum += cur; curN++;
  if (curN >= 1000) {
    float curAvg = curSum / curN;
    if (curBase == 0) curBase = curAvg;
    Serial.printf("{\"w\":%.3f,\"i\":%.3f,\"i_rel\":%.3f,\"vib\":%d}\n", w, curAvg, curAvg / curBase - 1, analogRead(PIN_VIB));
    curSum = 0; curN = 0;
  }
}
