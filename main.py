# حقوق رضا - كامل (كابتشا + socket.io) - نسخة مصححة بدون خطأ global
import sys
import subprocess
import importlib
import threading
import random
import string
import time
import re
from concurrent.futures import ThreadPoolExecutor, as_completed

# ------------------ تأكد الحزم ------------------
def ensure(pkg):
    try:
        return importlib.import_module(pkg)
    except ImportError:
        print(f"تنصيب {pkg} ...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", pkg])
        return importlib.import_module(pkg)

requests = ensure("requests")
socketio = ensure("socketio")  # python-socketio client

# ------------------ إعدادات ------------------
BASE = "https://sinsin900.pythonanywhere.com"
REGISTER_URL = f"{BASE}/register"
LOGIN_URL    = f"{BASE}/login"
SESS_FILE = "sessions.txt"   # يخزن username:password:session
FILE_LOCK = threading.Lock()

HEADERS_FORM = {
    "User-Agent": "Mozilla/5.0",
    "Content-Type": "application/x-www-form-urlencoded"
}

SOCKET_IO_URL = BASE  # عادة نفس الدومين
SOCKET_CONNECT_TIMEOUT = 10
PER_ACCOUNT_DELAY = 0.0   # تأخير بسيط بين رسائل نفس الحساب (ثواني)
DEFAULT_MAX_SEND_WORKERS = 50  # default workers عند الإرسال
DEFAULT_CREATE_WORKERS = 20

# ------------------ مساعدة الطباعة الآمنة ------------------
def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except Exception:
        safe_args = []
        for a in args:
            try:
                safe_args.append(str(a))
            except:
                safe_args.append(repr(a))
        print(*safe_args)

# ------------------ اسم مستخدم عشوائي ------------------
def rand_username():
    suffix = ''.join(random.choices(string.ascii_lowercase + string.digits, k=6))
    return f"رضا_{suffix}"

# ------------------ كابتشا (حل سؤال حسابي داخل HTML) ------------------
def arabic_digits_to_int(s):
    trans = str.maketrans('٠١٢٣٤٥٦٧٨٩', '0123456789')
    return int(s.translate(trans))

def compute(a, op, b):
    op = op.strip()
    if op == '+': return a + b
    if op == '-': return a - b
    if op in ('*','x','X','×'): return a * b
    if op in ('/','÷'): return a // b if b != 0 else 0
    return a + b

def parse_and_solve_captcha(html_text):
    # بحث عن أرقام لاتينية أولاً
    m = re.search(r'([0-9]+)\s*([\+\-\×xX\*\/÷])\s*([0-9]+)', html_text)
    if m:
        a = int(m.group(1)); op = m.group(2); b = int(m.group(3))
        return str(compute(a, op, b))
    # بحث عن أرقام عربية
    m2 = re.search(r'([٠١٢٣٤٥٦٧٨٩]+)\s*([\+\-\×xX\*\/÷])\s*([٠١٢٣٤٥٦٧٨٩]+)', html_text)
    if m2:
        a = arabic_digits_to_int(m2.group(1)); op = m2.group(2); b = arabic_digits_to_int(m2.group(3))
        return str(compute(a, op, b))
    return None

def fetch_captcha_answer(session, url):
    try:
        r = session.get(url, headers={"User-Agent": HEADERS_FORM["User-Agent"]}, timeout=8)
        if r.status_code != 200:
            return None
        return parse_and_solve_captcha(r.text)
    except Exception:
        return None

# ------------------ إنشاء حساب واحد ------------------
def create_account_worker(retries=3):
    username = rand_username()
    password = username  # الباسورد = الاسم
    data = {"username": username, "password": password}
    attempt = 0
    while attempt < retries:
        attempt += 1
        try:
            s = requests.Session()
            # حل الكابتشا من صفحة التسجيل لو موجودة
            cap = fetch_captcha_answer(s, REGISTER_URL)
            post_data = data.copy()
            if cap is not None:
                post_data["captcha_answer"] = cap
            # إرسال تسجيل
            s.post(REGISTER_URL, data=post_data, headers=HEADERS_FORM, timeout=8)
            # حل الكابتشا للدخول لو موجودة
            cap2 = fetch_captcha_answer(s, LOGIN_URL)
            login_data = data.copy()
            if cap2 is not None:
                login_data["captcha_answer"] = cap2
            r = s.post(LOGIN_URL, data=login_data, headers=HEADERS_FORM, timeout=8)
            # أخذ اسم الكوكي الذي يحمل الجلسة (يدعم session/sessionid/sid)
            session_cookie = None
            for k, v in s.cookies.items():
                if k.lower() in ("session", "sessionid", "sid"):
                    session_cookie = v
                    break
            if session_cookie:
                with FILE_LOCK:
                    with open(SESS_FILE, "a", encoding="utf-8") as f:
                        f.write(f"{username}:{password}:{session_cookie}\n")
                safe_print(f"✔ تم الإنشاء والحفظ: {username}")
                return True
            else:
                safe_print(f"⚠ محاولة {attempt}: فشل أخذ session لـ {username}")
        except Exception as e:
            safe_print(f"⚠ خطأ في الاتصال (attempt {attempt}) لـ {username}: {e}")
        time.sleep(0.5 * attempt)
    safe_print(f"❌ فشل نهائي بإنشاء {username}")
    return False

