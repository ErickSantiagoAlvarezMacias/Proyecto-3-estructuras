/*
 * ============================================================================
 * FIRMWARE DEFINITIVO SCOTT RUSSELL - ESP32-S3 (USB CDC + DUAL-CORE + 200 Hz)
 * ============================================================================
 * Configuración en Tools:
 *  - Board: ESP32S3 Dev Module
 *  - USB CDC On Boot: Enabled
 *  - Flash Size: 16MB (128Mb)
 *  - PSRAM: OPI PSRAM
 * ============================================================================
 */

#include <Arduino.h>
#include <Wire.h>
#include <Adafruit_VL53L0X.h>

// ---------------- PINES ----------------
const int PIN_IN1 = 7;
const int PIN_IN2 = 5;
const int PIN_ENA = 6;

const int PIN_AS5600_SDA = 8;
const int PIN_AS5600_SCL = 9;
const uint8_t AS5600_ADDR = 0x36;

const int PIN_VL53_SDA = 17;
const int PIN_VL53_SCL = 18;

// ---------------- REGISTROS AS5600 ----------------
const uint8_t AS5600_REG_STATUS    = 0x0B;
const uint8_t AS5600_REG_RAW_ANGLE = 0x0C;
const uint8_t AS5600_REG_AGC       = 0x1A;
const uint8_t AS5600_REG_MAGNITUDE = 0x1B;

// ---------------- VARIABLES GLOBALES ----------------
Adafruit_VL53L0X lox = Adafruit_VL53L0X();

volatile uint16_t latest_laser_mm = 0;
volatile uint16_t latest_as5600_raw = 0;
volatile uint8_t  latest_as5600_status = 0;
volatile bool     vl53_ok = false;
volatile bool     as5600_ok = false;

enum MotorState { STATE_STOP = 0, STATE_EXTEND = 1, STATE_RETRACT = -1 };
MotorState targetState = STATE_STOP;
MotorState currentState = STATE_STOP;

int targetPWM = 220;
float currentPWM = 0.0f;
bool rampMode = false;
bool isStreaming = false;
bool stoppingRamp = false;

const uint32_t SAMPLE_PERIOD_US = 5000;   // 200 Hz en captura
const uint32_t LIVE_PERIOD_US   = 100000; // 10 Hz en monitor en vivo
uint32_t lastSampleTimeUs = 0;
uint32_t lastLiveTimeUs   = 0;
uint32_t streamStartTimeUs = 0;

// ---------------- CONFIGURACIÓN PWM ----------------
const int PWM_FREQ = 20000;
const int PWM_RES  = 8;
const int PWM_CHAN = 0;

void initPWM() {
  #if ESP_ARDUINO_VERSION >= ESP_ARDUINO_VERSION_VAL(3, 0, 0)
    ledcAttach(PIN_ENA, PWM_FREQ, PWM_RES);
  #else
    ledcSetup(PWM_CHAN, PWM_FREQ, PWM_RES);
    ledcAttachPin(PIN_ENA, PWM_CHAN);
  #endif
}

void writePWM(int duty) {
  duty = constrain(duty, 0, 255);
  #if ESP_ARDUINO_VERSION >= ESP_ARDUINO_VERSION_VAL(3, 0, 0)
    ledcWrite(PIN_ENA, duty);
  #else
    ledcWrite(PWM_CHAN, duty);
  #endif
}

// ---------------- LECTURA DEL AS5600 (BUS 0) ----------------
void leerAS5600Completo() {
  Wire.beginTransmission(AS5600_ADDR);
  Wire.write(AS5600_REG_STATUS); // Lee STATUS (0x0B), RAW_H (0x0C) y RAW_L (0x0D) de una vez
  if (Wire.endTransmission(true) != 0) {
    as5600_ok = false;
    return;
  }
  if (Wire.requestFrom(AS5600_ADDR, (uint8_t)3) == 3) {
    uint8_t status = Wire.read();
    uint8_t h = Wire.read();
    uint8_t l = Wire.read();
    latest_as5600_status = status;
    latest_as5600_raw = ((uint16_t)(h & 0x0F) << 8) | l;
    as5600_ok = true;
  } else {
    as5600_ok = false;
  }
}

uint8_t readAS5600Register8(uint8_t reg) {
  Wire.beginTransmission(AS5600_ADDR);
  Wire.write(reg);
  if (Wire.endTransmission(true) != 0) return 0;
  if (Wire.requestFrom(AS5600_ADDR, (uint8_t)1) == 1) return Wire.read();
  return 0;
}

uint16_t readAS5600Register16(uint8_t reg) {
  Wire.beginTransmission(AS5600_ADDR);
  Wire.write(reg);
  if (Wire.endTransmission(true) != 0) return 0;
  if (Wire.requestFrom(AS5600_ADDR, (uint8_t)2) == 2) {
    uint8_t h = Wire.read();
    uint8_t l = Wire.read();
    return ((uint16_t)(h & 0x0F) << 8) | l;
  }
  return 0;
}

