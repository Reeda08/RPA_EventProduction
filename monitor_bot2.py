import psutil
import time
import subprocess
import requests
import os
import sys
from datetime import datetime

BOT_TOKEN = "8459803678:AAENeRP_8KC2kDy7IDqB7k_ETtF0cfqSuqk"
CHAT_ID = "8476268195"

class FixedRPAMonitor:
    def __init__(self):
        self.process_name = "api.py"
        self.process = None
        self.restart_attempts = 0
        self.max_restarts = 10
        self.check_interval = 10
        self.system_hang_count = 0
        self.max_hang_attempts = 3
        self.start_time = datetime.now()
        self.total_restarts = 0
        self.last_restart_time = None
        self.chromium_process_names = ['chrome', 'chromium', 'chrome.exe', 'chromium.exe']
        self.api_issue_detected = False  # Track if API issue detected but Chromium running
        self.last_issue_alert_time = None  # Track last issue alert time
        self.last_update_time = datetime.now()  # Last update time track karne ke liye
        self.update_interval = 2 * 60 * 60  # 2 hours in seconds

    def send_telegram_message(self, message):
        """Telegram pe message bhejne ka function"""
        url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
        payload = {
            'chat_id': CHAT_ID,
            'text': message,
            'parse_mode': 'HTML'
        }
        try:
            response = requests.post(url, data=payload, timeout=10)
            print(f"📨 Message sent: {message}")
            return response.status_code == 200
        except Exception as e:
            print(f"❌ Message send failed: {e}")
            return False
    
    def send_regular_update(self):
        """Har 2 ghante mein regular update bhejta hai"""
        try:
            current_time = datetime.now()
            
            cpu_percent = psutil.cpu_percent(interval=1)
            memory = psutil.virtual_memory()
            
            api_running, api_process = self.is_api_running()
            api_healthy = self.is_api_healthy() if api_running else False
            
            chromium_running, chromium_count, chromium_processes = self.is_any_chromium_running()
            
            uptime = current_time - self.start_time
            hours = uptime.total_seconds() // 3600
            minutes = (uptime.total_seconds() % 3600) // 60
            
            update_message = (
                f"🕒 <b>REGULAR 2-HOUR UPDATE</b>\n"
                f"⏰ Time: {current_time.strftime('%Y-%m-%d %H:%M:%S')}\n"
                f"📊 <b>System Status:</b>\n"
                f"   🔥 CPU Usage: {cpu_percent}%\n"
                f"   💾 Memory Usage: {memory.percent}%\n"
                f"   📡 API Status: {'✅ Healthy' if api_healthy else '🟡 Running' if api_running else '❌ Stopped'}\n"
                f"   🖥️ Chromium Processes: {chromium_count}\n"
                f"   🔄 Total Restarts: {self.total_restarts}\n"
                f"   ⏱️ Monitor Uptime: {int(hours)}h {int(minutes)}m\n"
                f"   🟢 Last Restart: {self.last_restart_time.strftime('%H:%M:%S') if self.last_restart_time else 'N/A'}\n"
                f"   ⚠️ API Issues Detected: {'Yes' if self.api_issue_detected else 'No'}\n"
                f"\n📈 <b>All systems monitoring...</b>"
            )
            
            self.send_telegram_message(update_message)
            self.last_update_time = current_time
            print(f"✅ Regular 2-hour update sent at {current_time.strftime('%H:%M:%S')}")
            
        except Exception as e:
            print(f"❌ Error sending regular update: {e}")

    def check_and_send_update(self):
        """Check karta hai ki 2 hours ho gaye hain ya nahi"""
        current_time = datetime.now()
        time_diff = (current_time - self.last_update_time).total_seconds()
        
        if time_diff >= self.update_interval:
            self.send_regular_update()
            return True
        return False
    
    def is_any_chromium_running(self):
        """Check karein kya koi Chromium browser running hai"""
        print("🔍 Checking for Chromium processes...")
        
        chromium_count = 0
        chromium_processes = []
        
        for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
            try:
                process_name = proc.info['name'].lower() if proc.info['name'] else ""
                
                for chromium_name in self.chromium_process_names:
                    if chromium_name in process_name:
                        chromium_count += 1
                        chromium_processes.append({
                            'pid': proc.info['pid'],
                            'name': proc.info['name'],
                            'cmdline': ' '.join(proc.info['cmdline']) if proc.info['cmdline'] else ''
                        })
                        break
                        
            except (psutil.NoSuchProcess, psutil.AccessDenied, AttributeError):
                continue
        
        print(f"🖥️ Found {chromium_count} Chromium processes")
        
        for proc in chromium_processes:
            print(f"   - PID {proc['pid']}: {proc['name']}")
        
        return chromium_count > 0, chromium_count, chromium_processes
    
    def is_api_running(self):
        """Check karein ki api.py actually running hai ya nahi"""
        print("Checking if api.py is running...")
        
        for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
            try:
                if proc.info['cmdline']:
                    cmd_line = ' '.join(proc.info['cmdline'])
                    if 'api.py' in cmd_line and 'monitor' not in cmd_line.lower():
                        print(f"✅ api.py FOUND - PID: {proc.info['pid']}")
                        return True, proc
            except (psutil.NoSuchProcess, psutil.AccessDenied, AttributeError):
                continue
        
        print("❌ api.py NOT RUNNING")
        return False, None
    
    def is_api_healthy(self):
        """Check karein ki API health endpoint properly respond kar raha hai"""
        try:
            health_response = requests.get("http://localhost:5000/health", timeout=10)
            if health_response.status_code == 200:
                print("✅ API Health Check: PASSED")
                return True
            else:
                print(f"❌ API Health Check: FAILED - Status {health_response.status_code}")
                return False
        except Exception as e:
            print(f"❌ API Health Check: ERROR - {e}")
            return False
    
    def is_api_already_running(self):
        """Check karein koi API already running hai ya nahi"""
        if self.is_port_in_use(5000):
            print("✅ Port 5000 in use - API already running")
            return True
            
        is_running, _ = self.is_api_running()
        return is_running

    def is_port_in_use(self, port=5000):
        """Check karein kya port 5000 already use mein hai"""
        import socket
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("localhost", port))
                return False
            except socket.error:
                return True

    def is_system_hanging(self):
        """System hang hone ka check - BUT NO SYSTEM RESTART"""
        try:
            cpu_percent = psutil.cpu_percent(interval=2)
            
            memory = psutil.virtual_memory()
            
            print(f"🔍 System Health - CPU: {cpu_percent}%, Memory: {memory.percent}%")
            
            if cpu_percent > 90 or memory.percent > 90:
                self.system_hang_count += 1
                print(f"⚠️ System High Load - Count: {self.system_hang_count}")
                
                if self.system_hang_count == 1:
                    high_load_msg = (
                        f"⚠️ <b>SYSTEM HIGH LOAD DETECTED</b>\n"
                        f"🔥 CPU: {cpu_percent}%\n"
                        f"💾 Memory: {memory.percent}%\n"
                        f"🔄 Monitoring closely...\n"
                        f"📝 <b>Note: Only API auto-restart enabled</b>"
                    )
                    self.send_telegram_message(high_load_msg)
                    
                if self.system_hang_count >= self.max_hang_attempts:
                    hang_msg = (
                        f"🚨 <b>SYSTEM CRITICALLY HANGED</b>\n"
                        f"💀 Multiple high load alerts\n"
                        f"⚠️ Manual system restart required\n"
                        f"⏰ Time: {datetime.now().strftime('%H:%M:%S')}\n"
                        f"📝 <b>Note: Auto system restart DISABLED</b>"
                    )
                    self.send_telegram_message(hang_msg)
                    return True
            else:
                if self.system_hang_count > 0:
                    print("✅ System back to normal")
                    self.system_hang_count = 0
                
            return False
            
        except Exception as e:
            print(f"❌ System check failed: {e}")
            self.system_hang_count += 1
            return False

    def kill_all_api_processes(self):
        """Saare api.py processes ko kill karein - API RESTART KE LIYE"""
        try:
            killed_count = 0
            for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
                try:
                    if proc.info['cmdline'] and 'api.py' in ' '.join(proc.info['cmdline']):
                        proc.kill()
                        killed_count += 1
                        print(f"☠️ Killed API process: {proc.info['pid']}")
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
            
            if killed_count > 0:
                kill_msg = f"🗑️ <b>Killed {killed_count} API processes</b>\nCleanup before restart"
                self.send_telegram_message(kill_msg)
            
            print(f"✅ Killed {killed_count} API processes")
            return killed_count > 0
        except Exception as e:
            print(f"❌ Error killing processes: {e}")
            return False

    def start_api_process(self):
        """API AUTOMATIC RESTART - Ye hamesha chalega"""
        
        if self.is_api_already_running():
            print("🟡 API already running - skipping duplicate start")
            return True
            
        try:
            print("🚀 Starting api.py as DETACHED process...")
            
            current_dir = os.getcwd()
            
            env = os.environ.copy()
            env['PYTHONIOENCODING'] = 'utf-8'
            env['PYTHONUTF8'] = '1'
            
            DETACHED_PROCESS = 0x00000008
            CREATE_NEW_PROCESS_GROUP = 0x00000200
            
            self.kill_all_api_processes()
            time.sleep(3)
            
            starting_msg = (
                f"🔄 <b>AUTO-RESTARTING API.PY</b>\n"
                f"📁 Directory: {current_dir}\n"
                f"⏰ Time: {datetime.now().strftime('%H:%M:%S')}\n"
                f"📊 Attempt: {self.restart_attempts + 1}/{self.max_restarts}"
            )
            self.send_telegram_message(starting_msg)
            
            self.process = subprocess.Popen(
                [sys.executable, '-X', 'utf8', 'api.py'],
                cwd=current_dir,
                env=env,
                creationflags=DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                stdin=subprocess.DEVNULL
            )
            
            time.sleep(15)
            
            try:
                health_response = requests.get("http://localhost:5000/health", timeout=10)
                if health_response.status_code == 200:
                    print(f"✅ api.py started SUCCESSFULLY - Health status: 200")
                    self.restart_attempts += 1
                    self.total_restarts += 1
                    self.last_restart_time = datetime.now()
                    
                    uptime = datetime.now() - self.start_time
                    hours = uptime.total_seconds() // 3600
                    minutes = (uptime.total_seconds() % 3600) // 60
                    
                    success_msg = (
                        f"✅ <b>API.PY AUTO-RESTARTED SUCCESSFULLY</b>\n"
                        f"🔄 Current Attempt: {self.restart_attempts}\n"
                        f"📊 Total Restarts: {self.total_restarts}\n"
                        f"⏰ Uptime: {int(hours)}h {int(minutes)}m\n"
                        f"🕒 Started at: {datetime.now().strftime('%H:%M:%S')}"
                    )
                    self.send_telegram_message(success_msg)
                    
                    self.api_issue_detected = False
                    return True
                else:
                    print(f"❌ API health check failed: {health_response.status_code}")
                    fail_msg = f"❌ <b>API HEALTH CHECK FAILED</b>\nStatus: {health_response.status_code}"
                    self.send_telegram_message(fail_msg)
                    return False
                    
            except Exception as e:
                print(f"❌ API health check error: {e}")
                error_msg = f"❌ <b>API HEALTH CHECK ERROR</b>\nError: {str(e)}"
                self.send_telegram_message(error_msg)
                return False
        except Exception as e:
            print(f"❌ Error starting api.py: {e}")
            startup_error_msg = f"❌ <b>API STARTUP ERROR</b>\nError: {str(e)}"
            self.send_telegram_message(startup_error_msg)
            return False

    def send_issue_alert(self, issue_type, chromium_count):
        """API issue detected but Chromium running - Alert message bhejta hai"""
        current_time = datetime.now()
        
        if (self.last_issue_alert_time and 
            (current_time - self.last_issue_alert_time).total_seconds() < 1800):  # 30 minutes
            return
        
        alert_msg = (
            f"⚠️ <b>ISSUE DETECTED - CHROMIUM RUNNING</b>\n"
            f"📋 Issue Type: {issue_type}\n"
            f"🖥️ Chromium Processes: {chromium_count}\n"
            f"🚫 <b>Auto-restart postponed</b>\n"
            f"📝 <b>Restart will occur after Chromium processes finish</b>\n"
            f"⏰ Time: {current_time.strftime('%H:%M:%S')}\n"
            f"💡 Manual restart possible if needed immediately"
        )
        self.send_telegram_message(alert_msg)
        self.last_issue_alert_time = current_time

    def monitor_loop(self):
        """Main monitoring loop - SMART RESTART LOGIC"""
        print("🟢 RPA Monitor Started...")
        print("✅ API AUTO-RESTART: ENABLED")
        print("🔄 SMART RESTART: Only when Chromium not running")
        print("⚠️ ALERT SYSTEM: Issue alerts when Chromium running")
        print("🕒 REGULAR UPDATES: Every 2 hours")
        print("❌ SYSTEM AUTO-RESTART: DISABLED")
        print("Press Ctrl+C to stop\n")
        
        startup_msg = (
            f"🟢 <b>SMART RPA MONITOR STARTED</b>\n"
            f"✅ <b>API AUTO-RESTART: ENABLED</b>\n"
            f"🔄 <b>SMART RESTART LOGIC:</b>\n"
            f"   - API issue + Chromium running = ALERT ONLY\n"
            f"   - API issue + Chromium stopped = AUTO-RESTART\n"
            f"🕒 <b>REGULAR UPDATES: Every 2 hours</b>\n"
            f"⏰ Started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
        )
        self.send_telegram_message(startup_msg)
        
        self.send_regular_update()
        
        is_running, _ = self.is_api_running()
        if not is_running:
            print("⚠️ api.py not running. Starting now...")
            self.start_api_process()
        
        while True:
            try:
                print(f"\n⏰ Check at: {datetime.now().strftime('%H:%M:%S')}")
                
                self.check_and_send_update()
                
                if self.is_system_hanging():
                    print("🚨 SYSTEM HANG DETECTED! But system restart disabled.")
                    time.sleep(60)
                    continue
                
                chromium_running, chromium_count, chromium_processes = self.is_any_chromium_running()
                
                api_process_running, api_process = self.is_api_running()
                api_healthy = self.is_api_healthy() if api_process_running else False
                
                should_restart = False
                restart_reason = ""
                should_alert = False
                alert_reason = ""
                
                if not api_process_running:
                    if not chromium_running:
                        should_restart = True
                        restart_reason = "API crashed/stopped + No Chromium running"
                    else:
                        should_alert = True
                        alert_reason = "API crashed/stopped"
                
                elif api_process_running and not api_healthy:
                    if not chromium_running:
                        should_restart = True
                        restart_reason = "API unhealthy + No Chromium running"
                    else:
                        should_alert = True
                        alert_reason = "API unhealthy"
                
                if should_alert:
                    print(f"⚠️ {alert_reason} but Chromium running - Sending alert only")
                    self.send_issue_alert(alert_reason, chromium_count)
                    self.api_issue_detected = True
                
                elif should_restart:
                    print(f"🚨 {restart_reason}! AUTO-RESTARTING...")
                    
                    if self.restart_attempts < self.max_restarts:
                        uptime = datetime.now() - self.start_time
                        hours = uptime.total_seconds() // 3600
                        minutes = (uptime.total_seconds() % 3600) // 60
                        
                        restart_msg = (
                            f"🚨 <b>SMART RESTART TRIGGERED</b>\n"
                            f"📋 Reason: {restart_reason}\n"
                            f"✅ <b>AUTO-RESTARTING API...</b>\n"
                            f"📊 Attempt: {self.restart_attempts + 1}/{self.max_restarts}\n"
                            f"⏰ Uptime: {int(hours)}h {int(minutes)}m\n"
                            f"🔍 Chromium Processes: {chromium_count}\n"
                            f"🕒 Time: {datetime.now().strftime('%H:%M:%S')}"
                        )
                        self.send_telegram_message(restart_msg)
                        
                        success = self.start_api_process()
                        if not success:
                            print("🔄 Trying alternative start method...")
                            time.sleep(5)
                            self.start_api_process()
                    else:
                        uptime = datetime.now() - self.start_time
                        hours = uptime.total_seconds() // 3600
                        minutes = (uptime.total_seconds() % 3600) // 60
                        
                        final_msg = (
                            f"🔴 <b>MAX RESTART ATTEMPTS REACHED</b>\n"
                            f"🚫 Manual intervention needed!\n"
                            f"📋 Last Reason: {restart_reason}\n"
                            f"📊 Total attempts: {self.restart_attempts}\n"
                            f"⏰ Total uptime: {int(hours)}h {int(minutes)}m\n"
                            f"🕒 Failed at: {datetime.now().strftime('%H:%M:%S')}"
                        )
                        self.send_telegram_message(final_msg)
                        break
                
                else:
                    status_msg = f"✅ All systems normal - API: {'Healthy' if api_healthy else 'Running'}, Chromium: {chromium_count} processes"
                    print(status_msg)
                    
                    if self.restart_attempts > 0 and api_healthy:
                        self.restart_attempts = 0
                        stable_msg = (
                            f"🟢 <b>SYSTEM STABLE</b>\n"
                            f"✅ API running normally\n"
                            f"🖥️ Chromium processes: {chromium_count}\n"
                            f"🔄 Restart attempts reset to 0"
                        )
                        self.send_telegram_message(stable_msg)
                        print("🔄 Restart attempts reset to 0")
                    
                    if self.api_issue_detected and api_healthy:
                        self.api_issue_detected = False
                        recovery_msg = (
                            f"🟢 <b>SYSTEM RECOVERED</b>\n"
                            f"✅ API back to normal\n"
                            f"🖥️ Chromium processes: {chromium_count}\n"
                            f"⏰ Time: {datetime.now().strftime('%H:%M:%S')}"
                        )
                        self.send_telegram_message(recovery_msg)
                
                time.sleep(self.check_interval)
                
            except KeyboardInterrupt:
                print("\n🛑 Monitor stopped by user")
                uptime = datetime.now() - self.start_time
                hours = uptime.total_seconds() // 3600
                minutes = (uptime.total_seconds() % 3600) // 60
                
                chromium_running, chromium_count, _ = self.is_any_chromium_running()
                
                stop_msg = (
                    f"🛑 <b>RPA Monitor Manually Stopped</b>\n"
                    f"⏰ Total uptime: {int(hours)}h {int(minutes)}m\n"
                    f"📊 Total restarts: {self.total_restarts}\n"
                    f"🖥️ Current Chromium processes: {chromium_count}\n"
                    f"🕒 Stopped at: {datetime.now().strftime('%H:%M:%S')}"
                )
                self.send_telegram_message(stop_msg)
                break
            except Exception as e:
                print(f"⚠️ Monitor error: {e}")
                time.sleep(30)

def main():
    print("=" * 50)
    print("SMART RPA MONITOR - INTELLIGENT RESTART SYSTEM")
    print("✅ API AUTO-RESTART: ENABLED")
    print("🔄 SMART RESTART: Only when Chromium not running")
    print("⚠️ ALERT SYSTEM: Issue alerts when Chromium running")
    print("🕒 REGULAR UPDATES: Every 2 hours")
    print("❌ SYSTEM AUTO-RESTART: DISABLED")
    print("=" * 50)
    
    monitor = FixedRPAMonitor()
    monitor.monitor_loop()

if __name__ == "__main__":
    main()