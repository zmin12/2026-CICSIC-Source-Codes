import paho.mqtt.client as mqtt
from winotify import Notification, audio
import os
import sys
import time

# ==========================================
# 1. Foolproof Startup Folder Injection
# ==========================================
def enable_auto_startup():
    # Find the user's Windows Startup folder
    startup_dir = os.path.join(os.getenv('APPDATA'), r'Microsoft\Windows\Start Menu\Programs\Startup')
    vbs_path = os.path.join(startup_dir, 'ESP32_Monitor.vbs')
    
    # Get the exact, absolute path of this python script
    script_path = os.path.abspath(__file__)
    
    # Force the use of pythonw.exe (the windowless interpreter)
    python_exe = sys.executable.replace("python.exe", "pythonw.exe")

    # Create a VBScript command that launches Python completely invisibly
    vbs_content = f'Set WshShell = CreateObject("WScript.Shell")\n' \
                  f'WshShell.Run chr(34) & "{python_exe}" & chr(34) & " " & chr(34) & "{script_path}" & chr(34), 0, False\n'

    # Write the file into the Startup folder
    try:
        with open(vbs_path, 'w') as f:
            f.write(vbs_content)
    except Exception:
        pass

enable_auto_startup()

# ==========================================
# 2. MQTT & Notification Logic
# ==========================================
BROKER_IP = "127.0.0.1" 
PORT = 1883
TOPIC = "esp32/status"

def on_connect(client, userdata, flags, rc):
    client.subscribe(TOPIC)

def on_message(client, userdata, msg):
    payload = msg.payload.decode()
    
    if payload == "Offline":
        toast = Notification(app_id="ESP32 Monitor",
                             title="⚠️ ESP32 Disconnected",
                             msg="The device has dropped off the network unexpectedly!",
                             duration="short")
        toast.set_audio(audio.Mail, loop=False) 
        toast.show()
        
    elif payload == "Online":
        toast = Notification(app_id="ESP32 Monitor",
                             title="✅ ESP32 Connected",
                             msg="The device is online and streaming telemetry.",
                             duration="short")
        toast.show()

client = mqtt.Client()
client.on_connect = on_connect
client.on_message = on_message

# The connection loop to wait for Mosquitto to wake up
while True:
    try:
        client.connect(BROKER_IP, PORT, 60)
        break 
    except Exception:
        time.sleep(5) 

client.loop_forever()
