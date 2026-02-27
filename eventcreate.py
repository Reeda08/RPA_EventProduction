








        
            
                
            

























            

        
            
            
            
            
            
            




            
















                
                        
                        
                        
                        
                        
                        





























                    




            









                











                    

            




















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
import http
from custom_logerror import logger


class EventBatchProcessor:
    def __init__(self):
        self.folder_path = "tempeventcreate"
        self.processed_folder = "tempeventcreate/processed"
        self.error_folder = "tempeventcreate/errors"
        self.puturl = "tempeventcreate/eventcreateput"
        self.puturl_folder = "tempeventcreate/puturl"

        os.makedirs(self.folder_path, exist_ok=True)
        os.makedirs(self.processed_folder, exist_ok=True)
        os.makedirs(self.error_folder, exist_ok=True)
        os.makedirs(self.puturl_folder, exist_ok=True)

        self.page = None
        self.is_logged_in = False
        self.pw = None

    def setup_browser_once(self):
        try:
            self.playwright = sync_playwright().start()
            self.browser = self.playwright.chromium.launch(
                headless=False,
                args=[
                    '--disable-gpu',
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
                viewport={"width": 1366, "height": 768},
                ignore_https_errors=True
            )
            self.page = context.new_page()

            logger.info("Playwright browser started successfully for EventCreate!")


        
            cookie_success = load_cookies(self.page)
            
            if cookie_success:
                logger.info("✅ Cookie login successful")
                self.is_logged_in = True
            else:
                logger.info("🔄 Cookies failed - using fresh login (this is normal)")
                self.is_logged_in = login_with_fallback(self.page)
                
                if self.is_logged_in:
                    logger.info("💾 Saving fresh cookies for next run...")
            
            return self.is_logged_in

        except Exception as e:
            logger.error(f"Browser setup failed: {e}", exc_info=True)
            return False

    def save_error_details(self, json_file, error_message):
        try:
            filename = os.path.basename(json_file)
            error_filename = f"ERROR_{filename}"
            error_path = os.path.join(self.error_folder, error_filename)

            with open(json_file, 'r', encoding='utf-8') as f:
                original_data = json.load(f)

            error_data = {
                "original_data": original_data,
                "error_message": error_message,
                "timestamp": datetime.now().isoformat(),
                "traceback": traceback.format_exc(),
                "browser_url": self.page.url if self.page else "Unknown",   # ✅ fixed
                "login_status": self.is_logged_in
            }

            with open(error_path, 'w', encoding='utf-8') as f:
                json.dump(error_data, f, indent=4)

            os.remove(json_file)
            logger.info(f"💾 Error details saved: {error_filename}")

        except Exception as e:
            logger.info(f"❌ Error saving error details: {e}")

    def unwrap_original_data(self, data):
        """Flatten nested original_data wrappers if present"""
        while isinstance(data, dict) and "original_data" in data:
            data = data["original_data"]
        return data

    def process_single_file_batch(self, json_file):
        try:
            logger.info(f"📄 Processing eventCreate file: {os.path.basename(json_file)}")

            with open(json_file, 'r', encoding='utf-8') as f:
                data = json.load(f)

            data = self.unwrap_original_data(data)

            if isinstance(data, dict):
                data = [data]

            if not isinstance(data, list):
                logger.info(f"❌ ERROR: Expected list, got {type(data)}")
                return False

            success = True
            for i, entry in enumerate(data):
                logger.info(f" Processing entry {i + 1}/{len(data)}")
                task_success = self.process_single_task(entry, json_file)
                if not task_success:
                    if task_success is None:
                        continue  # skip gracefully
                    success = False
                    error_msg = f"event create failed for entry {i + 1} in file {json_file}"
                    logger.warning(error_msg, exc_info=True)
                    break

            if success:
                filename = os.path.basename(json_file)
                processed_path = os.path.join(self.processed_folder, filename)
                os.rename(json_file, processed_path)
                logger.info(f"✅ event create successfully, file moved: {filename}")
                return True
            else:
                if os.path.exists(json_file):
                    self.save_error_details(json_file, "❌ event create failed, file moved to errors")
                else:
                    logger.info("❌ Error file already moved by workflow step; skipping save_error_details")
                return False

        except Exception as e:
            logger.info(f"❌ Error processing event create file {json_file}: {str(e)}")
            return False

    def process_single_task(self, entry, json_file):
        try:
            test_drive = entry.get("status")
            test_drive = "Planned"
            event_id_followup = entry.get('event_id')
            subject_data = entry.get('subject')
            start_date = entry.get('startDate')
            brand_data = entry.get('brand', '')
            model_data = entry.get('model', '')
            start_time = entry.get('start_time', '')
            owner_email = entry.get('owner_email')
            description_data = entry.get('description', '')
            lead_url = entry.get('lead_url', '')
            oppo_url = entry.get("opp_url", '')

            if not self.is_logged_in or "login" in self.page.url.lower():   # ✅ fixed
                print("🔐 Re-authentication needed...")
                login_with_fallback(self.page)
                self.is_logged_in = True
            else:
                logger.info("✅ Already logged in")

            logger.info(f"Current URL: {self.page.url}")

            try:
                default_url = "https://cxp.my.site.com/CXP/s/lead/Lead/Default"
                self.page.goto(default_url, wait_until="load", timeout=60000)

                target_url = oppo_url if oppo_url else lead_url
                self.page.goto(target_url, wait_until="load", timeout=60000)

                logger.info(f"🌐 Opened URL: {target_url}")
            except Exception as e:
                logger.info(f"❌ Error opening URL: {e}")

                return False

            import nest_asyncio
            import asyncio

            nest_asyncio.apply()
            
            loop = asyncio.get_event_loop()
            return self.execute_task_creation_workflow(
                event_id_followup, subject_data, test_drive, start_date,
                brand_data, model_data, start_time, owner_email,
                description_data, json_file
            )

        except Exception as e:
            logger.info(f"❌ Error in process_single_task: {e}")
            return False
        
    def save_failed_put_with_url(self, json_file, lead_id, captured_url, error_code, error_message):
        """PUT fail hui lekin URL capture hui - usko save karo"""
        try:
            with open(json_file, 'r', encoding='utf-8') as f:
                original_data = json.load(f)
            
            original_filename = os.path.basename(json_file)
            error_path = os.path.join(self.puturl_folder, original_filename)
            
            original_data["captured_url"] = captured_url
            original_data["put_attempted"] = True
            original_data["put_status"] = "FAILED"
            original_data["put_error"] = {
                "error_code": error_code,
                "error_message": error_message,
                "timestamp": datetime.now().isoformat()
            }
            
            failed_data = original_data
            
            with open(error_path, 'w', encoding='utf-8') as f:
                json.dump(failed_data, f, indent=4, ensure_ascii=False)
            
            logger.info(f"💾 PUT failed but URL saved saved with original filename: {original_filename}")
            
        except Exception as e:
            logger.error(f"❌ Error saving failed PUT data: {e}")
            move_to_error_folder(json_file, self.puturl_folder)


    def execute_task_creation_workflow(self, event_id_followup, subject_data, test_drive, start_date, brand_data,
                                   model_data, start_time, owner_email, description_data, json_file):
        try:
            logger.info(f"🌐 Starting event Creation for:")

            logger.info("⏳ Waiting for redirect from Lead to Account/Contact...")
            try:
                self.page.wait_for_url("**/lightning/r/(Account|Contact)/**", timeout=2000)
            except Exception:
                logger.warning("⚠️ Redirect did not happen within timeout, continuing with current URL...")

            current_urls = self.page.url
            logger.info(f"✅ Final redirected URL: {current_urls}")
            
            if "account" in current_urls or "contact" in current_urls:
                try:
                    related_button = self.page.locator("//span[text()='Related']")
                    related_button.wait_for(state="visible", timeout=15000)
                    related_button.click()
                    time.sleep(2)
                    self.page.evaluate("window.scrollBy(0, 300);")
                    logger.info("✅ click on related")
                except Exception as e:
                    logger.error(f"❌ Error in related button selection: {e}")
                    move_to_error_folder(json_file, self.error_folder, error_msg=traceback.format_exc())
                    return False
            else:
                time.sleep(1.5)
                self.page.evaluate("window.scrollBy(0, 700);")
                time.sleep(2)

            time.sleep(2)
            try:
                new_event_xpaths = [
                    "//a[@title='New Event']",
                    "//a[@title='New Event' and contains(@class, 'forceActionLink')]",
                    "//button[@title='New Event']",
                ]
                clicked_new_event = False
                for xp in new_event_xpaths:
                    try:
                        element = self.page.locator(xp).first
                        element.wait_for(state="visible", timeout=7000)
                        element.scroll_into_view_if_needed()
                        element.click()
                        clicked_new_event = True
                        break
                    except Exception:
                        continue
                if not clicked_new_event:
                    raise Exception("New Event button not found")
                time.sleep(5)

            except Exception as e:
                logger.info(f"some error in new event button: {e}")
                move_to_error_folder(json_file, self.error_folder, error_msg=traceback.format_exc())
                return False

            try:
                next_button = self.page.locator("//span[normalize-space()='Next']")
                next_button.wait_for(state="visible", timeout=20000)
                next_button.click()
                time.sleep(5)

            except Exception as e:
                logger.info(f"some error hai: {e}")
                move_to_error_folder(json_file, self.error_folder, error_msg=traceback.format_exc())
                return False

            try:
                delete_anchor = self.page.locator("//div[@class='uiInput sfaEventOwnerPreventEntityChange uiInput--default']//div[@class='uiInput forceSearchInputLookupDesktop uiInput--default']//div//span[@class='deleteIcon']")
                delete_anchor.wait_for(state="visible", timeout=20000)
                delete_anchor.click()
                logger.info(" Clicked deleteAction for Smart Assist.")

            except Exception as e:
                logger.info(f"Error entering subject: {e}")
                move_to_error_folder(json_file, self.error_folder, error_msg=traceback.format_exc())
                return False










                
                        
                        
                        
                        
                        
                        





            try:
                search_input_xpath = "//input[@placeholder='Search People...']"
                search_input = self.page.locator(search_input_xpath)
                search_input.wait_for(state="visible", timeout=15000)
                search_input.fill(owner_email)  # 👈 email from JSON

                time.sleep(3)  # Wait for dropdown suggestion to load
                time.sleep(2)  # Wait for dropdown suggestion to load - Increased to 7s for safety

                email_result_xpath_2 = f"//div[contains(@class, 'lookup__header') or contains(@class, 'lookup__item')][.//span[contains(text(), '{owner_email}')]]"

                result_xpaths_to_try = [
                    email_result_xpath_2,
                ]

                result_clicked = False
                for xpath_to_try in result_xpaths_to_try:
                    try:
                        print(f"DEBUG: Trying XPath: {xpath_to_try}")
                        email_result_element = self.page.locator(xpath_to_try)
                        email_result_element.wait_for(state="visible", timeout=20000)
                        print("yaha tak aaya hai.")
                        email_result_element.click()
                        time.sleep(3)
                        logger.info(f" Clicked dynamic email search result '{owner_email}' using XPath: {xpath_to_try}.")
                        print(f" Dynamic email search result '{owner_email}' clicked using XPath: {xpath_to_try}.")
                        result_clicked = True
                        break
                    except Exception as inner_e:
                        logger.warning(f"Attempt with dynamic XPath '{xpath_to_try}' failed for email '{owner_email}': {inner_e}. Retrying with next XPath.")
                        print(f"DEBUG: Attempt with dynamic XPath '{xpath_to_try}' failed: {inner_e}")
                        continue

                if not result_clicked:
                    logger.error(f"  Could not click on the dynamic email search result for '{owner_email}' after trying all XPaths. Skipping this lead.")
                    print(f"  Failed to click on the dynamic email search result for '{owner_email}'. Skipping this lead.")

            except Exception as e:
                logger.error(f"  Error interacting with Partner Users search input: {e}")
                print(f"  Error typing email: {e}")
                self.move_processing_to_error(json_file, "Owner search input failure")
                return False
            
            try:
                time.sleep(1.5)
                logger.info(" Partner Users popup/modal appeared.")

                xpaths_to_try = [
                    f"//tr[.//a[@href='mailto:{owner_email}']]/td/a[contains(@class, 'outputLookupLink')]",
                    f"//tr[.//td[contains(., '{owner_email}')]]//a[contains(@class, 'outputLookupLink')]",
                ]

                fallback_xpaths = [
                    "//div[contains(@class,'forceSearchResultsGridView')]//tbody//tr//a[contains(@class, 'outputLookupLink') and contains(@href,'/profile/')]",
                    "(//div[contains(@class,'forceSearchResultsGridView')]//tbody//tr[1]//a[contains(@class, 'outputLookupLink') and contains(@href,'/profile/')])[1]",
                ]

                all_xpaths_to_try = xpaths_to_try + fallback_xpaths
                name_clicked_in_popup = False
                for xpath in all_xpaths_to_try:
                    try:
                        full_name_link_element = self.page.locator(xpath).first
                        element_count = self.page.locator(xpath).count()
                        print(f"DEBUG: Found {element_count} elements for XPath: {xpath}")

                        if element_count == 0:
                            print(f"DEBUG: No elements found, trying next XPath...")
                            continue

                        full_name_link_element.wait_for(state="visible", timeout=25000)
                        time.sleep(1.5)
                        try:
                            full_name_link_element.click(timeout=5000)
                        except Exception:
                            full_name_link_element.evaluate("el => el.click()")
                        
                        time.sleep(1.5)
                        logger.info(f" Clicked Full Name in Partner Users popup using XPath: {xpath}.")
                        name_clicked_in_popup = True
                        break

                    except Exception as e:
                        logger.warning(f"  Failed to click Full Name with XPath '{xpath}': {e}. Trying next XPath.")
                        print(f"DEBUG: Failed to click Full Name with XPath '{xpath}': {e}")
                        continue

                if not name_clicked_in_popup:
                    try:
                        js_pick_result = self.page.evaluate(
                            """(ownerEmail) => {
                                const grid = document.querySelector("div.forceSearchResultsGridView");
                                if (!grid) return "NO_GRID";
                                const rows = Array.from(grid.querySelectorAll("tbody tr"));
                                if (!rows.length) return "NO_ROWS";

                                const normalize = (s) => (s || "").trim().toLowerCase();
                                const target = normalize(ownerEmail);
                                let chosenRow = null;

                                // 1) Exact email row match
                                for (const row of rows) {
                                    const mail = row.querySelector("a[href^='mailto:']");
                                    if (mail && normalize(mail.textContent) === target) {
                                        chosenRow = row;
                                        break;
                                    }
                                }

                                // 2) Same domain fallback
                                if (!chosenRow && target.includes("@")) {
                                    const domain = target.split("@")[1];
                                    for (const row of rows) {
                                        const mail = row.querySelector("a[href^='mailto:']");
                                        if (mail) {
                                            const m = normalize(mail.textContent);
                                            if (m.endsWith("@" + domain)) {
                                                chosenRow = row;
                                                break;
                                            }
                                        }
                                    }
                                }

                                // 3) First row fallback
                                if (!chosenRow) chosenRow = rows[0];

                                const profileLink = chosenRow
                                    ? chosenRow.querySelector("a.outputLookupLink[href*='/profile/']")
                                    : null;

                                if (!profileLink) return "NO_PROFILE_LINK";
                                profileLink.click();
                                return normalize(profileLink.textContent) || "CLICKED";
                            }""",
                            owner_email
                        )
                        logger.info(f" JS popup row-select result: {js_pick_result}")
                        if js_pick_result not in ["NO_GRID", "NO_ROWS", "NO_PROFILE_LINK"]:
                            name_clicked_in_popup = True
                    except Exception as js_e:
                        logger.warning(f" JS popup row-select fallback failed: {js_e}")

                if not name_clicked_in_popup:
                    logger.error("  Could not click on Full Name in the popup table after trying all stable XPaths.")
                    self.move_processing_to_error(json_file, "Could not click on Full Name in popup")
                    return False

                try:
                    self.page.locator("section[role='dialog']", has_text="User Results").first.wait_for(
                        state="hidden",
                        timeout=10000
                    )
                except Exception:
                    self.page.keyboard.press("Escape")
                    self.page.wait_for_timeout(800)

                time.sleep(3)

            except Exception as e:
                logger.error(f"  Error during Full Name selection in Partner Users popup for email '{owner_email}': {e}")
                self.move_processing_to_error(json_file, "Popup Full Name exception")
                return False





            subject_value = subject_data

            xpaths = [
                "//label[contains(text(), 'Subject')]/following::input[1]",
                "//input[contains(@class, 'slds-combobox__input') and @role='combobox']",
                "//input[@type='text' and contains(@aria-haspopup, 'listbox')]"
            ]

            for xpath in xpaths:
                try:
                    subject_input = self.page.locator(xpath)
                    subject_input.wait_for(state="visible", timeout=5000)
                    subject_input.click()
                    logger.info(f"Clicked subject input using xpath: {xpath}")
                    time.sleep(1)

                    dropdown_option_xpath = f"//lightning-base-combobox-item//span[contains(text(), '{subject_value}')]"
                    dropdown_option = self.page.locator(dropdown_option_xpath)
                    dropdown_option.wait_for(state="visible", timeout=5000)
                    dropdown_option.click()
                    logger.info(f"Selected subject value: {subject_value}")
                    break
                except Exception as e:
                    logger.info(f"Failed with xpath: {xpath} trying next... Error: {e}")
                    move_to_error_folder(json_file, self.error_folder, error_msg=traceback.format_exc())
                    return False

            start_date_value = start_date
            print(start_date_value)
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

            try:
                logger.info("🚀 Trying to click Brand combobox with multiple XPaths...")
                try:
                    modal_content = self.page.locator(".slds-modal__content").last
                    if modal_content.count() > 0:
                        modal_content.first.evaluate("el => el.scrollBy(0, 350)")
                        self.page.wait_for_timeout(400)
                except Exception:
                    pass

                xpaths = [
                    "//div[@data-target-selection-name='sfdc:RecordField.Event.Brand__c']//a[contains(@class,'select')]",
                    "//span[normalize-space(text())='Brand']/ancestor::div[contains(@class,'forcePageBlockItem')]//a[contains(@class,'select')]",
                    "//span[normalize-space(text())='Brand']/following::a[contains(@class,'select')][1]"
                ]

                brand_value = brand_data.strip()

                combobox_element = None
                for i, xpath in enumerate(xpaths):
                    try:
                        logger.info(f"🔍 Trying XPath {i + 1}: {xpath}")
                        elem = self.page.locator(xpath)
                        elem.wait_for(state="visible", timeout=5000)
                        elem.scroll_into_view_if_needed()
                        time.sleep(1.5)

                        if elem.is_visible() and elem.is_enabled():
                            elem.click()
                            logger.info(f" Brand combobox clicked using XPath {i + 1}: {xpath}")
                            combobox_element = elem
                            break
                    except Exception as e:
                        logger.info(f"❌ XPath {i + 1} failed: {e}")
                        try:
                            modal_content = self.page.locator(".slds-modal__content").last
                            if modal_content.count() > 0:
                                modal_content.first.evaluate("el => el.scrollBy(0, 250)")
                        except Exception:
                            pass
                        self.page.evaluate("window.scrollBy(0, 250);")
                        time.sleep(1.5)
                        continue
                else:
                    raise Exception("❌ Brand combobox not found/clicked after all XPaths.")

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
                    logger.info(f" Brand option '{brand_value}' selected.")
            except Exception as final_e:
                logger.error(f"🔥 Brand selection failed: {final_e}")
                move_to_error_folder(json_file, self.error_folder, error_msg=traceback.format_exc())
                return False

            try:
                try:
                    modal_content = self.page.locator(".slds-modal__content").last
                    if modal_content.count() > 0:
                        modal_content.first.evaluate("el => el.scrollBy(0, 260)")
                        self.page.wait_for_timeout(300)
                except Exception:
                    pass

                status_trigger_xpaths = [
                    "//div[@data-target-selection-name='sfdc:RecordField.Event.Test_Drive_Status__c']//a[contains(@class,'select')]",
                    "//div[@data-target-selection-name='sfdc:RecordField.Event.Status']//a[contains(@class,'select')]",
                    "//div[contains(@data-target-selection-name,'sfdc:RecordField.Event.') and contains(@data-target-selection-name,'Status')]//a[contains(@class,'select')]",
                    "//span[normalize-space(text())='Test Drive Status']/ancestor::div[contains(@class,'forcePageBlockItem')]//a[contains(@class,'select')]",
                    "//span[normalize-space(text())='Status']/ancestor::div[contains(@class,'forcePageBlockItem')]//a[contains(@class,'select')]",
                    "//span[normalize-space(text())='Event Status']/ancestor::div[contains(@class,'forcePageBlockItem')]//a[contains(@class,'select')]",
                ]

                status_trigger_clicked = False
                status_already_selected = False
                for status_xpath in status_trigger_xpaths:
                    try:
                        status_elem = self.page.locator(status_xpath).first
                        status_elem.wait_for(state="visible", timeout=4000)
                        current_status_text = status_elem.inner_text().strip()
                        if current_status_text.lower() == str(test_drive).strip().lower():
                            status_already_selected = True
                            status_trigger_clicked = True
                            logger.info(f" Event status already set to '{current_status_text}'.")
                            break
                        status_elem.scroll_into_view_if_needed()
                        status_elem.click()
                        status_trigger_clicked = True
                        break
                    except Exception:
                        continue

                if status_trigger_clicked:
                    if status_already_selected:
                        logger.info(f" Event status option '{test_drive}' selected.")
                    else:
                        status_option_xpaths = [
                            f"//div[contains(@class,'select-options')]//a[@title='{test_drive}']",
                            f"//div[contains(@class,'select-options')]//a[normalize-space(text())='{test_drive}']",
                        ]
                        status_selected = False
                        for option_xpath in status_option_xpaths:
                            try:
                                logger.info(f"Waiting for dropdown option: {option_xpath}")
                                option_element = self.page.locator(option_xpath).first
                                option_element.wait_for(state="visible", timeout=5000)
                                option_element.click()
                                status_selected = True
                                break
                            except Exception:
                                continue

                        if status_selected:
                            logger.info(f" Event status option '{test_drive}' selected.")
                        else:
                            raise Exception(f"Could not select event status option '{test_drive}'")
                else:
                    raise Exception("Event status dropdown not found")

            except Exception as e:
                logger.error(f"Event status selection failed: {e}")
                move_to_error_folder(json_file, self.error_folder, error_msg=traceback.format_exc())
                return False

            try:
                logger.info("🚀 Trying to click Model combobox with multiple XPaths...")
                try:
                    modal_content = self.page.locator(".slds-modal__content").last
                    if modal_content.count() > 0:
                        modal_content.first.evaluate("el => el.scrollBy(0, 220)")
                        self.page.wait_for_timeout(300)
                except Exception:
                    pass
                xpaths = [
                    "//div[@data-target-selection-name='sfdc:RecordField.Event.Model__c']//a[contains(@class,'select')]",
                    "//span[normalize-space(text())='Model']/ancestor::div[contains(@class,'forcePageBlockItem')]//a[contains(@class,'select')]",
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
                            logger.info(f" Model combobox clicked using XPath {i + 1}: {xpath}")
                            combobox_element = elem
                            break
                    except Exception as e:
                        logger.error(f"some errro on combobox: {e}")
                        try:
                            modal_content = self.page.locator(".slds-modal__content").last
                            if modal_content.count() > 0:
                                modal_content.first.evaluate("el => el.scrollBy(0, 220)")
                        except Exception:
                            pass

                        time.sleep(1.5)
                else:
                    raise Exception("❌ Model combobox not found/clicked after all XPaths.")

                if combobox_element:
                    option_xpaths = [
                        f"//div[contains(@class,'select-options')]//a[@title='{model_value}']",
                        f"//div[contains(@class,'select-options')]//a[normalize-space(text())='{model_value}']",
                    ]
                    option_clicked = False
                    for option_xpath in option_xpaths:
                        try:
                            logger.info(f"🔍 Waiting for dropdown option: {option_xpath}")
                            option_element = self.page.locator(option_xpath).first
                            option_element.wait_for(state="visible", timeout=5000)
                            option_element.click()
                            option_clicked = True
                            break
                        except Exception:
                            continue
                    if not option_clicked:
                        raise Exception(f"Model option not found: {model_value}")
                    logger.info(f" Model option '{model_value}' selected.")

            except Exception as final_e:
                logger.error(f"🔥 Model selection failed: {final_e}")
                move_to_error_folder(json_file, self.error_folder, error_msg=traceback.format_exc())
                return False
            
            if description_data:

                try:
                    logger.info("🚀 Trying to scroll to and fill Description field...")

                    description_label_xpath = "//label[span[text()='Description']]"
                    description_textarea_xpath = "//textarea[@role='textbox' and contains(@class, 'uiInputTextArea')]"

                    description_label_elem = self.page.locator(description_label_xpath)
                    description_label_elem.wait_for(state="visible", timeout=5000)
                    description_label_elem.scroll_into_view_if_needed()
                    time.sleep(1)

                    description_textarea_elem = self.page.locator(description_textarea_xpath)
                    description_textarea_elem.wait_for(state="visible", timeout=5000)
                    description_textarea_elem.click()
                    time.sleep(0.5)

                    if description_data:
                        description_comment = description_data.strip()
                        description_textarea_elem.clear()
                        time.sleep(0.3)
                        description_textarea_elem.fill(description_comment)
                        logger.info(f" Description field filled with comment: {description_comment}")
                    else:
                        logger.warning("⚠️ No description data found (null); skipping Description field.")
                except Exception as e:
                    logger.error(f"Failed to fill Description field: {e}")
                    move_to_error_folder(json_file, self.error_folder, error_msg=traceback.format_exc())
                    return False

            try:
                save_xpaths = [
                    "//div[contains(@class,'button-container-inner')]//button[@title='Save']",
                    "(//button[@title='Save' and contains(@class, 'uiButton--brand') and .//span[text()='Save']])[last()]",
                    "//button[@title='Save' and .//span[normalize-space(text())='Save']]",
                ]
                save_clicked = False
                for save_xpath in save_xpaths:
                    try:
                        save_btn = self.page.locator(save_xpath).last
                        save_btn.wait_for(state="attached", timeout=5000)
                        save_btn.click(timeout=4000)
                        save_clicked = True
                        break
                    except Exception:
                        try:
                            save_btn = self.page.locator(save_xpath).last
                            save_btn.evaluate("el => el.click()")
                            save_clicked = True
                            break
                        except Exception:
                            continue
                if not save_clicked:
                    raise Exception("Save button not clickable")
                logger.info("Save button successfully")
            except Exception as e:
                logger.error(f"Save button error: {str(e)}")
                move_to_error_folder(json_file, self.error_folder, error_msg=traceback.format_exc())
                return False

            time.sleep(5)

            try:
                toast_element = self.page.locator("//div[contains(@class,'forceToastMessage')]//a[contains(@class, 'forceActionLink')]")
                toast_element.wait_for(state="visible", timeout=10000)
                
                if toast_element.is_visible():

                    toast_element.click()
                else:
                    move_to_error_folder(json_file, self.puturl, error_msg=traceback.format_exc())

            except Exception as e:
                logger.error(f"Toast message handling: {e}")
                move_to_error_folder(json_file, self.puturl, error_msg=traceback.format_exc())
                return False

            try:
                old_url = "https://cxp.my.site.com/CXP/s/lead/Lead/Default"

                self.page.wait_for_url(lambda url: url != old_url, timeout=60000)
                current_url = self.page.url
                logger.info(f" Captured URL: {current_url}")

                file_name = "EventCreatePut.json"
                lead_data = {"event_id": event_id_followup, "url": current_url}

                with open(file_name, 'w') as f:
                    json.dump(lead_data, f, indent=4)

                with open(file_name, 'r') as f:
                    payload = json.load(f)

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
                conn.request("PUT", "/api/RPA/events/new/flag-inactive", body=payload_json, headers=headers)
                response = conn.getresponse()
                response_data = response.read().decode()
                conn.close()
                try:
                    response_json = json.loads(response_data)
                except:
                    response_json = {}

                if response.status == 200 and response_json.get("status") != 502:
                    logger.success(" Successfully create event data via PUT request!",lead_data)
                    logger.success(f"PUT Response: {response_data}")
                else:
                    logger.info(f"❌ Failed to create event create put data. HTTP {response.status}: {response_data}")
                    self.save_failed_put_with_url(json_file, event_id_followup, current_url, response.status, response_data)
                    
                    return False
            except Exception as e:
                logger.error(f"❌ PUT request error: {e}")
                self.save_failed_put_with_url(json_file, event_id_followup, current_url, response.status, response_data)
                return False

            try:
                self.page.goto("https://cxp.my.site.com/CXP/s/lead/Lead/Default")
                time.sleep(2)
                logger.info(" Returned to main page for next task")
            except Exception as e:
                logger.error(f"⚠️ Error returning to main page: {e}")
            return True
            
        except Exception as e:
            logger.error(f"❌ Error in execute_task_creation_workflow: {e}")
            move_to_error_folder(json_file, self.error_folder, error_msg=traceback.format_exc())
            return False


    def run_continuous_batch(self):
        logger.info("🚀 Starting continuous batch processor...")

        if not self.setup_browser_once():
            logger.error("❌ Failed to setup browser, moving all files to error folder...")
            json_files = glob.glob(os.path.join(self.folder_path, "*.json"))
            for json_file in json_files:
                move_to_error_folder(json_file, self.error_folder, error_msg="Browser setup failed")
            return

        consecutive_empty_checks = 0
        MAX_EMPTY_CHECKS = 1
        CHECK_INTERVAL = 10

        try:
            while True:
                json_files = glob.glob(os.path.join(self.folder_path, "*.json"))

                if not json_files:
                    consecutive_empty_checks += 1
                    logger.info(f"⏳ No files found ({consecutive_empty_checks}/{MAX_EMPTY_CHECKS}) - Waiting {CHECK_INTERVAL}s...")

                    if consecutive_empty_checks >= MAX_EMPTY_CHECKS:
                        logger.info("🛑 No new files for extended period. Shutting down batch processor.")
                        break

                    time.sleep(CHECK_INTERVAL)
                    continue

                consecutive_empty_checks = 0
                json_files.sort(key=os.path.getmtime)
                logger.info(f"📃 Found {len(json_files)} files to process in batch")

                for json_file in json_files:
                    success = self.process_single_file_batch(json_file)
                    if success:
                        logger.info(f"✅ Batch processed: {os.path.basename(json_file)}")
                    else:
                        logger.error(f"❌ Batch failed: {os.path.basename(json_file)}")

                    time.sleep(2)

                logger.info(f"🎉 Batch of {len(json_files)} files completed!")
                time.sleep(5)

        except Exception as e:
            logger.error(f"❌ Error in batch processor: {e}")
        finally:
            try:
                getattr(self.page, "close", lambda: None)()
                getattr(self.page.context, "close", lambda: None)()
                getattr(self.page.context.browser, "close", lambda: None)()
                getattr(self.pw, "stop", lambda: None)()
                logger.info("🔒 Browser closed after batch processing")
            except Exception as e:
                logger.error(f"⚠️ Error closing browser: {e}")


def run_continuous_batch():
    processor = EventBatchProcessor()
    processor.run_continuous_batch()


if __name__ == "__main__":
    print("🚀 Starting EventCreate RPA in standalone mode...")
    run_continuous_batch()
