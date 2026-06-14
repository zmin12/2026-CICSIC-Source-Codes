#include <WiFi.h>
#include <WebServer.h>
#include <PubSubClient.h>
#include <time.h> // Required for real-world time tracking
#include <Preferences.h>
#include <NTPClient.h>
#include <WiFiUdp.h>

Preferences preferences;
WiFiUDP ntpUDP;
// Sync time every 60 seconds, adjusted for your timezone offset in seconds (e.g., Vancouver is -25200 for PDT)
NTPClient timeClient(ntpUDP, "pool.ntp.org", -25200, 60000); 

enum LockState { IDLE, LOCKING, UNLOCKING };
const unsigned long LOCK_TIMEOUT_MS = 5000;

struct Locker {
  int id;
  int controlPin;
  int sensorPin;
  LockState currentAction;
  unsigned long actionStartTime;
  
  // --- New Schedule Tracking Fields ---
  int schHour;          // Stored scheduled hour (0-23), -1 if disabled
  int schMin;           // Stored scheduled minute (0-59), -1 if disabled
  bool reminderActive;  // Tracks if this specific container's yellow banner is active
  bool alarmTriggeredToday; // Prevents the alarm from firing repeatedly during that same minute
};

const int NUM_LOCKERS = 4;
Locker lockers[NUM_LOCKERS] = {
  {1, 4,  5,  IDLE, 0, -1, -1, false, false},
  {2, 16, 17, IDLE, 0, -1, -1, false, false},
  {3, 18, 19, IDLE, 0, -1, -1, false, false},
  {4, 21, 22, IDLE, 0, -1, -1, false, false}
};

// --- Network & MQTT Configuration ---
const char* ssid = "<Replace this with your own Wi-Fi name>";
const char* password = "<Replace this with your own Wi-Fi password>";

IPAddress mqtt_broker(0, 0, 0, 0); // Replace this with your own verified working IP structure!
const int mqtt_port = 1883;
const char* mqtt_topic_pub = "esp32/locker";
const char* mqtt_topic_sub = "esp32/commands";

// --- Time Zone Configuration ---
const char* ntpServer = "pool.ntp.org";
const long gmtOffset_sec = 28800;      
const int daylightOffset_sec = 0;

WiFiClient espClient;
PubSubClient mqttClient(espClient);
WebServer server(80);

// --- Global Tracking State ---
unsigned long lastMqttPublish = 0;
unsigned long lastReconnectAttempt = 0;

String bootTime = "Synchronizing...";
String lastMqttConnectTime = "Never";
bool wasMqttConnected = false;

// ==========================================
// 1. Time Helper Function
// ==========================================
String getFormattedTime() {
  struct tm timeinfo;
  if (!getLocalTime(&timeinfo)) {
    return "Time Sync Error";
  }
  char timeStringBuff[50];
  // Formats as: YYYY-MM-DD HH:MM:SS
  strftime(timeStringBuff, sizeof(timeStringBuff), "%Y-%m-%d %H:%M:%S", &timeinfo);
  return String(timeStringBuff);
}

// ==========================================
// 2. MQTT Callback & Tracking Logic
// ==========================================
void mqttCallback(char* topic, byte* payload, unsigned int length) {
  String message = "";
  for (int i = 0; i < length; i++) {
    message += (char)payload[i];
  }

  int targetId = -1;
  
  if (sscanf(topic, "esp32/lock/%d/set", &targetId) == 1) {
    int arrayIndex = -1;
    for (int i = 0; i < NUM_LOCKERS; i++) {
      if (lockers[i].id == targetId) {
        arrayIndex = i;
        break;
      }
    }

    if (arrayIndex != -1) {
      // NEW: Read the physical world before accepting orders
      bool isPhysicallyLocked = (digitalRead(lockers[arrayIndex].sensorPin) == LOW);

      if (message == "LOCK" && lockers[arrayIndex].currentAction == IDLE) {
        if (isPhysicallyLocked) {
          Serial.printf("Command Ignored: Locker %d is ALREADY locked.\n", targetId);
        } else {
          Serial.printf("MQTT Command: LOCKING Locker %d\n", targetId);
          digitalWrite(lockers[arrayIndex].controlPin, HIGH); 
          lockers[arrayIndex].currentAction = LOCKING;
          lockers[arrayIndex].actionStartTime = millis();
        }
      } 
      else if (message == "UNLOCK" && lockers[arrayIndex].currentAction == IDLE) {
        if (!isPhysicallyLocked) {
          Serial.printf("Command Ignored: Locker %d is ALREADY unlocked.\n", targetId);
        } else {
          Serial.printf("MQTT Command: UNLOCKING Locker %d\n", targetId);
          digitalWrite(lockers[arrayIndex].controlPin, LOW); 
          lockers[arrayIndex].currentAction = UNLOCKING;
          lockers[arrayIndex].actionStartTime = millis();
        }
      }
    }
  }
}

