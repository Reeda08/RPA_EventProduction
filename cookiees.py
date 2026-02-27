
import os
import pickle
import time
import logging
from playwright.sync_api import sync_playwright


def save_cookies_per_domain(page):
    main_domain = "https://cxp.my.salesforce.com/"
    page.goto(main_domain)
    time.sleep(2)
    main_cookies = page.context.cookies()
    main_cookies_file = os.path.join(os.path.dirname(__file__), "cookies_main.pkl")
    with open(main_cookies_file, "wb") as f:
        pickle.dump(main_cookies, f)
    logging.info(f"💾 Saved main domain cookies to {main_cookies_file}")

    try:
        app_launcher = page.locator("//button[@title='App Launcher']")
        app_launcher.wait_for(state="visible", timeout=10000)
        app_launcher.click()
        time.sleep(2)

        cxp_lightning = page.locator("//p[text()='CXP Lightning']")
        cxp_lightning.wait_for(state="visible", timeout=10000)
        cxp_lightning.click()
        time.sleep(3)

        second_domain = "https://cxp.my.site.com/CXP/s/"
        page.goto(second_domain)
        time.sleep(3)

        second_cookies = page.context.cookies()
        second_cookies_file = os.path.join(os.path.dirname(__file__), "cookies_second.pkl")
        with open(second_cookies_file, "wb") as f:
            pickle.dump(second_cookies, f)
        logging.info(f"💾 Saved second domain cookies to {second_cookies_file}")

    except Exception as e:
        logging.warning(f"Could not save community cookies properly: {e}")


def is_cookie_valid_for_domain(cookie, current_domain):
    cookie_domain = cookie.get('domain', '')
    if cookie_domain.startswith('.'):
        cookie_domain = cookie_domain[1:]
    return cookie_domain in current_domain


def create_session_bridge(page):
    try:
        print("🌉 Creating direct session bridge (skipping App Launcher)...")

        page.goto("https://cxp.my.salesforce.com/")
        time.sleep(5)

        if "login" in page.url.lower():
            print("❌ Not logged in to main org")
            return False

        print("✅ Confirmed login to main org")
        print("⏭️ Skipping App Launcher navigation (direct cookie approach)")

        print("🚀 Navigating directly to community site...")
        page.goto("https://cxp.my.site.com/CXP/s/")
        time.sleep(8)

        if "login" not in page.url.lower():
            print("✅ Community access successful via direct navigation!")
            return True
        else:
            print("❌ Still redirecting to login, trying cookie injection...")
            return False

    except Exception as e:
        print(f"❌ Session bridge error: {e}")
        return False


def load_main_domain_cookies(page):
    main_cookies_file = os.path.join(os.path.dirname(__file__), "cookies_main.pkl")
    if not os.path.exists(main_cookies_file):
        return False

    page.goto("https://cxp.my.salesforce.com/")
    time.sleep(2)
    current_domain = "cxp.my.salesforce.com"

    with open(main_cookies_file, "rb") as f:
        cookies = pickle.load(f)

    cookies_added = 0
    for cookie in cookies:
        if is_cookie_valid_for_domain(cookie, current_domain):
            clean_cookie = {
                'name': cookie.get('name'),
                'value': cookie.get('value'),
                'path': cookie.get('path', '/'),
                'secure': cookie.get('secure', False)
            }
            if 'domain' in cookie and 'salesforce.com' in cookie['domain']:
                clean_cookie['domain'] = cookie['domain']
            try:
                page.context.add_cookies([clean_cookie])
                cookies_added += 1
            except Exception as e:
                logging.debug(f"Skipping cookie {cookie.get('name')}: {e}")
        else:
            logging.debug(f"Domain mismatch for cookie {cookie.get('name')}")

    print(f"✅ Added {cookies_added} main domain cookies")
    page.reload()
    time.sleep(3)
    return "login" not in page.url.lower()


def load_community_cookies(page):
    second_cookies_file = os.path.join(os.path.dirname(__file__), "cookies_second.pkl")
    if not os.path.exists(second_cookies_file):
        return False

    page.goto("https://cxp.my.site.com/")
    time.sleep(2)
    current_domain = "cxp.my.site.com"

    with open(second_cookies_file, "rb") as f:
        cookies = pickle.load(f)

    cookies_added = 0
    for cookie in cookies:
        if is_cookie_valid_for_domain(cookie, current_domain):
            clean_cookie = {
                'name': cookie.get('name'),
                'value': cookie.get('value'),
                'path': cookie.get('path', '/'),
                'secure': cookie.get('secure', False)
            }
            if 'domain' in cookie and 'my.site.com' in cookie['domain']:
                clean_cookie['domain'] = cookie['domain']
            try:
                page.context.add_cookies([clean_cookie])
                cookies_added += 1
            except Exception as e:
                logging.debug(f"Skipping community cookie {cookie.get('name')}: {e}")

    print(f"✅ Added {cookies_added} community cookies")

    page.goto("https://cxp.my.site.com/CXP/s/")
    time.sleep(5)
    return "login" not in page.url.lower()



def close_extra_tabs(page):
    """
    Browser context mein pehle tab ko chhodkar baaki sabhi tabs ko band kar deta hai.
    """

    all_pages = page.context.pages
    
    if len(all_pages) > 1:
        print(f"🧹 Found {len(all_pages)} tabs open. Closing extras...")
        
        
        for extra_page in all_pages[1:]:
            try:
                extra_page.close()
            except Exception as e:
                print(f" Note: Could not close an extra tab, it might have already closed itself.")
        
        page.wait_for_timeout(1000)
        print(f" All extra tabs closed. Remaining tabs: {len(page.context.pages)}")


def load_cookies(page):
    login_successful = False  # Default status

    if load_community_cookies(page):
        print(" Community cookie login successful")
        login_successful = True
    else:
        print(" Community cookies failed; doing one-time fresh login...")
        try:
            from login_site import login_with_fallback
            if login_with_fallback(page):
                login_successful = True
                print("💾 Saving fresh cookies for next run...")
                save_cookies_per_domain(page)
            else:
                print("Fresh login failed")
                login_successful = False
        except Exception as e:
            print(f" Fresh login exception: {e}")
            login_successful = False
            
    close_extra_tabs(page)
  
    if login_successful and "login" not in page.url.lower():
        print("✅ Final login state confirmed after tab cleanup.")
        return True
    else:
        print(" Final login state is unsuccessful.")
        return False