// ---------------- TAREA DEL LÁSER EN NÚCLEO 0 (BUS 1) ----------------
void TaskLaser(void *pvParameters) {
  VL53L0X_RangingMeasurementData_t measure;

  for (;;) {
    if (vl53_ok) {
      lox.rangingTest(&measure, false);
      if (measure.RangeStatus != 4 && measure.RangeMilliMeter < 2000) {
        latest_laser_mm = measure.RangeMilliMeter;
      }
      vTaskDelay(pdMS_TO_TICKS(5));
    } else {
      // Si estaba desconectado, verificar suavemente si ya responde en 0x29
      Wire1.beginTransmission(0x29);
      if (Wire1.endTransmission() == 0) {
        if (lox.begin(0x29, false, &Wire1)) {
          vl53_ok = true;
        }
      }
      vTaskDelay(pdMS_TO_TICKS(500));
    }
  }
}

// ---------------- CONTROL DEL PUENTE H L298N ----------------
void applyMotorHardware(MotorState state, int pwmVal) {
  if (state == STATE_EXTEND && pwmVal > 0) {
    digitalWrite(PIN_IN1, HIGH);
    digitalWrite(PIN_IN2, LOW);
    writePWM(pwmVal);
  } else if (state == STATE_RETRACT && pwmVal > 0) {
    digitalWrite(PIN_IN1, LOW);
    digitalWrite(PIN_IN2, HIGH);
    writePWM(pwmVal);
  } else {
    digitalWrite(PIN_IN1, LOW);
    digitalWrite(PIN_IN2, LOW);
    writePWM(0);
  }
}

void updateMotorDynamics() {
  if (!rampMode) {
    currentState = targetState;
    currentPWM = (targetState == STATE_STOP) ? 0.0f : (float)targetPWM;
    applyMotorHardware(currentState, (int)currentPWM);
    return;
  }

  const float stepPWM = (float)targetPWM / 80.0f; // Rampa de 0.4 s
  if (targetState != STATE_STOP) {
    currentState = targetState;
    currentPWM += stepPWM;
    if (currentPWM > targetPWM) currentPWM = targetPWM;
    applyMotorHardware(currentState, (int)currentPWM);
  } else {
    if (currentPWM > 0.0f) {
      currentPWM -= stepPWM;
      if (currentPWM <= 0.0f) {
        currentPWM = 0.0f;
        currentState = STATE_STOP;
        applyMotorHardware(STATE_STOP, 0);
        if (stoppingRamp) {
          isStreaming = false;
          stoppingRamp = false;
        }
      } else {
        applyMotorHardware(currentState, (int)currentPWM);
      }
    } else {
      currentState = STATE_STOP;
      applyMotorHardware(STATE_STOP, 0);
      if (stoppingRamp) {
        isStreaming = false;
        stoppingRamp = false;
      }
    }
  }
}

// ---------------- AUTODIAGNÓSTICO (PRUEBAS T1 y T2) ----------------
void runDiagnostics() {
  leerAS5600Completo();
  uint8_t status = latest_as5600_status;
  bool md = (status >> 5) & 0x01;
  bool ml = (status >> 4) & 0x01;
  bool mh = (status >> 3) & 0x01;
  uint8_t agc = readAS5600Register8(AS5600_REG_AGC);
  uint16_t mag = readAS5600Register16(AS5600_REG_MAGNITUDE);

  Serial.print("DIAG:");
  Serial.print("AS5600_I2C="); Serial.print(as5600_ok ? "OK(0x36)" : "FAIL");
  Serial.print(",VL53_I2C=");  Serial.print(vl53_ok ? "OK(0x29)" : "FAIL");
  Serial.print(",STATUS_HEX=0x"); Serial.print(status, HEX);
  Serial.print(",MD="); Serial.print(md);
  Serial.print(",ML="); Serial.print(ml);
  Serial.print(",MH="); Serial.print(mh);
  Serial.print(",AGC="); Serial.print(agc);
  Serial.print(",MAG="); Serial.print(mag);
  Serial.print(",RAW="); Serial.print(latest_as5600_raw);
  Serial.print(",LASER_MM="); Serial.println(latest_laser_mm);
}