def create_many(count, workers=DEFAULT_CREATE_WORKERS):
    safe_print(f"بدء إنشاء {count} حساب ... (workers={workers})")
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futures = [ex.submit(create_account_worker) for _ in range(count)]
        for fut in as_completed(futures):
            pass
    safe_print("✔ انتهت عملية الإنشاء")

# ------------------ قراءة السيشنات ------------------
def load_sessions():
    out = []
    try:
        with open(SESS_FILE, "r", encoding="utf-8") as f:
            for ln in f:
                ln = ln.strip()
                if not ln:
                    continue
                parts = ln.split(":", 2)
                if len(parts) == 3:
                    out.append(parts[2])
                elif len(parts) == 1:
                    out.append(parts[0])
                else:
                    out.append(parts[-1])
    except FileNotFoundError:
        safe_print("❌ sessions.txt غير موجود. أنشئ حسابات أولاً.")
    return out

# ------------------ socket.io worker ------------------
def socket_worker(session_cookie, message, count, connect_timeout=SOCKET_CONNECT_TIMEOUT):
    sio = socketio.Client(logger=False, reconnection=True, reconnection_attempts=3, engineio_logger=False)

    @sio.on("connect")
    def on_connect():
        safe_print(f"[{session_cookie[:6]}] connected")

    @sio.on("disconnect")
    def on_disconnect():
        safe_print(f"[{session_cookie[:6]}] disconnected")

    @sio.on("connect_error")
    def on_connect_error(err):
        safe_print(f"[{session_cookie[:6]}] connect_error: {err}")

    @sio.on("cooldown_error")
    def on_cooldown(data):
        t = None
        if isinstance(data, dict):
            t = data.get("time")
        else:
            t = data
        safe_print(f"[{session_cookie[:6]}] cooldown: wait {t}s")

    headers = {"Cookie": f"session={session_cookie}", "User-Agent": "Mozilla/5.0"}

    try:
        sio.connect(SOCKET_IO_URL, headers=headers, transports=['websocket'], wait=True, wait_timeout=connect_timeout)
    except Exception as e:
        safe_print(f"[{session_cookie[:6]}] failed to connect socket: {e}")
        try:
            sio.disconnect()
        except:
            pass
        return

    time.sleep(0.2)  # وقت بسيط بعد الاتصال

    sent = 0
    for i in range(count):
        try:
            payload = {"message": message, "reply_to_id": None, "reply_text": None}
            sio.emit("send_message", payload)
            sent += 1
            safe_print(f"[{session_cookie[:6]}] ✔ sent {i+1}")
        except Exception as e:
            safe_print(f"[{session_cookie[:6]}] ❌ emit error: {e}")
            break
        if PER_ACCOUNT_DELAY:
            time.sleep(PER_ACCOUNT_DELAY)

    time.sleep(0.3)
    try:
        sio.disconnect()
    except:
        pass
    safe_print(f"[{session_cookie[:6]}] finished, sent={sent}")

# ------------------ إرسال من الكل ------------------
def send_all(message, per_account, max_workers=DEFAULT_MAX_SEND_WORKERS, sample=None):
    sessions = load_sessions()
    if not sessions:
        return
    if sample and isinstance(sample, int):
        sessions = sessions[:sample]
    safe_print(f"بدء الإرسال من {len(sessions)} حساب، {per_account} رسالة لكل حساب (workers={max_workers})")
    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        futures = [ex.submit(socket_worker, sess, message, per_account) for sess in sessions]
        for fut in as_completed(futures):
            pass
    safe_print("✔ انتهت عملية الإرسال")

# ------------------ الواجهة ------------------
def main():
    safe_print("=== حقوق رضا - كامل (كابتشا + socket.io) ===")
    safe_print("1 - إنشاء حسابات")
    safe_print("2 - إرسال رسائل")
    choice = input("اختر رقم: ").strip()
    if choice == "1":
        try:
            n = int(input("كم حساب تريد؟ ").strip())
        except:
            safe_print("ادخل رقم صحيح.")
            return
        workers = input(f"عدد العمال المتوازيين (افتراضي {DEFAULT_CREATE_WORKERS}): ").strip()
        try:
            workers = int(workers) if workers else DEFAULT_CREATE_WORKERS
        except:
            workers = DEFAULT_CREATE_WORKERS
        create_many(n, workers=workers)
    elif choice == "2":
        msg = input("اكتب الرسالة: ").strip()
        try:
            cnt = int(input("عدد الرسائل لكل حساب: ").strip())
        except:
            safe_print("ادخل رقم صحيح للعدد.")
            return
        sample = input("تجربة على أول N سيشن؟ اكتب N أو انتر للكل: ").strip()
        sample_n = int(sample) if sample.isdigit() else None
        workers = input(f"عدد العمال المتوازيين للإرسال (افتراضي {DEFAULT_MAX_SEND_WORKERS}): ").strip()
        try:
            workers = int(workers) if workers else DEFAULT_MAX_SEND_WORKERS
        except:
            workers = DEFAULT_MAX_SEND_WORKERS
        send_all(msg, cnt, max_workers=workers, sample=sample_n)
    else:
        safe_print("خيار غير صالح.")

if __name__ == "__main__":
    main()
