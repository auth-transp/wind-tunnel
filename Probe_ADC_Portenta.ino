// Portenta H7 @ 1 kHz ADC, 16-bit → print "time_us,voltage,speed" each line

const int   analogPin        = A0;    // ADC input
const float referenceVoltage = 3.3;   // VREF = 3.3 V
const int   adcBits          = 16;    // full 0–65535 range
const uint32_t maxCount      = (1UL << adcBits) - 1;

unsigned long lastMicros = 0;

void setup() {
  // 1) Configure ADC for 16-bit readings
  analogReadResolution(adcBits);

  // 2) Start native USB at 1 000 000 baud
  SerialUSB.begin(1000000);
  while (!SerialUSB) {
    ; // wait for host to open
  }

  // 3) Print header once (so Python can pick column names)
  SerialUSB.println("time_us,voltage,speed");
}

void loop() {
  unsigned long nowUs = micros();

  // 4) Only sample once per 1000 µs (1 ms) → 1 kHz
  if (nowUs - lastMicros < 1000) {
    return;
  }
  lastMicros = nowUs;

  // 5) Read raw 16-bit ADC and convert to voltage
  uint16_t raw = analogRead(analogPin);  
  float voltage = raw * (referenceVoltage / maxCount);

  // 6) Format the line as: "<time_us>,<voltage>,<speed>\n"
  //    (We’ll leave <speed> as 0.000 here; Python will override this column later if desired)
  char buf[32];
  int len = snprintf(buf, sizeof(buf),
                     "%lu,%.3f,0.000\n",
                     nowUs, voltage);

  // 7) Send the entire line in one shot
  SerialUSB.write((uint8_t*)buf, len);

  // No further delay: the (nowUs – lastMicros) check enforces 1 ms gap exactly
}
