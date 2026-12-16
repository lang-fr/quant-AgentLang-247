import os
import requests

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

try:
    import autonomous_hands
except Exception as _ah_err:
    autonomous_hands = None
    print(f'[WARN] autonomous_hands belum aktif: {_ah_err}')

def send_telegram_inline_buttons(text: str, buttons: list) -> None:
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return
    try:
        requests.post(
            f'https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage',
            json={
                'chat_id': TELEGRAM_CHAT_ID,
                'text': text,
                'reply_markup': {'inline_keyboard': buttons}
            }
        )
    except Exception as e:
        print(f'[WARN] send_telegram_inline_buttons error: {e}')
