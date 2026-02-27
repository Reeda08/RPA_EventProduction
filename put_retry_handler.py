import os
import json
import time
import http.client
import ssl
import glob
from datetime import datetime
import logging

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class PutRetryHandler:
    def __init__(self):
        self.puturl_folder = "tempeventcreate/puturl"
        self.processed_folder = "tempeventcreate/processed"
        self.eventcreateput_folder = "tempeventcreate/eventcreateput"
        
        os.makedirs(self.puturl_folder, exist_ok=True)
        os.makedirs(self.processed_folder, exist_ok=True)
        os.makedirs(self.eventcreateput_folder, exist_ok=True)
        

    def extract_lead_data_from_file(self, file_path):
        """Extract event_id and captured_url from puturl JSON file"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            captured_url = data.get('captured_url')
            event_id = data.get('event_id')
            
            return event_id, captured_url
            
        except Exception as e:
            logger.error(f"❌Error extracting data from {file_path}: {e}")
            return None, None
    
    def make_put_request(self, event_id, captured_url):
        """Make PUT request with retry logic"""
        max_retries = 3
        retry_delay = 5
        
        for attempt in range(max_retries):
            try:
                logger.info(f"🔄 PUT Retry Attempt {attempt + 1}/{max_retries} for lead {event_id}")
                
                lead_data = {"event_id": event_id, "url": captured_url}
                
                context = ssl._create_unverified_context()
                conn = http.client.HTTPSConnection("api.prod.smartassistapp.in", context=context, timeout=3000)
                payload_json = json.dumps(lead_data)
                username = "rpa_user"
                password = "ukxwwtvrbksqwobt20240708"
                import base64

                auth = base64.b64encode(f"{username}:{password}".encode()).decode()

                headers = {
                    "Content-Type": "application/json",
                    "Content-Length": str(len(payload_json)),
                    "Authorization": f"Basic {auth}"
                }
                conn.request("PUT", "/api/RPA/events/new/flag-inactive", body=payload_json, headers=headers)
                response = conn.getresponse()
                response_data = response.read().decode()
                conn.close()

                if response.status == 200:
                    logger.info(f"✅ PUT Retry SUCCESS for lead {event_id}")
                    return True, response_data
                else:
                    logger.error(f" PUT Retry failed (Attempt {attempt + 1}): {response.status} - {response_data}")
                    
                    if attempt < max_retries - 1:
                        logger.info(f"⏳ Retrying in {retry_delay} seconds...")
                        time.sleep(retry_delay)
                    else:
                        return False, f"HTTP {response.status}: {response_data}"
                                
            except Exception as e:
                logger.error(f"❌ PUT Retry error (Attempt {attempt + 1}): {e}")
                if attempt < max_retries - 1:
                    logger.info(f"⏳ Retrying in {retry_delay} seconds...")
                    time.sleep(retry_delay)
                else:
                    return False, str(e)
        
        return False, "All retry attempts exhausted"
    
    def save_successful_put(self, event_id, captured_url, response_data, original_file_path):
        """Save successful PUT data to leadcreateput folder"""
        try:
           
            file_name = f"EventCreatePut_{event_id}.json"
            file_path = os.path.join(self.eventcreateput_folder, file_name)
            
            put_data = {
                "event_id": event_id,
                "url": captured_url,
            }
            
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(put_data, f, indent=4, ensure_ascii=False)
            
            logger.info(f"💾 Successful PUT data saved: {file_name}")
            return True
            
        except Exception as e:
            logger.error(f"❌ Error saving successful PUT data: {e}")
            return False
    
    def process_single_put_file(self, file_path):
        """Process a single puturl file"""
        try:
            logger.info(f"🔄 Processing puturl file: {os.path.basename(file_path)}")
            
            event_id, captured_url = self.extract_lead_data_from_file(file_path)
            
            if not event_id or not captured_url:
                logger.error(f"❌ Cannot extract event_id or captured_url from {file_path}")
                return False
            
            put_success, response_data = self.make_put_request(event_id, captured_url)
            
            if put_success:
                self.save_successful_put(event_id, captured_url, response_data, file_path)
                
                filename = os.path.basename(file_path)
                processed_path = os.path.join(self.processed_folder, filename)
                os.rename(file_path, processed_path)
                
                logger.info(f"✅ PUT retry successful, file moved to processed: {filename}")
                return True
            else:
                logger.error(f"❌ PUT retry failed for {file_path}: {response_data}")
                return False
                
        except Exception as e:
            logger.error(f"❌ Error processing puturl file {file_path}: {e}")
            return False
    
    def run_continuous_retry(self):
        """Continuously monitor puturl folder and retry failed PUTs"""
        logger.info("🚀 Starting PUT Retry Handler...")
        
        CHECK_INTERVAL = 60*60  # 30 seconds
        
        while True:
            try:
                json_files = glob.glob(os.path.join(self.puturl_folder, "*.json"))
                
                if json_files:
                    logger.info(f"📋 Found {len(json_files)} files in puturl folder to retry")
                    
                    for json_file in json_files:
                        success = self.process_single_put_file(json_file)
                        
                        if success:
                            logger.info(f"✅ Successfully processed: {os.path.basename(json_file)}")
                        else:
                            logger.error(f"❌ Failed to process: {os.path.basename(json_file)}")
                        
                        time.sleep(2)  # Small delay between files
                
                else:
                    logger.info(f"⏳ No files in puturl folder. Checking again in {CHECK_INTERVAL}s...")
                
                time.sleep(CHECK_INTERVAL)
                
            except Exception as e:
                logger.error(f"❌ Error in PUT retry handler: {e}")
                time.sleep(CHECK_INTERVAL)

def start_put_retry_handler():
    """Start the PUT retry handler"""
    handler = PutRetryHandler()
    handler.run_continuous_retry()

if __name__ == "__main__":
    start_put_retry_handler()