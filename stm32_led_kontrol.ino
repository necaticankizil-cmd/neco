void setup() {
  Serial1.begin(9600);
  pinMode(PC13, OUTPUT);
  digitalWrite(PC13, LOW);
  delay(1000);
  digitalWrite(PC13, HIGH);
}

void loop() {
  if (Serial1.available() > 0) {
    char c = Serial1.read();
    if (c == '1') {
      digitalWrite(PC13, LOW);
    } else if (c == '0') {
      digitalWrite(PC13, HIGH);
    }
  }
}