void reconnectMqtt() {
  unsigned long now = millis();
  if (now - lastReconnectAttempt > 5000) {
    lastReconnectAttempt = now;
    Serial.print("Attempting MQTT connection...");
    String clientId = "ESP32-Swagger-" + String(random(0xffff), HEX);
    
    // --- THE MAGIC HAPPENS HERE ---
    // mqttClient.connect(clientID, willTopic, willQoS, willRetain, willMessage)
    // We set retain to 'true' so anyone who connects later instantly sees the last known status.
    if (mqttClient.connect(clientId.c_str(), "esp32/status", 0, true, "Offline")) {
      Serial.println("connected");
      
      // The moment we successfully connect, we override the Will and announce we are Online!
      // We also retain this message so the dashboard knows we are live.
      mqttClient.publish("esp32/status", "Online", true);
      
      // Listen for set commands for ANY locker ID (1, 2, 3, or 4)
      mqttClient.subscribe("esp32/lock/+/set");
      
      // Log the exact time this connection succeeded
      lastMqttConnectTime = getFormattedTime();
    } else {
      Serial.print("failed, state: ");
      Serial.println(mqttClient.state());
    }
  }
}

// NEW: Endpoint to check system times and telemetry states
void handleApiStatus() {
  unsigned long totalSeconds = millis() / 1000;
  unsigned long days = totalSeconds / 86400;
  unsigned long hours = (totalSeconds % 86400) / 3600;
  unsigned long minutes = (totalSeconds % 3600) / 60;
  unsigned long seconds = totalSeconds % 60;

  String uptimeString = String(days) + "d " + String(hours) + "h " + String(minutes) + "m " + String(seconds) + "s";

  String json = "{";
  json += "\"system_status\": \"Online\",";
  json += "\"current_time\": \"" + getFormattedTime() + "\",";
  json += "\"boot_time\": \"" + bootTime + "\",";
  json += "\"uptime\": \"" + uptimeString + "\",";
  json += "\"mqtt_status\": \"" + String(mqttClient.connected() ? "Connected" : "Disconnected") + "\",";
  json += "\"last_mqtt_handshake\": \"" + lastMqttConnectTime + "\"";
  json += "}";
  
  server.send(200, "application/json", json);
}

void handleApiPublish() {
  if (server.hasArg("plain")) {
    String payload = server.arg("plain");
    if (mqttClient.connected()) {
      mqttClient.publish("esp32/custom_publish", payload.c_str());
      server.send(200, "application/json", "{\"status\": \"Published to MQTT\"}");
    } else {
      server.send(503, "application/json", "{\"error\": \"MQTT not connected\"}");
    }
  } else {
    server.send(400, "application/json", "{\"error\": \"No payload provided\"}");
  }
}

// ==========================================
// 3. Updated Swagger Specification
// ==========================================
const char* swaggerJSON = R"rawliteral(
{
  "openapi": "3.0.0",
  "info": {
    "title": "ESP32 Time & Status Monitor",
    "version": "1.1.0",
    "description": "Exposing internal health metrics and tracking connection histories."
  },
  "paths": {
    "/status": {
      "get": {
        "summary": "Get device health, clock synchronization, and connection uptimes",
        "responses": { "200": { "description": "Success" } }
      }
    },
    "/api/lock/toggle": {
      "post": {
        "summary": "Toggle a specific locker (Lock/Unlock)",
        "description": "Provide a Locker ID (1-4) to toggle its state.",
        "parameters": [
          {
            "name": "id",
            "in": "query",
            "required": true,
            "description": "The ID of the locker to control (1, 2, 3, or 4)",
            "schema": {
              "type": "integer",
              "enum": [1, 2, 3, 4]
            }
          }
        ],
        "responses": { 
          "200": { "description": "Success - Sequence Initiated" },
          "400": { "description": "Error - Hardware busy or missing ID" },
          "404": { "description": "Error - Locker ID not found" }
        }
      }
    },
  }
}
)rawliteral";

const char* swaggerHTML = R"rawliteral(
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>ESP32 Diagnostics</title>
  <link rel="stylesheet" href="https://unpkg.com/swagger-ui-dist@5.0.0/swagger-ui.css" />
