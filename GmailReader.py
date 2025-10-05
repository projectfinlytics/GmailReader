from __future__ import print_function
import os
import base64
from datetime import datetime, timedelta
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

# ----------------------- Configuration -----------------------
SCOPES = ['https://www.googleapis.com/auth/gmail.readonly']
ATTACHMENTS_DIR = "attachments"
os.makedirs(ATTACHMENTS_DIR, exist_ok=True)
KEYWORD = "credit card statement"
DAYS_BACK = 45
# -------------------------------------------------------------

def authenticate_gmail():
    creds = None
    if os.path.exists('token.json'):
        creds = Credentials.from_authorized_user_file('token.json', SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file('credentials.json', SCOPES)
            creds = flow.run_local_server(port=0)
        with open('token.json', 'w') as token:
            token.write(creds.to_json())
    return build('gmail', 'v1', credentials=creds)

def save_attachment(message_id, part, service):
    filename = part.get("filename")
    if not filename or not filename.lower().endswith(".pdf"):
        return  # Only save PDFs
    attachment_id = part['body'].get('attachmentId')
    if attachment_id:
        attachment = service.users().messages().attachments().get(
            userId='me', messageId=message_id, id=attachment_id
        ).execute()
        data = base64.urlsafe_b64decode(attachment['data'].encode('UTF-8'))
        filepath = os.path.join(ATTACHMENTS_DIR, filename)
        with open(filepath, 'wb') as f:
            f.write(data)
        print(f"Saved PDF attachment: {filepath}")

def extract_attachments(parts, message_id, service):
    """Recursively extract all attachments in a message"""
    attachments = []
    for part in parts:
        if part.get('filename') and part['filename'].lower().endswith(".pdf"):
            attachments.append(part)
        if part.get('parts'):
            attachments.extend(extract_attachments(part['parts'], message_id, service))
    return attachments

def process_message(msg, service):
    msg_data = service.users().messages().get(userId='me', id=msg['id']).execute()
    
    headers = msg_data['payload'].get('headers', [])
    subject = sender = None
    date_str = None
    for h in headers:
        if h['name'] == 'Subject':
            subject = h['value']
        if h['name'] == 'From':
            sender = h['value']
        if h['name'] == 'Date':
            date_str = h['value']

    snippet = msg_data.get('snippet')
    print(f"From: {sender}\nSubject: {subject}\nDate: {date_str}\nSnippet: {snippet}\n{'-'*50}")

    parts = msg_data['payload'].get('parts', [])
    attachments = extract_attachments(parts, msg['id'], service)
    for part in attachments:
        save_attachment(msg['id'], part, service)

def main():
    service = authenticate_gmail()

    # Calculate date 45 days ago in YYYY/MM/DD format
    date_45_days_ago = (datetime.now() - timedelta(days=DAYS_BACK)).strftime('%Y/%m/%d')
    search_query = f"subject:'{KEYWORD}' has:attachment after:{date_45_days_ago}"

    try:
        response = service.users().messages().list(
            userId='me', maxResults=50, q=search_query
        ).execute()
        messages = response.get('messages', [])

        if not messages:
            print("No relevant emails found in the last 45 days.")
            return

        print(f"Processing {len(messages)} emails...\n")
        for msg in messages:
            process_message(msg, service)

    except HttpError as error:
        print(f'An error occurred: {error}')

if __name__ == '__main__':
    main()