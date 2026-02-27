
import shutil
import smtplib
from email.message import EmailMessage
import os


def send_error_email(to_email, subject, body, attachment_path=None):
    msg = EmailMessage()
    msg['Subject'] = subject
    
    msg['From'] = "noreply@ariantechsolutions.com"
    msg['To'] = to_email
    msg.set_content(body)
    if attachment_path is not None and os.path.isfile(attachment_path):
        with open(attachment_path, "rb") as f:
            file_data = f.read()
            file_name = os.path.basename(attachment_path)
            msg.add_attachment(file_data, maintype="application", subtype="octet-stream", filename=file_name)
    with smtplib.SMTP('smtp.gmail.com', 587) as smtp:
        smtp.starttls()
        smtp.login('rpa.issues@ariantechsolutions.com', 'oqhg kntb eabx ezja')
        smtp.send_message(msg)


from collections import defaultdict
import json

lead_error_counter = defaultdict(int)


def move_to_error_folder(json_file, error_folder, error_msg=None):
    filename = os.path.basename(json_file)
    error_path = os.path.join(error_folder, filename)

    event_id = None
    try:
        with open(json_file, "r", encoding="utf-8") as f:
            data = json.load(f)
            event_id = data.get("event_id")
    except:
        pass

    shutil.move(json_file, error_path)
    print(f"❌ File moved to errors folder: {filename}")

    if event_id:
        lead_error_counter[event_id] += 1
        count = lead_error_counter[event_id]

        print(f"Lead {event_id} error count = {count}")


        if count == 4:
            subject = f"Lead Error Repeated (2): {event_id}"
            body = (
                f"Same event_id failed more than 2 times.\n\n"
                f"Lead ID: {event_id}\n"
                f"Error Count: {count}\n"
                f"Last File: {filename}\n\n"
                f"Error: {error_msg or 'Unknown error'}"
            )

            try:
                send_error_email(
                    "rpa.issues@ariantechsolutions.com",
                    subject,
                    body,
                    attachment_path=error_path
                )
                print("📧 Email sent for repeated lead error")
            except Exception as ex:
                print(f"⚠️ Email failed: {ex}")