</head>
<body>
  <div id="offline-banner" style="display:none; background:red; color:white; text-align:center; padding:10px; font-weight:bold; position:fixed; top:0; width:100%; z-index:9999;">⚠️ ESP32 CONNECTION LOST - DEVICE OFFLINE ⚠️</div>
  <div id="unlock-banner" style="display:none; background:#4CAF50; color:white; text-align:center; padding:10px; font-weight:bold; position:fixed; top:0; width:100%; z-index:9998; box-shadow: 0px 4px 6px rgba(0,0,0,0.3);"></div>
  <div id="reminder-banner" style="display:none; background:#FFC107; color:black; text-align:center; padding:10px; font-weight:bold; position:fixed; top:0; width:100%; z-index:9997; box-shadow:0px 4px 6px rgba(0,0,0,0.3);">
    ⚠️ REMINDER: Take medication from: <span id="reminder-list" style="text-decoration:underline;"></span> ⚠️
  </div>

  <div style="position:fixed; bottom:20px; right:20px; background:white; padding:15px; border-radius:8px; box-shadow:0px 4px 12px rgba(0,0,0,0.2); z-index:9000; font-family:sans-serif; border: 2px solid #2196F3; width:280px;">
    <h4 style="margin:0 0 10px 0; color:#2196F3; text-align:center;">💊 Quad-Container Medical Hub</h4>
    
    <div id="scheduler-rows">
      </div>
    
    <button onclick="saveAllSchedules()" style="width:100%; background:#2196F3; color:white; border:none; padding:8px; border-radius:4px; cursor:pointer; font-weight:bold; margin-top:10px;">💾 Save All to ESP32 Flash</button>
  </div>

  <div id="swagger-ui"></div>
  
  <script src="https://unpkg.com/swagger-ui-dist@5.0.0/swagger-ui-bundle.js" crossorigin></script>
  <script>
    // 1. Initialize the Swagger UI
    window.onload = () => {
      window.ui = SwaggerUIBundle({ url: '/swagger.json', dom_id: '#swagger-ui' });
    };

    // 2. The Live Watchdog Script
    const banner = document.getElementById('offline-banner');
    const originalBannerText = banner.innerText; 
    
    // NEW: The state tracker! This remembers if we are already offline.
    let isOffline = false; 
    
    setInterval(() => {
      const controller = new AbortController();
      const timeoutId = setTimeout(() => controller.abort(), 3000);

      fetch('/status', { 
        method: 'GET', 
        cache: 'no-store', 
        signal: controller.signal
      })
      .then(response => {
        clearTimeout(timeoutId);
        if(response.ok) {
          // If the ESP32 is alive, and we were previously offline: RESET everything!
          if (isOffline) {
            banner.innerText = originalBannerText; // Put the default text back
            banner.style.display = 'none';
            document.body.classList.remove('offline');
            isOffline = false; // Reset the tracker
          }
        } else {
          throw new Error('Bad Server Response');
        }
      })
      .catch(() => {
        // We are offline! 
        // Only grab the time and update the text if this is the FIRST time we noticed it.
        if (!isOffline) {
          const currentTime = new Date().toLocaleTimeString();
          banner.innerText = `⚠️ ESP32 CONNECTION LOST at ${currentTime} ⚠️`;
          banner.style.display = 'block';
          document.body.classList.add('offline');
          
          isOffline = true; // Lock the state so it doesn't update the time again!
        }
      });
    }, 4000);

    // 3. The Live Locker State Tracker
    const unlockBanner = document.getElementById('unlock-banner');
    let previousLockerStates = {};
    // NEW: We track if the banner is already showing for a specific locker
    let activeUnlockTimestamps = {}; 

    setInterval(() => {
      if (typeof isOffline !== 'undefined' && isOffline) {
         unlockBanner.style.display = 'none';
         return;
      }

      fetch('/api/state')
        .then(response => response.json())
        .then(data => {
          data.forEach(locker => {
            
            // Detect a fresh unlock event (Locker was locked, now it's open)
            if (previousLockerStates[locker.id] === true && locker.locked === false) {
              
              // Only set the time if we haven't already stored it for this locker
              if (!activeUnlockTimestamps[locker.id]) {
                activeUnlockTimestamps[locker.id] = new Date().toLocaleTimeString();
              }
              
              const time = activeUnlockTimestamps[locker.id];
              unlockBanner.innerText = `✅ Locker ${locker.id} was UNLOCKED at ${time} ✅`;
              unlockBanner.style.display = 'block';
              unlockBanner.dataset.activeLockerId = locker.id; 
            }
            
            // Detect a fresh lock event
            if (previousLockerStates[locker.id] === false && locker.locked === true) {
              // Reset the timestamp storage when it locks again
              activeUnlockTimestamps[locker.id] = null;
              
              if (unlockBanner.dataset.activeLockerId == locker.id) {
                unlockBanner.style.display = 'none';
              }
            }

            // Save the state for the next loop
            previousLockerStates[locker.id] = locker.locked;
          });
        })
        .catch(err => console.log("State polling paused"));
    }, 2000);

    const reminderBanner = document.getElementById('reminder-banner');
    const reminderListSpan = document.getElementById('reminder-list');
    
    let activeReminders = new Set(); 
    let spokenAlarms = new Set(); // Prevents browser voice loop spamming

    // 1. Build the UI grid dynamically on boot
    const containerDiv = document.getElementById('scheduler-rows');
    for(let i=1; i<=4; i++) {
      containerDiv.innerHTML += `
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px; font-size:13px;">
          <strong>Box ${i}:</strong>
          <input type="time" id="time-${i}" style="padding:2px;">
          <button id="btn-${i}" onclick="dismissBox(${i})" style="display:none; background:red; color:white; border:none; border-radius:3px; padding:2px 6px; cursor:pointer; font-size:11px;">Clear</button>
        </div>
      `;
    }

    // 2. Fetch data continuously from ESP32 telemetry
    setInterval(() => {
      fetch('/api/state')
        .then(res => res.json())
        .then(data => {
          activeReminders.clear();

          data.forEach(box => {
            // Populate current saved schedules out of flash into input fields on initial load
            const inputField = document.getElementById(`time-${box.id}`);
            if(!inputField.value && box.h !== -1) {
              inputField.value = `${String(box.h).padStart(2,'0')}:${String(box.m).padStart(2,'0')}`;
            }

            // Check if ESP32 flagged this specific container as a running reminder
            if(box.reminder) {
              activeReminders.add(box.id);
              document.getElementById(`btn-${box.id}`).style.display = "inline-block";
              
              // Non-blocking voice execution
              if (!spokenAlarms.has(box.id)) {
                spokenAlarms.add(box.id);
                speakNotification(box.id);
              }
            } else {
              document.getElementById(`btn-${box.id}`).style.display = "none";
              spokenAlarms.delete(box.id);
            }
          });

          // Update Yellow Banner view array dynamically without blocking
          if(activeReminders.size > 0) {
            reminderListSpan.innerText = "Container(s) " + Array.from(activeReminders).join(", ");
            reminderBanner.style.display = 'block';
          } else {
            reminderBanner.style.display = 'none';
          }
        });
    }, 2000);

    function speakNotification(id) {
      const speech = new SpeechSynthesisUtterance(`Attention. Please take your medicine from container ${id}.`);
      window.speechSynthesis.speak(speech);
    }

    function saveAllSchedules() {
      for(let i=1; i<=4; i++) {
        const val = document.getElementById(`time-${i}`).value;
        if(!val) continue;
        const [hour, minute] = val.split(':');
        
        const formData = new FormData();
        formData.append("id", i);
        formData.append("hour", parseInt(hour));
        formData.append("minute", parseInt(minute));

        fetch('/api/schedule/save', { method: 'POST', body: formData });
      }
      alert("Schedules safely written to ESP32 Flash memory!");
    }

    function dismissBox(id) {
      const formData = new FormData();
      formData.append("id", id);
      fetch('/api/schedule/dismiss', { method: 'POST', body: formData });
    }
  </script>
