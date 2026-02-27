

from flask import Flask, request, jsonify
import os
import json
import threading
from datetime import datetime
from uuid import uuid4
from threading import Lock
import time
import subprocess
import traceback
from put_retry_handler import start_put_retry_handler

app = Flask(__name__)

rpa_locks = {}
rpa_threads = {}               # maps names/folders -> Thread objects
file_write_lock = Lock()

eventupdate_folder_index = 0
eventupdate_folder_lock = threading.Lock()

active_eventupdate_processors = 0
active_eventupdate_lock = threading.Lock()
MAX_EVENTUPDATE_PROCESSORS = 5


put_retry_thread = None
put_retry_lock = threading.Lock()

FOLDER_MAP = {
    "eventcreate": "tempeventcreate",
    "eventupdate": ["tempeventupdate1", "tempeventupdate2", "tempeventupdate3", "tempeventupdate4", "tempeventupdate5"],
}

EVENTUPDATE_COMMON_SUBFOLDERS = {
    "processed": "eventupdate_processed",
    "puturl": "eventupdate_puturl"
}

RPA_SCRIPT_MAP = {
    "tempeventcreate": "eventcreate.py",

    "tempeventupdate1": "eventupdate1.py",
    "tempeventupdate2": "eventupdate2.py",
    "tempeventupdate3": "eventupdate3.py",
    "tempeventupdate4": "eventupdate4.py",
    "tempeventupdate5": "eventupdate5.py",
}

ID_KEY_MAP = {
    "eventcreate": "event_id",
    "eventupdate": "event_id",
}

for key, val in FOLDER_MAP.items():
    if isinstance(val, list):
        for f in val:
            os.makedirs(f, exist_ok=True)
    else:
        os.makedirs(val, exist_ok=True)

for subfolder in EVENTUPDATE_COMMON_SUBFOLDERS.values():
    os.makedirs(subfolder, exist_ok=True)

os.makedirs(os.path.join(FOLDER_MAP["eventcreate"], "processed"), exist_ok=True)
os.makedirs(os.path.join(FOLDER_MAP["eventcreate"], "puturl"), exist_ok=True)

for rpa_name in ["eventcreate", "eventupdate"]:
    rpa_locks[rpa_name] = Lock()

def get_event_status(data):
    """Extract event status from data (accepts dict or list)"""
    if isinstance(data, list) and len(data) > 0:
        return data[0].get('status', 'unknown')
    elif isinstance(data, dict):
        return data.get('status', 'unknown')
    return 'unknown'

def extract_event_id_from_data(data):
    if isinstance(data, list) and len(data) > 0:
        return str(data[0].get('event_id', ''))
    elif isinstance(data, dict):
        return str(data.get('event_id', ''))
    return ''

def generate_filename(rpa_name, data):
    id_key = ID_KEY_MAP.get(rpa_name)
    id_values = []

    if isinstance(data, list):
        for entry in data:
            if id_key and isinstance(entry, dict) and id_key in entry:
                id_values.append(str(entry[id_key]))
    elif isinstance(data, dict) and id_key and id_key in data:
        id_values.append(str(data[id_key]))

    id_part = "_".join(id_values) if id_values else "noid"

    if rpa_name == "eventupdate":
        timestamp = int(time.time() * 1000)
        return f"{rpa_name}_{id_part}_{timestamp}.json"
    else:
        return f"{rpa_name}_{id_part}.json"

def find_existing_eventupdate_statuses(event_id):
    """
    Search all eventupdate base folders and common subfolders for files matching
    eventupdate_{event_id}_*.json and collect their statuses.
    """
    statuses = set()

    folders = FOLDER_MAP.get("eventupdate", [])
    for base in folders:
        if not os.path.exists(base):
            continue
        try:
            for fn in os.listdir(base):
                if fn.startswith(f"eventupdate_{event_id}_") and fn.endswith(".json"):
                    try:
                        with open(os.path.join(base, fn), 'r', encoding='utf-8') as fh:
                            jd = json.load(fh)
                            status = get_event_status(jd)
                            statuses.add(status)
                    except Exception:
                        continue
        except Exception:
            continue

    for subfolder_type, subfolder_path in EVENTUPDATE_COMMON_SUBFOLDERS.items():
        if not os.path.exists(subfolder_path):
            continue
        try:
            for fn in os.listdir(subfolder_path):
                if fn.startswith(f"eventupdate_{event_id}_") and fn.endswith(".json"):
                    try:
                        with open(os.path.join(subfolder_path, fn), 'r', encoding='utf-8') as fh:
                            jd = json.load(fh)
                            status = get_event_status(jd)
                            statuses.add(status)
                    except Exception:
                        continue
        except Exception:
            continue

    return statuses

