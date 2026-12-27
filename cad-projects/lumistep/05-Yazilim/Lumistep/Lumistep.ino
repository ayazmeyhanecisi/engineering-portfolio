/* ALLOYDRIVE LUMISTEP - ESP32 beyin yazilimi
   Kart     : "ESP32 Dev Module" (38 pin ESP32-WROOM), Arduino-ESP32 cekirdegi 3.x
   Kutuphane: "VL53L1X" by Pololu (Kutuphane Yoneticisi'nden)
   Karar mantigi lumistep_core.c icindedir; burada yalniz donanim var. */
#include <Wire.h>
#include <Preferences.h>
#include <VL53L1X.h>
#include "lumistep_core.h"

// ---------------- baglanti (rapordaki tabloyla ayni) ----------------
static const int  N = 10;
static const int  LED_PIN[N] = {13, 16, 17, 18, 19, 23, 25, 26, 27, 32};  // basamak 1..10 MOSFET girisleri
static const int  SDA_PIN = 21, SCL_PIN = 22;
static const int  BTN_PIN = 33;            // buton: pin - GND
static const int  LDR_PIN = 34;            // TEMT6000 OUT
static const int  STAT_PIN = 2;            // kart ustu LED
static const byte MUX_ADDR[2] = {0x70, 0x71};   // 2. TCA9548A'da A0 = 3V3
// basamak i -> coklayici i/8, kanal i%8  (1-8: 0x70 SD0-SD7, 9-10: 0x71 SD0-SD1)

static VL53L1X  tof[N];
static bool     tofOk[N];
static uint32_t lastData[N];
static uint32_t nextTry[N];
static ls_state st;
static ls_config cfg;
static Preferences nvs;
static int darkOnly = 0;                   // >0: yalniz ortam isigi bu ADC degerinin altindayken calis
static bool daylight = false;
static bool logOn = false;

static bool muxSelect(int step) {          // step < 0: hepsi kapali
  bool ok = true;
  for (int m = 0; m < 2; m++) {
    Wire.beginTransmission(MUX_ADDR[m]);
    Wire.write((step >= 0 && step / 8 == m) ? (1 << (step % 8)) : 0);
    ok &= Wire.endTransmission() == 0;
  }
  return ok;
}

static bool sensorStart(int i) {
  tofOk[i] = false;
  if (!muxSelect(i)) return false;
  tof[i].setTimeout(60);
  if (!tof[i].init()) return false;
  tof[i].setDistanceMode(VL53L1X::Short);          // 1,3 m'ye kadar, gun isigina en dayanikli mod
  tof[i].setMeasurementTimingBudget(33000);
  tof[i].setROISize(4, 4);                         // gorus acisi 27 -> 15 derece
  tof[i].startContinuous(50);
  lastData[i] = millis();
  return tofOk[i] = true;
}

// Yeni olcum varsa true; mm = mesafe, LS_EMPTY = hedef yok
static bool sensorRead(int i, int &mm) {
  if (!muxSelect(i) || !tof[i].dataReady()) return false;
  uint16_t r = tof[i].read(false);
  if (tof[i].last_status != 0) return false;
  switch (tof[i].ranging_data.range_status) {
    case VL53L1X::RangeValid:
    case VL53L1X::RangeValidMinRangeClipped:
    case VL53L1X::RangeValidNoWrapCheckFail: mm = r; break;
    default:                                 mm = LS_EMPTY; break;
  }
  return true;
}

static void calibrate() {                          // MERDIVEN BOSKEN cagirin (~2 sn)
  Serial.println("Kalibrasyon: merdivende kimse olmasin...");
  for (int i = 0; i < N; i++) {
    int best = LS_EMPTY, got = 0;
    uint32_t t0 = millis();
    while (tofOk[i] && got < 4 && millis() - t0 < 300) {
      int mm;
      if (sensorRead(i, mm)) { if (mm < best) best = mm; got++; }
      delay(2);
    }
    ls_calibrate(&st, i, best);
    char k[8]; snprintf(k, sizeof k, "b%d", i);
    nvs.putInt(k, best);
    lastData[i] = millis();
    Serial.printf("  basamak %2d: bos = %d mm%s\n", i + 1, best, tofOk[i] ? "" : "  SENSOR YOK");
  }
}

static void saveCfg() { nvs.putBytes("cfg", &st.c, sizeof(ls_config)); nvs.putInt("dark", darkOnly); }

static void allOutputs() { for (int i = 0; i < N; i++) ledcWrite(LED_PIN[i], daylight ? 0 : st.s[i].pwm); }

static void selfTest() {                           // acilista isiklar sirayla yanar
  for (int i = 0; i < N; i++) { ledcWrite(LED_PIN[i], 1200); delay(90); ledcWrite(LED_PIN[i], 0); }
}

static void help() {
  Serial.println("Komutlar: ? | d durum | l canli kayit ac/kapa | k kalibrasyon | m 0/1/2 mod | p 1..100 parlaklik% |"
                 " n 0..20 gece isigi% | h ms bekleme | g 0..4095 karanlik esigi (0=her zaman) | r fabrika ayari");
}

static void status() {
  Serial.printf("mod %d, akim %d mA, isik %d\n", st.c.mode, st.total_ma, analogRead(LDR_PIN));
  for (int i = 0; i < N; i++) {
    const ls_step &s = st.s[i];
    Serial.printf("  %2d: %4d mm (bos %4d) %s pwm %4d %s\n", i + 1, s.last_mm, s.base_mm, s.occupied ? "DOLU" : "bos ", s.pwm, s.fault ? "ARIZA" : "");
  }
}

