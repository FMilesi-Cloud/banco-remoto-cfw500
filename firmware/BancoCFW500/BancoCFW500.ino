// Arduino Mega 2560. Cargar con el variador desconectado durante las pruebas.
#include <Arduino.h>
#include <string.h>
#include <stdlib.h>

constexpr uint8_t PINES[] = {22, 23, 24, 25, 26, 27, 28, 29};
constexpr bool ACTIVO_EN_BAJO = true;  // Verificar en la placa antes de conectar los contactos.
constexpr uint8_t ON = ACTIVO_EN_BAJO ? LOW : HIGH;
constexpr uint8_t OFF = ACTIVO_EN_BAJO ? HIGH : LOW;
constexpr unsigned long PLAZO_MS = 1500;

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
    aplicar(0);
    ultimo = millis();
    responder();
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
  Serial.begin(115200);
  Serial.println(F("READY BANCO-MEGA-1"));
}

void loop() {
  if (mascara && millis() - ultimo >= PLAZO_MS) aplicar(0);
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