def is_duplicate_file(rpa_name, filename, data=None):
    """
    For eventcreate: check same filename exists in base/processed/puturl
    For eventupdate: check existing statuses for same event_id; if same status exists -> duplicate
    """
    if rpa_name == "eventcreate":
        base = FOLDER_MAP.get("eventcreate")
        paths = [
            os.path.join(base, filename),
            os.path.join(base, "processed", filename),
            os.path.join(base, "puturl", filename),
        ]
        for p in paths:
            if os.path.exists(p):
                print(f"🚫 Duplicate Detected (eventcreate): {p}")
                return True
        return False

    if rpa_name == "eventupdate":
        if data is None:
            return False
        event_id = extract_event_id_from_data(data)
        current_status = get_event_status(data)
        if not event_id:
            return False
        existing_statuses = find_existing_eventupdate_statuses(event_id)
        if current_status in existing_statuses:
            print(f"🚫 Duplicate Detected: event_id '{event_id}' with status '{current_status}' already exists")
            return True
        else:
            print(f"✅ Status change allowed: event_id '{event_id}' new status '{current_status}'")
            return False

    return False

def start_rpa_batch_processor_for_folder(folder_name):
    """
    Launch the mapped script for the provided folder_name.
    Blocks (waits) until process finishes so we can safely decrement counters.
    """
    script = RPA_SCRIPT_MAP.get(folder_name)
    if not script:
        print(f"❌ No script mapped for folder {folder_name}")
        return
    script_path = os.path.abspath(script)
    print(f"🚀 Launching script {script_path} for folder {folder_name}")
    try:
        proc = subprocess.Popen(["python", script_path], cwd=os.path.dirname(script_path) or ".")
        proc.wait()
        print(f"✅ Script finished: {script} for {folder_name}")
    except Exception:
        print(f"❌ Error launching {script} for {folder_name}:")
        traceback.print_exc()

def run_processor_and_cleanup(folder_name, rpa_key, is_eventupdate=False):
    global active_eventupdate_processors
    try:
        start_rpa_batch_processor_for_folder(folder_name)
    finally:
        try:
            if rpa_key in rpa_threads:
                del rpa_threads[rpa_key]
        except Exception:
            pass

        if is_eventupdate:
            with active_eventupdate_lock:
                if active_eventupdate_processors > 0:
                    active_eventupdate_processors -= 1

def save_data_to_folder(rpa_name, data):
    global eventupdate_folder_index

    filename = generate_filename(rpa_name, data)

    if rpa_name == "eventcreate":
        folder = FOLDER_MAP["eventcreate"]
        if is_duplicate_file(rpa_name, filename, data):
            print(f"⚠️ Duplicate eventcreate file: {filename}")
            return False, filename, None

        os.makedirs(folder, exist_ok=True)
        with file_write_lock:
            with open(os.path.join(folder, filename), 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=4, ensure_ascii=False)
        print(f"✅ Saved eventcreate to {folder}/{filename}")
        return True, filename, folder

    elif rpa_name == "eventupdate":
        if is_duplicate_file(rpa_name, filename, data):
            print(f"⚠️ Duplicate eventupdate skipped: {filename}")
            return False, filename, None

        with eventupdate_folder_lock:
            folders = FOLDER_MAP["eventupdate"]
            folder = folders[eventupdate_folder_index]
            eventupdate_folder_index = (eventupdate_folder_index + 1) % len(folders)

        os.makedirs(folder, exist_ok=True)
        with file_write_lock:
            with open(os.path.join(folder, filename), 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=4, ensure_ascii=False)
        print(f"✅ Saved eventupdate to {folder}/{filename}")
        return True, filename, folder

    else:
        raise Exception(f"Unknown rpa_name: {rpa_name}")