</body>
</html>
)rawliteral";

void setupLockHardware() {
  for (int i = 0; i < NUM_LOCKERS; i++) {
    pinMode(lockers[i].controlPin, OUTPUT);
    pinMode(lockers[i].sensorPin, INPUT_PULLUP);
    digitalWrite(lockers[i].controlPin, LOW); // Default all to locked
  }
}

void loadSchedulesFromFlash() {
  // Change true to false so the namespace is automatically created if missing!
  preferences.begin("med-schedules", false); 
  
  for (int i = 0; i < NUM_LOCKERS; i++) {
    String hKey = "h" + String(lockers[i].id);
    String mKey = "m" + String(lockers[i].id);
    lockers[i].schHour = preferences.getInt(hKey.c_str(), -1);
    lockers[i].schMin = preferences.getInt(mKey.c_str(), -1);
  }
  preferences.end();
}

void checkMedicalSchedules() {
  // ADD THIS LINE: Guard against calling network functions before Wi-Fi is ready
  if (WiFi.status() != WL_CONNECTED) return; 

  timeClient.update();
  int currentHour = timeClient.getHours();
  int currentMinute = timeClient.getMinutes();
  
  // Reset trigger flags at midnight
  if (currentHour == 0 && currentMinute == 0) {
    for (int i = 0; i < NUM_LOCKERS; i++) lockers[i].alarmTriggeredToday = false;
  }

  for (int i = 0; i < NUM_LOCKERS; i++) {
    if (lockers[i].schHour == -1 || lockers[i].schMin == -1) continue;

    if (currentHour == lockers[i].schHour && currentMinute == lockers[i].schMin) {
      if (!lockers[i].alarmTriggeredToday && lockers[i].currentAction == IDLE) {
        Serial.printf("⏰ ALARM! Container %d triggered!\n", lockers[i].id);
        
        digitalWrite(lockers[i].controlPin, HIGH);
        lockers[i].currentAction = LOCKING;
        lockers[i].actionStartTime = millis();
        
        lockers[i].reminderActive = true;       
        lockers[i].alarmTriggeredToday = true;   
      }
    }
  }
}

