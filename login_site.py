



    



        



    


import logging
import time
from playwright.sync_api import Page

selenium_url = "https://cxp.my.salesforce.com/"


CREDENTIALS = [
    {
        "username" :  "callcenter.sa@ariantechsolutions.com",
        "password" : "Ariantech@1234"
    },
    {
        "username" :  "callcenter.sa1@ariantechsolutions.com",
        "password" :"liveProd@0007"
    }
]



def login_to_website(page: Page, username: str, password: str) -> bool:
    """
    Login to Salesforce using Playwright
    :param page: Playwright Page object
    :return: True if login successful, else False
    """
    try:
        page.goto(selenium_url, wait_until="load")
    

        page.wait_for_selector("#username", timeout=15000)
        page.fill("#username", username)

        page.wait_for_selector("#password", timeout=15000)
        page.fill("#password", password)

        page.click("#Login")
        time.sleep(3)
        
        page.wait_for_selector("//button[@title='App Launcher']", timeout=20000)
        page.click("//button[@title='App Launcher']")


        page.wait_for_selector("//p[text()='CXP Lightning']", timeout=20000)
        page.click("//p[text()='CXP Lightning']")

        if "login" not in page.url.lower():
            logging.info("✅ Login successful")
            return True
        else:
            logging.error("❌ Login unsuccessful")
            return False

    except Exception as e:
        logging.error(f"Login failed: {e}", exc_info=True)
        return False
    

def login_with_fallback(page: Page) -> str:
    for cred in CREDENTIALS:
        logging.info(f"Trying login with {cred['username']}")

        success = login_to_website(
            page,
            cred["username"],
            cred["password"]
        )

        if success:
            return cred["username"]

        time.sleep(2)

    raise Exception(" All login attempts failed")