@app.route('/runrpa', methods=['POST'])
def trigger_rpa():
    global active_eventupdate_processors

    try:
        if not request.is_json:
            return jsonify({"error": "Content-Type must be application/json"}), 415

        data = request.get_json()
        if not data:
            return jsonify({"error": "No JSON provided"}), 400

        rpa_name = data.get("rpa_name", "").lower()
        if rpa_name not in ["eventcreate", "eventupdate"]:
            return jsonify({"error": f"Unknown rpa_name: {rpa_name}"}), 400

        success, filename, folder = save_data_to_folder(rpa_name, data)
        if not success:
            event_id = extract_event_id_from_data(data)
            current_status = get_event_status(data)
            return jsonify({
                "status": "duplicate_skipped",
                "file": filename,
                "event_id": event_id,
                "current_status": current_status,
                "reason": f"Same event_id with status '{current_status}' already exists" if rpa_name == "eventupdate" else "File already exists"
            }), 200

        if rpa_name == "eventcreate":
            with rpa_locks[rpa_name]:
                existing_thread = rpa_threads.get("eventcreate")
                if existing_thread and existing_thread.is_alive():
                    status = "queued_for_processing"
                else:
                    t = threading.Thread(target=run_processor_and_cleanup, args=(folder, "eventcreate", False))
                    t.daemon = True
                    t.start()
                    rpa_threads["eventcreate"] = t
                    status = "new_batch_processor_started"

        else:  # eventupdate -> folder is one of multiple folders like tempeventupdateX
            with active_eventupdate_lock:
                existing_thread = rpa_threads.get(folder)

                if existing_thread and existing_thread.is_alive():
                    status = "folder_already_processing"
                    return jsonify({
                        "message": "Data accepted",
                        "file": filename,
                        "folder": folder,
                        "status": status,
                        "event_id": extract_event_id_from_data(data)
                    }), 200

                if active_eventupdate_processors >= MAX_EVENTUPDATE_PROCESSORS:
                    status = "max_eventupdate_processors_running"
                    return jsonify({
                        "message": "Data accepted",
                        "file": filename,
                        "folder": folder,
                        "status": status,
                        "event_id": extract_event_id_from_data(data)
                    }), 200

                active_eventupdate_processors += 1

            t = threading.Thread(target=run_processor_and_cleanup, args=(folder, folder, True))
            t.daemon = True
            t.start()
            rpa_threads[folder] = t
            status = "eventupdate_processor_started"

        return jsonify({
            "message": "Data accepted",
            "file": filename,
            "folder": folder,
            "status": status,
            "event_id": extract_event_id_from_data(data)
        }), 200

    except Exception:
        print(f"❌ Error in /runrpa:")
        traceback.print_exc()
        return jsonify({"error": "Internal server error"}), 500

@app.route('/runrpa/smart', methods=['POST'])
def trigger_smart_rpas():
    global active_eventupdate_processors

    try:
        data = request.get_json()
        if not isinstance(data, dict):
            return jsonify({"error": "JSON body must be an object with keys per rpa type"}), 400

        results = {}
        started = []

        ev_create_data = data.get("eventcreate", [])
        if ev_create_data:
            ok = False
            try:
                ok = (isinstance(ev_create_data, list) and len(ev_create_data) > 0) or isinstance(ev_create_data, dict)
            except:
                ok = False
            if ok:
                success, filename, folder = save_data_to_folder("eventcreate", ev_create_data)
                results["eventcreate"] = {"saved": success, "file": filename}
                if success:
                    with rpa_locks["eventcreate"]:
                        existing_thread = rpa_threads.get("eventcreate")
                        if not existing_thread or not existing_thread.is_alive():
                            t = threading.Thread(target=run_processor_and_cleanup, args=(folder, "eventcreate", False))
                            t.daemon = True
                            t.start()
                            rpa_threads["eventcreate"] = t
                            started.append("eventcreate")
                        else:
                            started.append("eventcreate")

        ev_update_data = data.get("eventupdate", [])
        if ev_update_data:
            success, filename, folder = save_data_to_folder("eventupdate", ev_update_data)
            results["eventupdate"] = {"saved": success, "file": filename}
            if success and folder:
                with active_eventupdate_lock:
                    existing_thread = rpa_threads.get(folder)
                    if existing_thread and existing_thread.is_alive():
                        results["eventupdate"]["status"] = "folder_already_processing"
                    elif active_eventupdate_processors >= MAX_EVENTUPDATE_PROCESSORS:
                        results["eventupdate"]["status"] = "max_processors_running"
                    else:
                        active_eventupdate_processors += 1
                        t = threading.Thread(target=run_processor_and_cleanup, args=(folder, folder, True))
                        t.daemon = True
                        t.start()
                        rpa_threads[folder] = t
                        started.append("eventupdate")

        return jsonify({
            "message": "Smart processing initiated",
            "started": started,
            "results": results
        }), 200

    except Exception:
        print(f"❌ Error in /runrpa/smart:")
        traceback.print_exc()
        return jsonify({"error": "Internal server error"}), 500