// ==========================================
// Setup and Main Loop
// ==========================================
void setup() {
  Serial.begin(115200);
  
  // 1. Initialize physical pins and hardware structures first
  setupLockHardware();
  
  // 2. Load schedules from Flash memory (Safe to do before Wi-Fi)
  loadSchedulesFromFlash(); 

  // 3. Fire up the Wi-Fi hardware interface
  WiFi.begin(ssid, password); // Replace with your actual SSID and Password variables
  
  Serial.print("Connecting to Wi-Fi...");
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println("\nWi-Fi Connected successfully!");

  // 4. CRITICAL FIX: Only initialize the NTP network time client NOW
  timeClient.begin();

  // Save schedule endpoint
  server.on("/api/schedule/save", HTTP_POST, []() {
    if (!server.hasArg("id") || !server.hasArg("hour") || !server.hasArg("minute")) {
      server.send(400, "application/json", "{\"error\":\"Missing fields\"}");
      return;
    }
    int id = server.arg("id").toInt();
    int h = server.arg("hour").toInt();
    int m = server.arg("minute").toInt();

    preferences.begin("med-schedules", false); // Open in Write mode
    for (int i = 0; i < NUM_LOCKERS; i++) {
      if (lockers[i].id == id) {
        lockers[i].schHour = h;
        lockers[i].schMin = m;
        lockers[i].alarmTriggeredToday = false; // Reset flag for new schedule
        
        preferences.putInt(("h" + String(id)).c_str(), h);
        preferences.putInt(("m" + String(id)).c_str(), m);
        break;
      }
    }
    preferences.end();
    server.send(200, "application/json", "{\"status\":\"Schedule saved to Flash\"}");
  });

  // Clear/Dismiss alert endpoint
  server.on("/api/schedule/dismiss", HTTP_POST, []() {
    int id = server.arg("id").toInt();
    for (int i = 0; i < NUM_LOCKERS; i++) {
      if (lockers[i].id == id) { lockers[i].reminderActive = false; break; }
    }
    server.send(200, "application/json", "{\"status\":\"Dismissed\"}");
  });

  // Upgrade the Telemetry endpoint to expose schedule states
  server.on("/api/state", HTTP_GET, []() {
    String json = "[";
    for (int i = 0; i < NUM_LOCKERS; i++) {
      bool isLocked = (digitalRead(lockers[i].sensorPin) == LOW);
      json += "{\"id\":" + String(lockers[i].id) + 
              ",\"locked\":" + (isLocked ? "true" : "false") + 
              ",\"reminder\":" + (lockers[i].reminderActive ? "true" : "false") + 
              ",\"h\":" + String(lockers[i].schHour) + 
              ",\"m\":" + String(lockers[i].schMin) + "}";
      if (i < NUM_LOCKERS - 1) json += ",";
    }
    json += "]";
    server.send(200, "application/json", json);
  });

  // 2. Initialize and Sync Real Time via NTP
  configTime(gmtOffset_sec, daylightOffset_sec, ntpServer);
  Serial.print("Synchronizing internal clock with NTP");
  
  // Wait until time is gathered successfully
  struct tm timeinfo;
  while (!getLocalTime(&timeinfo)) {
    delay(500);
    Serial.print(".");
  }
  Serial.println("\nTime Synchronized!");
  bootTime = getFormattedTime(); // Mark down exactly when the program setup completed

  // 3. Setup MQTT
  mqttClient.setServer(mqtt_broker, mqtt_port);
  mqttClient.setCallback(mqttCallback);

  // 4. Define HTTP Routes
  server.on("/status", HTTP_GET, handleApiStatus);
  server.on("/publish", HTTP_POST, handleApiPublish);
  server.on("/swagger.json", HTTP_GET, []() { server.send(200, "application/json", swaggerJSON); });
  server.on("/docs", HTTP_GET, []() { server.send(200, "text/html", swaggerHTML); });
  
  // Single endpoint to toggle the lock automatically
  server.on("/api/lock/toggle", HTTP_POST, []() {
    // Check if the user provided an ID parameter
    if (!server.hasArg("id")) {
      server.send(400, "application/json", "{\"error\":\"Missing locker ID\"}");
      return;
    }

    int targetId = server.arg("id").toInt();
  
    // Find the correct locker in our array
    int arrayIndex = -1;
    for (int i = 0; i < NUM_LOCKERS; i++) {
      if (lockers[i].id == targetId) {
        arrayIndex = i;
        break;
      }
    }

    // Ensure the ID exists
    if (arrayIndex == -1) {
      server.send(404, "application/json", "{\"error\":\"Locker not found\"}");
      return;
    }

    // Ensure this specific locker isn't already busy
    if (lockers[arrayIndex].currentAction != IDLE) {
      server.send(400, "application/json", "{\"error\":\"This locker is currently busy\"}");
      return;
    }

    // Execute the toggle logic for this specific locker
    bool isPhysicallyLocked = (digitalRead(lockers[arrayIndex].sensorPin) == LOW);

    if (isPhysicallyLocked) {
      digitalWrite(lockers[arrayIndex].controlPin, LOW); 
      lockers[arrayIndex].currentAction = UNLOCKING;
      lockers[arrayIndex].actionStartTime = millis();
      server.send(200, "application/json", "{\"status\":\"Unlocking sequence initiated\"}");
    } else {
      digitalWrite(lockers[arrayIndex].controlPin, HIGH); 
      lockers[arrayIndex].currentAction = LOCKING;
      lockers[arrayIndex].actionStartTime = millis();
      server.send(200, "application/json", "{\"status\":\"Locking sequence initiated\"}");
    }
  });

  server.begin();
  Serial.println("System Ready. View diagnostics at http://" + WiFi.localIP().toString() + "/docs");
}

