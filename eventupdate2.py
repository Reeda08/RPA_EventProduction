
      
       
        


     
            
                
            


      






            





            







        
            
                
                
            




                
                
                
                
                


                
                
                
            
                      


            

                


            





            




                    


















            


            
                

    

       


        
        
                
                    
                    
                
                
                
                    
                

                




import os
import ssl
import json
import time
import threading
import glob
import http.client
import urllib3
import subprocess
import traceback
import logging
import os
import ssl
import json
from datetime import datetime
import time
import traceback
import glob
import urllib3
from send_email import move_to_error_folder
from cookiees import load_cookies
from login_site import login_with_fallback
from playwright.sync_api import sync_playwright
from playwright.async_api import async_playwright
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeoutError
import asyncio
from event_update_logger_py_files.event_update_logger2 import logger
import http.client
from send_email import move_to_error_folder
from cookiees import load_cookies
from login_site import login_with_fallback
import time
import http.client
from datetime import datetime, timedelta
import shutil

class EventUpdateBatchProcessor:
    def __init__(self):
        self.folder_path = "tempeventupdate2"
        self.processed_folder = "eventupdate_processed"
        self.error_folder = "eventupdate_error"
      
        os.makedirs(self.folder_path, exist_ok=True)
        os.makedirs(self.processed_folder, exist_ok=True)
        os.makedirs(self.error_folder, exist_ok=True)
       
        self.driver = None
        self.is_logged_in = False
        self.page = None
        self.is_logged_in = False
        self.pw = None
        

    def setup_browser_once(self):
        try:
            self.playwright = sync_playwright().start()
            self.browser = self.playwright.chromium.launch(
                headless=True,
                args=[
                    "--start-maximized",
                    '--disable-gpu',
                    '--start-maximized',
                    '--disable-dev-shm-usage',
                    '--no-sandbox',
                    '--disable-extensions',
                    '--disable-web-security',
                    '--allow-running-insecure-content',
                    '--disable-blink-features=AutomationControlled',
                    '--disable-features=VizDisplayCompositor'
                ]
            )
            context = self.browser.new_context(
                viewport=None,
                ignore_https_errors=True
            )
            self.page = context.new_page()

            logger.info("Playwright browser started successfully for Eventupdate!")

            cookie_success = load_cookies(self.page)

            if cookie_success:
                logger.info("Cookie login successful")
                self.is_logged_in = True
            else:
                logger.info("Cookies failed - using fresh login")
                self.is_logged_in = login_with_fallback(self.page)
                if self.is_logged_in:
                    logger.info("Saving fresh cookies for next run")

            return self.is_logged_in

        except Exception as e:
            logger.error(f"Browser setup failed: {e}")
            return False

    def save_error_details(self, json_file, error_message):
        try:
            filename = os.path.basename(json_file)
            error_filename = f"ERROR_{filename}"
            error_path = os.path.join(self.error_folder, error_filename)

            if os.path.exists(json_file):
                with open(json_file, 'r', encoding='utf-8') as f:
                    original_data = json.load(f)
            else:
                original_data = {"file": "not found"}

            error_data = {
                "original_data": original_data,
                "error_message": error_message,
                "timestamp": datetime.now().isoformat(),
                "traceback": traceback.format_exc(),
                "browser_url": self.driver.current_url if self.driver else "Unknown",
                "login_status": self.is_logged_in
            }

            with open(error_path, 'w', encoding='utf-8') as f:
                json.dump(error_data, f, indent=4)

            logger.info(f"Error details saved: {error_filename}")

        except Exception as e:
            logger.error(f"Error saving error details: {e}")

    def process_single_file_batch(self, json_file):
        """Process single task file using existing browser session"""
        try:
            with open(json_file, 'r', encoding='utf-8') as f:
                data = json.load(f)

            if isinstance(data, dict):
                if 'data' in data:
                    data = data['data']
                else:
                    data = [data]

            success = True
            for entry in data:
                task_success = self.process_single_task(entry, json_file)
                if not task_success:
                    success = False
                    break

            filename = os.path.basename(json_file)
            if os.path.exists(json_file):
                if success:
                    processed_path = os.path.join(self.processed_folder, filename)
                    os.makedirs(self.processed_folder, exist_ok=True)
                    shutil.move(json_file, processed_path)
                    logger.info(f"event updated successfully, file moved: {filename}")
                    return True
                else:
                    error_path = os.path.join(self.error_folder, filename)
                    os.makedirs(self.error_folder, exist_ok=True)
                    shutil.move(json_file, error_path)
                    logger.info(f"event update failed, file moved to errors: {filename}")
                    return False
            else:
                logger.info(f"File not found (maybe already moved): {json_file}")
                return False

        except Exception as e:
            logger.info(f"Error processing event Update file {json_file}: {str(e)}")
            return False

    def process_single_task(self, entry, json_file):
        try:
            event_id_followup = entry.get('event_id', '')
            test_drive = (entry.get("status") or '').strip()
            subject_data = entry.get('subject', '')
            start_date_data = entry.get('startDate', '')
            brand_data = entry.get('brand', '')
            model_data = entry.get('model', '')
            description_data = entry.get('description', '')
            owner_email = entry.get('owner_email', '')
            start_time = entry.get('start_time', '')
            lead_url = entry.get('url', '')
            end_time_v = entry.get("actual_end_time", '')

            if not self.is_logged_in or "login" in self.page.url.lower():
                logger.info("Re-authentication needed")
                login_with_fallback(self.page)
                self.is_logged_in = True
            else:
                logger.info("Already logged in")

            logger.info(f"Current URL: {self.page.url}")
            logger.info(f"is_logged_in flag: {self.is_logged_in}")

            try:
                default_url = "https://cxp.my.site.com/CXP/s/lead/Lead/Default"
                self.page.goto(default_url, wait_until="load", timeout=60000)
                target_url = lead_url
                self.page.goto(target_url, wait_until="domcontentloaded", timeout=60000)
                logger.info(f"Opened URL: {target_url}")

                access_denied_locator = self.page.locator(
                    "text=Page not available, text=It looks like you don't have access to this page"
                )
                if access_denied_locator.first.is_visible(timeout=3000):
                    logger.error("CXP access denied or page not available")
                    return False
            except Exception as e:
                logger.error(f"Error opening URL: {e}")
                return False

            return self.execute_task_creation_workflow(
                event_id_followup,
                test_drive,
                subject_data,
                start_date_data,
                brand_data,
                model_data,
                description_data,
                owner_email,
                json_file,
                start_time,
                end_time_v,
            )
        except Exception as e:
            logger.error(f"Error in process_single_task: {e}")
            return False

    def execute_task_creation_workflow(self, event_id_followup, test_drive, subject_data,
                                       start_date_data, brand_data, model_data,
                                       description_data, owner_email, json_file, start_time, end_time_v):
        try:
            try:
                edit_button = self.page.wait_for_selector(
                    "//button[@title='Edit Test Drive Status']//lightning-primitive-icon[@variant='bare']//*[name()='svg']",
                    timeout=30000,
                    state="visible"
                )
                edit_button.scroll_into_view_if_needed()
                try:
                    edit_button.click()
                except Exception:
                    self.page.evaluate("arguments[0].click();", edit_button)

                time.sleep(3)
                logger.info("Edit button clicked")
            except Exception as e:
                logger.error(f"Edit button click failed: {e}")
                return False

            subject_value = subject_data
            xpaths = [
                "//label[contains(text(), 'Subject')]/following::input[1]",
                "//input[contains(@class, 'slds-combobox__input') and @role='combobox']",
                "//input[@type='text' and contains(@aria-haspopup, 'listbox')]"
            ]

            subject_selected = False
            for xpath in xpaths:
                try:
                    subject_input = self.page.locator(xpath)
                    subject_input.wait_for(state="visible", timeout=5000)
                    subject_input.scroll_into_view_if_needed()
                    subject_input.click()
                    logger.info(f"Clicked subject input using xpath: {xpath}")
                    time.sleep(1)

                    dropdown_option_xpath = f"//lightning-base-combobox-item//span[contains(text(), '{subject_value}')]"
                    dropdown_option = self.page.locator(dropdown_option_xpath)
                    dropdown_option.wait_for(state="visible", timeout=5000)
                    dropdown_option.click()
                    logger.info(f"Selected subject value: {subject_value}")
                    subject_selected = True
                    break
                except Exception as e:
                    logger.info(f"Failed with xpath: {xpath} trying next... Error: {e}")
                    continue

            if not subject_selected:
                logger.error(f"Subject selection failed for value: {subject_value}")
                move_to_error_folder(json_file, self.error_folder, error_msg=traceback.format_exc())
                return False

            try:
                time.sleep(2)
                status_xpaths = [
                    "//div[@data-target-selection-name='sfdc:RecordField.Event.Test_Drive_Status__c']//a[contains(@class,'select')]",
                    "//span[normalize-space(text())='Test Drive Status']/ancestor::div[contains(@class,'forcePageBlockItem')]//a[contains(@class,'select')]",
                    "//div[contains(@data-target-selection-name,'sfdc:RecordField.Event.') and contains(@data-target-selection-name,'Status')]//a[contains(@class,'select')]",
                ]
                status_clicked = False
                status_already_set = False
                for xpath in status_xpaths:
                    try:
                        elem = self.page.locator(xpath).first
                        elem.wait_for(state="visible", timeout=7000)
                        elem.scroll_into_view_if_needed()
                        current_value = elem.inner_text().strip()
                        if current_value.lower() == str(test_drive).strip().lower():
                            logger.info(f"Test drive status already '{current_value}'")
                            status_already_set = True
                            status_clicked = True
                            break
                        elem.click()
                        logger.info(f"Test drive combobox clicked: {xpath}")
                        status_clicked = True
                        break
                    except Exception:
                        continue
                if not status_clicked:
                    raise Exception("Test drive status combobox not found")

                time.sleep(1.5)
            except Exception as e:
                logger.error(f"Combobox error: {e}")
                return False

            if status_already_set:
                logger.info(f"Status already '{test_drive}', skipping option selection")
            else:
                try:
                    option_xpaths = [
                        f"//div[contains(@class,'select-options')]//a[@title='{test_drive}']",
                        f"//div[contains(@class,'select-options')]//a[normalize-space(text())='{test_drive}']",
                    ]
                    selected = False
                    for option_xpath in option_xpaths:
                        try:
                            option_element = self.page.locator(option_xpath).first
                            option_element.wait_for(state="visible", timeout=7000)
                            option_element.scroll_into_view_if_needed()
                            option_element.click()
                            logger.info(f"'{test_drive}' option selected")
                            selected = True
                            break
                        except Exception:
                            continue
                    if not selected:
                        raise Exception(f"Could not select option '{test_drive}'")

                    time.sleep(4)

                except Exception as e:
                    logger.error(f"Option selection failed: {e}")
                    return False

            if start_date_data:
                start_date_value = start_date_data
                start_date_xpaths = [
                    "//legend[contains(text(), 'Start')]/following::input[@type='text'][1]",
                ]

                for xpath in start_date_xpaths:
                    try:
                        start_date_input = self.page.locator(xpath)
                        start_date_input.wait_for(state="visible", timeout=5000)
                        start_date_input.click()
                        time.sleep(2)
                        start_date_input.clear()
                        time.sleep(1)
                        start_date_input.fill(start_date_value)
                        logger.info(f"Filled start date using xpath: {xpath} with value: {start_date_value}")
                    except Exception as e:
                        logger.info(f"Failed to fill start date using xpath: {xpath} trying next... Error: {e}")
                        move_to_error_folder(json_file, self.error_folder, error_msg=traceback.format_exc())
                        return False

            if start_time:
                try:
                    xpath = "//legend[contains(text(), 'Start')]/following::input[@type='text'][2]"
                    start_time_input = self.page.locator(xpath)
                    start_time_input.wait_for(state="visible", timeout=5000)
                    start_time_input.click()
                    time.sleep(0.5)
                    start_time_input.clear()
                    time.sleep(0.2)
                    start_time_input.fill(start_time)
                    logger.info(f"Successfully filled start time: {start_time}")
                except Exception as e:
                    logger.error(f"Failed to fill start time using xpath: {xpath} trying next... Error: {e}")
                    move_to_error_folder(json_file, self.error_folder, error_msg=traceback.format_exc())
                    return False

            if test_drive == 'Finished':
                try:
                    xpath = "//legend[contains(text(), 'Start')]/following::input[@type='text'][5]"
                    end_time_input = self.page.locator(xpath)
                    end_time_input.wait_for(state="visible", timeout=5000)
                    end_time_input.click()
                    time.sleep(0.5)
                    end_time_input.clear()
                    time.sleep(0.2)
                    end_time_input.fill(end_time_v)
                    logger.info(f"Successfully filled end_date: {end_time_v}")
                except Exception as e:
                    logger.error(f"Failed to fill end date using xpath: {xpath} trying next... Error: {e}")
                    move_to_error_folder(json_file, self.error_folder, error_msg=traceback.format_exc())
                    return False

            try:
                logger.info("Trying to click Brand combobox with multiple XPaths...")
                xpaths = [
                    "//div[@data-target-selection-name='sfdc:RecordField.Event.Brand__c']//a[contains(@class,'select')]",
                    "//span[normalize-space(text())='Brand']/ancestor::div[contains(@class, 'forcePageBlockItem')]//a[contains(@class,'select')]",
                    "//span[normalize-space(text())='Brand']/following::a[contains(@class,'select')][1]"
                ]

                brand_value = brand_data.strip()
                combobox_element = None
                for i, xpath in enumerate(xpaths):
                    try:
                        logger.info(f"Trying XPath {i + 1}: {xpath}")
                        elem = self.page.locator(xpath)
                        elem.wait_for(state="visible", timeout=5000)
                        elem.scroll_into_view_if_needed()
                        time.sleep(1.5)

                        if elem.is_visible() and elem.is_enabled():
                            elem.click()
                            logger.info(f"Brand combobox clicked using XPath {i + 1}: {xpath}")
                            combobox_element = elem
                            break
                    except Exception as e:
                        logger.info(f"XPath {i + 1} failed: {e}")
                        self.page.evaluate("window.scrollBy(0, 250);")
                        time.sleep(1.5)
                        continue
                else:
                    raise Exception("Brand combobox not found/clicked after all XPaths")

                if combobox_element:
                    option_xpaths = [
                        f"//div[contains(@class,'select-options')]//a[@title='{brand_value}']",
                        f"//div[contains(@class,'select-options')]//a[normalize-space(text())='{brand_value}']",
                    ]
                    option_clicked = False
                    for option_xpath in option_xpaths:
                        try:
                            option_element = self.page.locator(option_xpath).first
                            option_element.wait_for(state="visible", timeout=5000)
                            option_element.click()
                            option_clicked = True
                            break
                        except Exception:
                            continue
                    if not option_clicked:
                        raise Exception(f"Brand option not found: {brand_value}")
                    logger.info(f"Brand option '{brand_value}' selected")
            except Exception as final_e:
                logger.error(f"Brand selection failed: {final_e}")
                move_to_error_folder(json_file, self.error_folder, error_msg=traceback.format_exc())
                return False

            try:
                logger.info("Trying to click Model combobox with multiple XPaths...")
                xpaths = [
                    "//div[@data-target-selection-name='sfdc:RecordField.Event.Model__c']//a[contains(@class,'select')]",
                    "//span[normalize-space(text())='Model']/ancestor::div[contains(@class, 'forcePageBlockItem')]//a[contains(@class,'select')]",
                    "//span[normalize-space(text())='Model']/following::a[contains(@class,'select')][1]"
                ]

                model_value = model_data.strip()

                combobox_element = None
                for i, xpath in enumerate(xpaths):
                    try:
                        elem = self.page.locator(xpath)
                        elem.wait_for(state="visible", timeout=5000)
                        elem.scroll_into_view_if_needed()
                        time.sleep(1.5)

                        if elem.is_visible() and elem.is_enabled():
                            elem.click()
                            logger.info(f"Model combobox clicked using XPath {i + 1}: {xpath}")
                            combobox_element = elem
                            break
                    except Exception as e:
                        logger.error(f"some errro on combobox: {e}")
                        time.sleep(1.5)
                else:
                    raise Exception("Model combobox not found/clicked after all XPaths")

                if combobox_element:
                    option_xpaths = [
                        f"//div[contains(@class,'select-options')]//a[@title='{model_value}']",
                        f"//div[contains(@class,'select-options')]//a[normalize-space(text())='{model_value}']",
                    ]
                    option_clicked = False
                    for option_xpath in option_xpaths:
                        try:
                            logger.info(f"Waiting for dropdown option: {option_xpath}")
                            option_element = self.page.locator(option_xpath).first
                            option_element.wait_for(state="visible", timeout=5000)
                            option_element.click()
                            option_clicked = True
                            break
                        except Exception:
                            continue
                    if not option_clicked:
                        raise Exception(f"Model option not found: {model_value}")
                    logger.info(f"Model option '{model_value}' selected.")

            except Exception as final_e:
                logger.error(f"Model selection failed: {final_e}")
                move_to_error_folder(json_file, self.error_folder, error_msg=traceback.format_exc())
                return False

            try:
                description_label_xpath = "(//span[normalize-space(text())='Description'])[2]"
                description_textarea_xpath = "//textarea[@role='textbox' and contains(@class, 'uiInputTextArea')]"

                description_label_elem = self.page.wait_for_selector(description_label_xpath, timeout=10000, state="visible")
                description_label_elem.scroll_into_view_if_needed()

                description_textarea_elem = self.page.wait_for_selector(description_textarea_xpath, timeout=10000, state="visible")
                description_textarea_elem.scroll_into_view_if_needed()
                description_textarea_elem.click()

                if description_data:
                    description_comment = description_data.strip()
                    description_textarea_elem.fill("")
                    description_textarea_elem.fill(description_comment)
                    logger.info(f"Description filled: {description_comment}")
                else:
                    logger.info("No description data found (null); skipping Description field.")
            except Exception as e:
                logger.error(f"Failed to fill Description field: {e}")
                move_to_error_folder(json_file, self.error_folder)
                return False

            try:
                save_btn_xpath = "(//button[@title='Save' and contains(@class, 'uiButton--brand') and .//span[text()='Save']])[last()]"
                save_btn = self.page.wait_for_selector(save_btn_xpath, timeout=10000, state="visible")
                save_btn.scroll_into_view_if_needed()
                save_btn.click()
                logger.info("Save clicked successfully")
            except Exception as e:
                logger.error(f"Save button error:{e}")
                move_to_error_folder(json_file, self.error_folder)
                return False

            try:
                old_url = "https://cxp.my.site.com/CXP/s/lead/Lead/Default"
                self.page.wait_for_url(lambda url: url != old_url, timeout=60000)
                current_url = self.page.url
                logger.info(f"Captured URL: {current_url}")

                file_name = "EventUpdatePut1.json"
                lead_data = {"event_id": event_id_followup, "url": current_url}
                with open(file_name, 'w') as json_files:
                    json.dump(lead_data, json_files, indent=4)

                with open(file_name, 'r') as json_files:
                    payload = json.load(json_files)

                context = ssl._create_unverified_context()
                conn = http.client.HTTPSConnection("api.prod.smartassistapp.in", context=context, timeout=300)
                payload_json = json.dumps(payload)
                username = "rpa_user"
                password = "ukxwwtvrbksqwobt20240708"
                import base64

                auth = base64.b64encode(f"{username}:{password}".encode()).decode()

                headers = {
                    "Content-Type": "application/json",
                    "Content-Length": str(len(payload_json)),
                    "Authorization": f"Basic {auth}"
                }
                conn.request("PUT", "/api/RPA/events/updated/flag-inactive", body=payload_json, headers=headers)
                response = conn.getresponse()
                response_data = response.read().decode()
                logger.info(response.status)

                if response.status == 200:
                    logger.info("Successfully updated the eventupdate data via PUT request")
                else:
                    logger.error(f"Failed to update eventupdate data. HTTP {response.status}: {response_data}")
                    return False
            except Exception as e:
                logger.error(f"PUT request error: {e}")
                move_to_error_folder(json_file, self.error_folder)
                return False

            try:
                self.page.goto("https://cxp.my.site.com/CXP/s/lead/Lead/Default")
                logger.info("Returned to main page for next event update")
            except Exception as e:
                logger.error(f"Error returning to main page: {e}")
                move_to_error_folder(json_file, self.error_folder)

            return True

        except Exception as e:
            logger.error(f"Error in execute_event_update_workflow: {e}")
            return False
    def run_continuous_batch(self):
        """Main batch processing loop - ONE browser for ALL files"""
        logger.info(" Starting continuous batch processor for eventupdate..")

       
        if not self.setup_browser_once():
            logger.error("Failed to setup browser, moving all files to error folder...")

            json_files = glob.glob(os.path.join(self.folder_path, "*.json"))
            for json_file in json_files:
                move_to_error_folder(json_file, self.error_folder, error_msg="Browser setup failed")

            return  # Exit the batch processor
        
        consecutive_empty_checks = 0
        MAX_EMPTY_CHECKS = 1 # 6 empty checks = 1 minute
        CHECK_INTERVAL = 10   # Check every 10 seconds
        
        try:
            while True:
                json_files = glob.glob(os.path.join(self.folder_path, "*.json"))
                
                if not json_files:
                    consecutive_empty_checks += 1
                    logger.info(f"â³ No files found ({consecutive_empty_checks}/{MAX_EMPTY_CHECKS}) - Waiting {CHECK_INTERVAL}s...")
                    
                    if consecutive_empty_checks >= MAX_EMPTY_CHECKS:
                        logger.info("ðŸ›‘ No new files for extended period. Shutting down batch processor.")
                        break
                    
                    time.sleep(CHECK_INTERVAL)
                    continue
                
                consecutive_empty_checks = 0
                
                json_files.sort(key=os.path.getmtime)
                logger.info(f"ðŸ“‹ Found {len(json_files)} files to process in batch")
                
                for json_file in json_files:
                    success = self.process_single_file_batch(json_file)
                    if success:
                        logger.info(f"âœ… Batch processed: {os.path.basename(json_file)}")
                    else:
                        logger.warning(f"âŒ Batch failed: {os.path.basename(json_file)}")
                    
                    time.sleep(2)  # Small delay between tasks
                

                time.sleep(5)  # Wait before next check
                
        except Exception as e:
            logger.error(f"âŒ Error in batch processor: {e}")
        finally:
            try:
                getattr(self.page, "close", lambda: None)()
                getattr(self.page.context, "close", lambda: None)()
                getattr(self.page.context.browser, "close", lambda: None)()
                getattr(self.pw, "stop", lambda: None)()
                logger.info("ðŸ”’ Browser closed after batch processing")
            except Exception as e:
                logger.error(f"âš ï¸ Error closing browser: {e}")

def run_continuous_batch():
    """Entry point for batch processing called by API"""
    processor = EventUpdateBatchProcessor()
    processor.run_continuous_batch()

if __name__ == "__main__":
    print("ðŸš€ Starting Event Update RPA in standalone mode...")
    run_continuous_batch()