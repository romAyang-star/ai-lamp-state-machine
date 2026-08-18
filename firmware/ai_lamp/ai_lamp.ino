// ai_lamp.ino —— AI 智能灯固件（重写版）
//
// 功能：
//   1. WiFi + HTTP 控制（兼容原固件 API）：
//        GET /set?color=RED|YELLOW|GREEN|OFF&mode=ON|FLASH[&freq=Hz]  -> OK
//        GET /status  -> {"color":"RED","mode":"ON","freq":1.00}
//        GET /reset   -> 重新连接 WiFi（用于换网）
//        GET /        -> 简单控制网页
//   2. 串口有线控制（新增！）：115200 波特率，文本命令：
//        set RED ON | set RED FLASH 2 | set YELLOW ON | set GREEN ON | set OFF
//        status          -> 打印当前状态
//        help            -> 命令列表
//      （串口与 HTTP 等效，可完全脱离 WiFi 使用）
//   3. WiFi 保活：每 10 秒检查连接，断开自动重连（原固件掉线自愈差的问题）
//
// 接线（按你的硬件）：
//   ESP32 D25 -> 继电器 IN1 -> NO1 -> 灯红线（红）
//   ESP32 D26 -> 继电器 IN2 -> NO2 -> 灯黄线（黄）
//   ESP32 D27 -> 继电器 IN3 -> NO3 -> 灯绿线（绿）
//   继电器 DC+ 接 5V / VIN，DC- 接 GND（共地）
//
// 编译环境：Arduino IDE / arduino-cli，板型 esp32:esp32:esp32（Dev Module）
// 烧录前把下面的 WiFi 配置改成你自己的。

#include <WiFi.h>
#include <WebServer.h>

// ---------- 配置 ----------
const char* WIFI_SSID = "your_wifi_ssid";      // ← 改成你的 WiFi
const char* WIFI_PASS = "your_wifi_password"; // ← 改成你的密码
const int   LED_RED    = 25;   // 红
const int   LED_YELLOW = 26;   // 黄
const int   LED_GREEN  = 27;   // 绿
const int   BAUD       = 115200;

// ---------- 状态 ----------
String curColor = "OFF";
String curMode  = "ON";
float  curFreq  = 1.0f;
unsigned long lastFlash = 0;
bool   flashOn = false;
unsigned long lastWifiCheck = 0;

WebServer server(80);

// ---------- LED 控制 ----------
void setLamp(const String& color, const String& mode, float freq) {
  curColor = color; curMode = mode; curFreq = freq;
  flashOn = false;
  // 非闪烁时直接设电平；闪烁由 updateLamp() 周期性翻转
  if (mode == "FLASH") {
    digitalWrite(LED_RED, LOW);
    digitalWrite(LED_YELLOW, LOW);
    digitalWrite(LED_GREEN, LOW);
    lastFlash = millis();
    flashOn = true;
  } else if (color == "OFF") {
    digitalWrite(LED_RED, LOW);
    digitalWrite(LED_YELLOW, LOW);
    digitalWrite(LED_GREEN, LOW);
  } else if (color == "RED") {
    digitalWrite(LED_RED, HIGH);
    digitalWrite(LED_YELLOW, LOW);
    digitalWrite(LED_GREEN, LOW);
  } else if (color == "YELLOW") {
    digitalWrite(LED_RED, LOW);
    digitalWrite(LED_YELLOW, HIGH);
    digitalWrite(LED_GREEN, LOW);
  } else if (color == "GREEN") {
    digitalWrite(LED_RED, LOW);
    digitalWrite(LED_YELLOW, LOW);
    digitalWrite(LED_GREEN, HIGH);
  }
}

// 闪烁刷新（非阻塞）：freq Hz -> 半周期 1000/(2*freq) ms
void updateLamp() {
  if (curMode == "FLASH" && curFreq > 0.01f) {
    unsigned long half = (unsigned long)(500.0f / curFreq);
    if (millis() - lastFlash >= half) {
      lastFlash = millis();
      flashOn = !flashOn;
      digitalWrite(LED_RED, (curColor == "RED" && flashOn) ? HIGH : LOW);
      digitalWrite(LED_YELLOW, (curColor == "YELLOW" && flashOn) ? HIGH : LOW);
      digitalWrite(LED_GREEN, (curColor == "GREEN" && flashOn) ? HIGH : LOW);
    }
  }
}

// ---------- WiFi 保活 ----------
void ensureWifi() {
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("[wifi] disconnected, reconnecting...");
    WiFi.disconnect();
    WiFi.mode(WIFI_STA);
    WiFi.begin(WIFI_SSID, WIFI_PASS);
  }
}

// ---------- HTTP ----------
String statusJson() {
  String s = "{\"color\":\"" + curColor + "\",\"mode\":\"" + curMode + "\",\"freq\":";
  s += String(curFreq, 2) + "}";
  return s;
}