static void handleSerial() {
  static char buf[32]; static int len = 0;
  while (Serial.available()) {
    char ch = Serial.read();
    if (ch != '\n' && ch != '\r') { if (len < 31) buf[len++] = ch; continue; }
    if (!len) continue;
    buf[len] = 0; len = 0;
    int v = atoi(buf + 1);
    switch (buf[0]) {
      case 'd': status(); return;
      case 'l': logOn = !logOn; return;
      case 'k': calibrate(); return;
      case 'm': st.c.mode = constrain(v, 0, 2); break;
      case 'p': st.c.level_pm = constrain(v, 1, 100) * 10; break;
      case 'n': st.c.night_pm = constrain(v, 0, 20) * 10; break;
      case 'h': st.c.hold_ms = constrain(v, 0, 60000); break;
      case 'g': darkOnly = constrain(v, 0, 4095); break;
      case 'r': ls_defaults(&st.c); st.c.n = N; darkOnly = 0; break;
      default: help(); return;
    }
    saveCfg(); Serial.println("tamam");
  }
}

static void handleButton(uint32_t now) {           // kisa: mod degistir, 3 sn: kalibrasyon
  static uint32_t t0 = 0; static bool longDone = false;
  bool down = digitalRead(BTN_PIN) == LOW;
  if (down && !t0) { t0 = now ? now : 1; longDone = false; }
  if (down && !longDone && now - t0 > 3000) { longDone = true; calibrate(); }
  if (!down && t0) {
    if (!longDone && now - t0 > 40) { st.c.mode = (st.c.mode + 1) % 3; saveCfg(); Serial.printf("mod %d\n", st.c.mode); }
    t0 = 0;
  }
}

static void handleAmbient(uint32_t now) {          // yalniz isiklar sonukken olc: kendi isigini gunduz sanmasin
  static uint32_t t = 0;
  if (now - t < 500) return;
  t = now;
  if (darkOnly == 0) { daylight = false; return; }
  if (st.total_ma > 0 && !daylight) return;
  int a = analogRead(LDR_PIN);
  daylight = daylight ? a > darkOnly * 8 / 10 : a > darkOnly;
}

void setup() {
  for (int i = 0; i < N; i++) { pinMode(LED_PIN[i], OUTPUT); digitalWrite(LED_PIN[i], LOW); }
  Serial.begin(115200);
  pinMode(BTN_PIN, INPUT_PULLUP);
  pinMode(STAT_PIN, OUTPUT);
  for (int i = 0; i < N; i++) { ledcAttach(LED_PIN[i], 1000, 12); ledcWrite(LED_PIN[i], 0); }
  selfTest();

  Wire.begin(SDA_PIN, SCL_PIN, 100000);            // uzun kablo: 100 kHz'i gecmeyin
  Wire.setTimeOut(20);

  ls_defaults(&cfg); cfg.n = N;
  nvs.begin("lumistep", false);
  if (nvs.getBytesLength("cfg") == sizeof(ls_config)) nvs.getBytes("cfg", &cfg, sizeof(ls_config));
  cfg.n = N;
  darkOnly = nvs.getInt("dark", 0);
  ls_init(&st, &cfg);

  bool first = !nvs.isKey("b0");
  for (int i = 0; i < N; i++) {
    bool ok = sensorStart(i);
    Serial.printf("Sensor %2d: %s\n", i + 1, ok ? "tamam" : "BULUNAMADI (kablo / coklayici kanalini kontrol edin)");
    char k[8]; snprintf(k, sizeof k, "b%d", i);
    ls_calibrate(&st, i, nvs.getInt(k, LS_EMPTY));
  }
  if (first) calibrate();
  help();
}

void loop() {
  static uint32_t tTick = 0, tLog = 0;
  static int i = 0;
  uint32_t now = millis();

  // her turda bir sensor: 10 sensor ~20-30 ms'de dolasilir
  if (tofOk[i]) {
    int mm;
    if (sensorRead(i, mm)) { lastData[i] = now; ls_sample(&st, i, mm, now); }
    else if (now - lastData[i] > 250) { lastData[i] = now; ls_sample(&st, i, -1, now); }
    if (st.s[i].fault) { tofOk[i] = false; nextTry[i] = now + 30000; }
  } else if ((int32_t)(now - nextTry[i]) >= 0) {   // arizali sensoru 30 sn'de bir yeniden dene
    if (!sensorStart(i)) {
      nextTry[i] = millis() + 30000;
      for (int k = 0; k < st.c.fault_n; k++) ls_sample(&st, i, -1, now);
    }
  }
  i = (i + 1) % N;

  now = millis();
  if (now - tTick >= 10) { tTick = now; ls_tick(&st, now); allOutputs(); }
  handleButton(now);
  handleSerial();
  handleAmbient(now);

  bool fault = false;
  for (int k = 0; k < N; k++) fault |= st.s[k].fault;
  digitalWrite(STAT_PIN, fault ? (now / 150) % 2 : (now / 1000) % 2);   // hizli: ariza, yavas: normal

  if (logOn && now - tLog >= 200) {
    tLog = now;
    for (int k = 0; k < N; k++) Serial.printf("%d%s ", st.s[k].last_mm, st.s[k].occupied ? "*" : "");
    Serial.printf("| %d mA\n", st.total_ma);
  }
}