// ---------------- COMANDOS SERIALES ----------------
void processSerialCommand(String cmd) {
  cmd.trim();
  if (cmd.length() == 0) return;
  char c = cmd.charAt(0);

  if (c == 'e' || c == 'U') {
    stoppingRamp = false;
    targetState = STATE_EXTEND;
    if (!isStreaming) {
      streamStartTimeUs = micros();
      lastSampleTimeUs = streamStartTimeUs;
      isStreaming = true;
    }
  } 
  else if (c == 'r' || c == 'D') {
    stoppingRamp = false;
    targetState = STATE_RETRACT;
    if (!isStreaming) {
      streamStartTimeUs = micros();
      lastSampleTimeUs = streamStartTimeUs;
      isStreaming = true;
    }
  } 
  else if (c == 's' || c == 'S') {
    targetState = STATE_STOP;
    if (rampMode && currentPWM > 0.0f) {
      stoppingRamp = true;
    } else {
      currentState = STATE_STOP;
      currentPWM = 0.0f;
      applyMotorHardware(STATE_STOP, 0);
      isStreaming = false;
    }
  } 
  else if (c == 'p' || c == 'P') {
    targetPWM = constrain(cmd.substring(1).toInt(), 0, 255);
  } 
  else if (c == 'm' || c == 'M') {
    rampMode = (cmd.substring(1).toInt() == 1);
  } 
  else if (c == 't' || c == 'T') {
    targetState = STATE_STOP;
    applyMotorHardware(STATE_STOP, 0);
    streamStartTimeUs = micros();
    lastSampleTimeUs = streamStartTimeUs;
    isStreaming = true;
  } 
  else if (c == 'd' || c == 'D') {
    isStreaming = false;
    applyMotorHardware(STATE_STOP, 0);
    runDiagnostics();
  } 
  else if (c == 'q' || c == 'Q') {
    leerAS5600Completo();
    Serial.print("SNAP:");
    Serial.print(latest_as5600_raw);
    Serial.print(",");
    Serial.println(latest_laser_mm);
  }
}

// ---------------- SETUP (MISMA INICIALIZACIÓN QUE YA FUNCIONÓ) ----------------
void setup() {
  Serial.begin(115200);
  delay(1000);

  pinMode(PIN_IN1, OUTPUT);
  pinMode(PIN_IN2, OUTPUT);
  digitalWrite(PIN_IN1, LOW);
  digitalWrite(PIN_IN2, LOW);
  initPWM();
  writePWM(0);

  // Protección contra bloqueos por cables sueltos en protoboard
  Wire.setTimeOut(20);
  Wire1.setTimeOut(20);

  // Iniciar ambos buses I2C en setup() como en el código de prueba
  Wire.begin(PIN_AS5600_SDA, PIN_AS5600_SCL, 100000);
  Wire1.begin(PIN_VL53_SDA, PIN_VL53_SCL, 100000);

  leerAS5600Completo();

  // Iniciar el VL53L0X en setup() verificando primero presencia en 0x29
  Wire1.beginTransmission(0x29);
  if (Wire1.endTransmission() == 0) {
    if (lox.begin(0x29, false, &Wire1)) {
      vl53_ok = true;
    }
  }

  // Lanzar lectura continua del láser en el Núcleo 0
  xTaskCreatePinnedToCore(
    TaskLaser,
    "TaskLaser",
    4096,
    NULL,
    1,
    NULL,
    0
  );
}

// ---------------- LOOP PRINCIPAL (NÚCLEO 1) ----------------
void loop() {
  if (Serial.available() > 0) {
    String cmd = Serial.readStringUntil('\n');
    processSerialCommand(cmd);
  }

  uint32_t nowUs = micros();

  // MODO 1: Captura de alta velocidad a 200 Hz (cada 5000 us)
  if (isStreaming) {
    if ((uint32_t)(nowUs - lastSampleTimeUs) >= SAMPLE_PERIOD_US) {
      lastSampleTimeUs += SAMPLE_PERIOD_US;
      if ((uint32_t)(nowUs - lastSampleTimeUs) > SAMPLE_PERIOD_US * 4) {
        lastSampleTimeUs = nowUs;
      }

      updateMotorDynamics();
      leerAS5600Completo();

      int signedPWM = 0;
      if (currentState == STATE_EXTEND)  signedPWM = (int)currentPWM;
      if (currentState == STATE_RETRACT) signedPWM = -(int)currentPWM;

      uint32_t elapsedUs = nowUs - streamStartTimeUs;

      Serial.print(elapsedUs);
      Serial.print(',');
      Serial.print(latest_as5600_raw);
      Serial.print(',');
      Serial.print(latest_laser_mm);
      Serial.print(',');
      Serial.println(signedPWM);
    }
  } 
  // MODO 2: Monitor en Tiempo Real a 10 Hz cuando está en reposo
  else {
    if ((uint32_t)(nowUs - lastLiveTimeUs) >= LIVE_PERIOD_US) {
      lastLiveTimeUs = nowUs;
      leerAS5600Completo();

      Serial.print("LIVE:");
      Serial.print(latest_as5600_raw);
      Serial.print(',');
      Serial.print(latest_laser_mm);
      Serial.print(',');
      Serial.print(latest_as5600_status);
      Serial.print(',');
      Serial.print(as5600_ok ? 1 : 0);
      Serial.print(',');
      Serial.println(vl53_ok ? 1 : 0);
    }
  }
}