@app.route('/health', methods=['GET'])
def health_check():
    pending_summary = {}
    for key, folder_val in FOLDER_MAP.items():
        if isinstance(folder_val, list):
            for f in folder_val:
                try:
                    pending_summary[f] = len([x for x in os.listdir(f) if x.endswith('.json')])
                except Exception:
                    pending_summary[f] = 0
        else:
            try:
                pending_summary[folder_val] = len([x for x in os.listdir(folder_val) if x.endswith('.json')])
            except Exception:
                pending_summary[folder_val] = 0

    for subfolder_type, subfolder_path in EVENTUPDATE_COMMON_SUBFOLDERS.items():
        try:
            pending_summary[subfolder_path] = len([x for x in os.listdir(subfolder_path) if x.endswith('.json')])
        except Exception:
            pending_summary[subfolder_path] = 0

    active_rpa = { name: (name in rpa_threads and rpa_threads[name].is_alive()) for name in list(rpa_threads.keys()) }

    return jsonify({
        "status": "running",
        "pending_by_folder": pending_summary,
        "active_threads": list(rpa_threads.keys()),
        "active_rpa_summary": active_rpa,
        "active_eventupdate_processors": active_eventupdate_processors
    }), 200

@app.route('/stop-rpa/<name>', methods=['POST'])
def stop_rpa(name):
    try:
        if name in rpa_threads:
            try:
                del rpa_threads[name]
            except KeyError:
                pass
            return jsonify({"message": f"{name} thread reference removed (cannot force kill threads)"}), 200
        return jsonify({"message": f"No running thread found for {name}"}), 200
    except Exception:
        traceback.print_exc()
        return jsonify({"error": "Internal server error"}), 500

@app.route('/stop-all-rpa', methods=['POST'])
def stop_all_rpas():
    try:
        keys = list(rpa_threads.keys())
        for k in keys:
            try:
                del rpa_threads[k]
            except KeyError:
                pass
        return jsonify({"message": "All thread references removed (threads may still run until subprocess ends)", "stopped_count": len(keys)}), 200
    except Exception:
        traceback.print_exc()
        return jsonify({"error": "Internal server error"}), 500

@app.route('/start-put-retry', methods=['POST'])
def start_put_retry():
    """Start the PUT retry handler"""
    global put_retry_thread
    
    try:
        with put_retry_lock:
            if put_retry_thread is None or not put_retry_thread.is_alive():
                put_retry_thread = threading.Thread(
                    target=start_put_retry_handler,
                    daemon=True
                )
                put_retry_thread.start()
                return jsonify({"message": "PUT retry handler started"}), 200
            else:
                return jsonify({"message": "PUT retry handler already running"}), 200
                
    except Exception as e:
        return jsonify({"error": str(e)}), 500

def start_background_services():
    """Start background services when API starts"""
    global put_retry_thread
    try:
        put_retry_thread = threading.Thread(
            target=start_put_retry_handler,
            daemon=True
        )
        put_retry_thread.start()
        print("🚀 PUT Retry Handler started in background")
    except Exception as e:
        print(f"❌ Error starting PUT retry handler: {e}")


if __name__ == '__main__':
    print("🚀 Smart Event RPA API running on http://0.0.0.0:5000")
    print("Folders used for eventupdate:")
    for f in FOLDER_MAP.get("eventupdate", []):
        print("  -", f)
    print("Common subfolders for eventupdate:")
    for sub_type, sub_path in EVENTUPDATE_COMMON_SUBFOLDERS.items():
        print(f"  - {sub_type}: {sub_path}")
    start_background_services()
    app.run(host="0.0.0.0", port=5000, debug=True)
