// Arduino Mega 2560. Cargar con el variador desconectado durante las pruebas.
#include <Arduino.h>
#include <Wire.h>
#include <string.h>
#include <stdlib.h>

constexpr uint8_t PINES[] = {22, 23, 24, 25, 26, 27, 28, 29};
constexpr bool ACTIVO_EN_BAJO = true;  // Verificar en la placa antes de conectar los contactos.
constexpr uint8_t ON = ACTIVO_EN_BAJO ? LOW : HIGH;
constexpr uint8_t OFF = ACTIVO_EN_BAJO ? HIGH : LOW;
constexpr unsigned long PLAZO_MS = 1500;

constexpr uint8_t DIRECCION_DAC = 0x60;
uint16_t codigoDac = 0;
bool dacDetectado = false;
uint8_t mascara = 0;
unsigned long ultimo = 0;
char linea[16];
uint8_t largo = 0;
bool desborde = false;

void aplicar(uint8_t nueva) {
  // Quitar marcha antes de cambiar otros contactos. Dar marcha al final.
  if (!(nueva & 1)) digitalWrite(PINES[0], OFF);
  for (uint8_t i = 1; i < 4; ++i) {
    digitalWrite(PINES[i], nueva & (1 << i) ? ON : OFF);
  }
  if (nueva & 1) digitalWrite(PINES[0], ON);
  mascara = nueva;
}

bool escribirDac(uint16_t codigo) {
  Wire.beginTransmission(DIRECCION_DAC);
  Wire.write(static_cast<uint8_t>(codigo >> 8));
  Wire.write(static_cast<uint8_t>(codigo));
  if (Wire.endTransmission() != 0) return false;
  dacDetectado = true;
  if (Wire.requestFrom(DIRECCION_DAC, static_cast<uint8_t>(3)) != 3) return false;
  Wire.read();
  const uint16_t alto = Wire.read();
  const uint16_t bajo = Wire.read();
  if (((alto << 4) | (bajo >> 4)) != codigo) return false;
  codigoDac = codigo;
  return true;
}

void desactivar() {
  aplicar(0);
  if (dacDetectado) escribirDac(0);
}

void responder() {
  Serial.print(F("STATE "));
  Serial.println(mascara);
}

void procesar() {
  if (desborde) {
    Serial.println(F("ERR"));
  } else if (!strcmp(linea, "PING")) {
    ultimo = millis();
    responder();
  } else if (!strcmp(linea, "OFF")) {
    desactivar();
    ultimo = millis();
    responder();
  } else if (largo >= 5 && largo <= 8 && !strncmp(linea, "DAC ", 4)
             && strspn(linea + 4, "0123456789") == static_cast<size_t>(largo - 4)) {
    const int codigo = atoi(linea + 4);
    if (codigo > 4095 || !escribirDac(static_cast<uint16_t>(codigo))) {
      desactivar();
      Serial.println(F("ERR DAC"));
      return;
    }
    ultimo = millis();
    Serial.print(F("DAC "));
    Serial.println(codigoDac);
  } else if ((largo == 9 || largo == 10) && !strncmp(linea, "SET ", 4)
             && linea[4] >= '1' && linea[4] <= '4' && linea[5] == ' '
             && (linea[6] == '0' || linea[6] == '1') && linea[7] == ' '
             && linea[8] >= '0' && linea[8] <= '9'
             && (largo == 9 || (linea[9] >= '0' && linea[9] <= '9'))) {
    if (atoi(linea + 8) != mascara) {
      Serial.println(F("ERR"));
      return;
    }
    const uint8_t bit = 1 << (linea[4] - '1');
    aplicar(linea[6] == '1' ? mascara | bit : mascara & ~bit);
    ultimo = millis();
    responder();
  } else {
    Serial.println(F("ERR"));
  }
}

void setup() {
  for (uint8_t pin : PINES) {
    digitalWrite(pin, OFF);
    pinMode(pin, OUTPUT);
  }
  Wire.begin();
  Wire.setWireTimeout(25000, true);
  escribirDac(0);
  Serial.begin(115200);
  Serial.println(F("READY BANCO-MEGA-1"));
}

void loop() {
  if ((mascara || codigoDac) && millis() - ultimo >= PLAZO_MS) desactivar();
  if (!Serial.available()) return;
  const char c = Serial.read();
  if (c == '\r') return;
  if (c == '\n') {
    linea[largo] = '\0';
    procesar();
    largo = 0;
    desborde = false;
  } else if (largo < sizeof(linea) - 1 && c >= ' ' && c <= '~') {
    linea[largo++] = c;
  } else {
    desborde = true;
  }
}