void handleSet() {
  String color = server.hasArg("color") ? server.arg("color") : "OFF";
  String mode  = server.hasArg("mode")  ? server.arg("mode")  : "ON";
  float  freq  = server.hasArg("freq")  ? server.arg("freq").toFloat() : 1.0f;
  color.toUpperCase(); mode.toUpperCase();
  setLamp(color, mode, freq);
  server.send(200, "text/plain", "OK");
}

void handleStatus() {
  server.send(200, "application/json", statusJson());
}

void handleReset() {
  server.send(200, "text/plain", "OK, reconnecting...");
  WiFi.disconnect();
  delay(200);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
}

void handleRoot() {
  String html = "<!doctype html><meta charset=utf-8><title>AI Lamp</title><body style='font:16px sans-serif'>"
    "<h2>AI Lamp</h2><p id=s>...</p>"
    "<button onclick=\"set('RED','ON')\">RED ON</button> "
    "<button onclick=\"set('YELLOW','ON')\">YELLOW ON</button> "
    "<button onclick=\"set('GREEN','ON')\">GREEN ON</button> "
    "<button onclick=\"set('OFF','ON')\">OFF</button><br>"
    "<button onclick=\"set('RED','FLASH',2)\">RED FLASH 2Hz</button> "
    "<button onclick=\"set('GREEN','FLASH',1)\">GREEN FLASH 1Hz</button>"
    "<script>function set(c,m,f){fetch('/set?color='+c+'&mode='+m+(f?'&freq='+f:'')).then(r=>r.text()).then(refresh)}"
    "function refresh(){fetch('/status').then(r=>r.json()).then(j=>s.textContent=j.color+' '+j.mode)}"
    "setInterval(refresh,2000);refresh()</script></body>";
  server.send(200, "text/html", html);
}

// ---------- 串口命令（有线控制）----------
void handleSerialLine(String line) {
  line.trim();
  if (line.length() == 0) return;
  String cmd = line; cmd.toLowerCase();
  if (cmd == "help" || cmd == "?") {
    Serial.println("commands: set <RED|YELLOW|GREEN|OFF> <ON|FLASH> [freq] | status | help");
  } else if (cmd == "status") {
    Serial.println("status: " + statusJson());
  } else if (cmd.startsWith("set ")) {
    String rest = line.substring(4);
    rest.trim();
    int sp = rest.indexOf(' ');
    if (sp < 0) { Serial.println("ERR: usage: set <COLOR> <ON|FLASH> [freq]"); return; }
    String color = rest.substring(0, sp); color.toUpperCase();
    String mode  = rest.substring(sp + 1); mode.trim(); mode.toUpperCase();
    float freq = 1.0f;
    int sp2 = mode.indexOf(' ');
    if (sp2 >= 0) { freq = mode.substring(sp2 + 1).toFloat(); mode = mode.substring(0, sp2); }
    if (mode == "FLASH") { /* keep freq */ } else { freq = 1.0f; }
    setLamp(color, mode, freq);
    Serial.println("OK: " + statusJson());
  } else {
    Serial.println("ERR: unknown, try help");
  }
}

// ---------- 主流程 ----------
void setup() {
  Serial.begin(BAUD);
  pinMode(LED_RED, OUTPUT);
  pinMode(LED_YELLOW, OUTPUT);
  pinMode(LED_GREEN, OUTPUT);
  setLamp("OFF", "ON", 1.0f);

  Serial.println("\r\nAI Lamp firmware v2 (WiFi + serial)");
  Serial.print("Connecting to WiFi: ");
  Serial.println(WIFI_SSID);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  int tries = 0;
  while (WiFi.status() != WL_CONNECTED && tries < 40) {
    delay(500);
    Serial.print(".");
    tries++;
  }
  Serial.println();
  if (WiFi.status() == WL_CONNECTED) {
    Serial.print("Connected! IP: ");
    Serial.println(WiFi.localIP());
  } else {
    Serial.println("WiFi failed, serial control still works");
  }

  server.on("/set", handleSet);
  server.on("/status", handleStatus);
  server.on("/reset", handleReset);
  server.on("/", handleRoot);
  server.begin();
  Serial.println("HTTP server ready");
}

void loop() {
  server.handleClient();
  updateLamp();

  // WiFi 保活：每 10 秒检查
  if (millis() - lastWifiCheck > 10000) {
    lastWifiCheck = millis();
    ensureWifi();
  }

  // 串口命令
  if (Serial.available()) {
    static String buf = "";
    while (Serial.available()) {
      char c = (char)Serial.read();
      if (c == '\n') { handleSerialLine(buf); buf = ""; }
      else if (c != '\r') buf += c;
    }
  }
}