void handleLockState() {
  unsigned long currentTime = millis();

  // Check every locker, one by one, continuously
  for (int i = 0; i < NUM_LOCKERS; i++) {
    
    // Skip if this locker isn't doing anything
    if (lockers[i].currentAction == IDLE) continue; 

    bool isPhysicallyLocked = (digitalRead(lockers[i].sensorPin) == LOW);
    
    // Create the dynamic MQTT topic for this specific locker (e.g., "esp32/lock/1/status")
    String statusTopic = "esp32/lock/" + String(lockers[i].id) + "/status";

    // --- Check for Success (ACK) ---
    if (lockers[i].currentAction == LOCKING && isPhysicallyLocked) {
      Serial.printf("Success: Locker %d Engaged.\n", lockers[i].id);
      mqttClient.publish(statusTopic.c_str(), "ACK_LOCKED");
      lockers[i].currentAction = IDLE;
    } 
    else if (lockers[i].currentAction == UNLOCKING && !isPhysicallyLocked) {
      Serial.printf("Success: Locker %d Released.\n", lockers[i].id);
      mqttClient.publish(statusTopic.c_str(), "ACK_UNLOCKED");
      lockers[i].currentAction = IDLE;
    }

    // --- Check for Timeout (Error) ---
    if (currentTime - lockers[i].actionStartTime >= LOCK_TIMEOUT_MS) {
      Serial.printf("ERROR: Locker %d Mechanism Timeout!\n", lockers[i].id);
      digitalWrite(lockers[i].controlPin, LOW); // Cut power
      mqttClient.publish(statusTopic.c_str(), "ERR_TIMEOUT");
      lockers[i].currentAction = IDLE;
    }
  }
}

// Make sure to call our new clock checker loop continuously!
void loop() {
  server.handleClient();
  handleLockState();
  checkMedicalSchedules(); // <-- Added to background execution
}
