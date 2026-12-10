from flask import Flask, request, jsonify
import sqlite3
import time
import os
import random

app = Flask(__name__)
DB_NAME = 'love_app.db'

UPLOAD_FOLDER = 'static/uploads'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

def get_db():
    conn = sqlite3.connect(DB_NAME, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with get_db() as conn:
        c = conn.cursor()
        # تغییر جدول: user_id حالا همان شماره موبایل است
        c.execute('''CREATE TABLE IF NOT EXISTS users 
                     (user_id TEXT PRIMARY KEY, name TEXT, coins INTEGER, diamonds INTEGER, profile_pic TEXT, status INTEGER DEFAULT 0, created_at REAL)''')
        # جدول کدهای تایید (OTP)
        c.execute('''CREATE TABLE IF NOT EXISTS otps 
                     (phone TEXT PRIMARY KEY, code TEXT, expiry REAL)''')
        c.execute('''CREATE TABLE IF NOT EXISTS messages 
                     (id INTEGER PRIMARY KEY AUTOINCREMENT, sender_id TEXT, receiver_id TEXT, text TEXT, created_at REAL)''')
        c.execute('''CREATE TABLE IF NOT EXISTS gifts 
                     (gift_id INTEGER PRIMARY KEY, name TEXT, coin_cost INTEGER, diamond_value INTEGER)''')
        
        gifts = [(1, 'قلب ❤️', 10, 1), (2, 'گل رز 🌹', 50, 5), (3, 'خرس عروسکی 🧸', 200, 20), (4, 'تاج 👑', 1000, 100), (5, 'ماشین اسپرت 🏎️', 5000, 500)]
        for g in gifts:
            c.execute("INSERT OR IGNORE INTO gifts (gift_id, name, coin_cost, diamond_value) VALUES (?, ?, ?, ?)", g)
        conn.commit()

init_db()

# ۱. درخواست کد تایید (OTP)
@app.route('/api/send_otp', methods=['POST'])
def send_otp():
    data = request.json
    phone = data.get('phone')
    if not phone: return jsonify({"status": "error", "message": "شماره موبایل وارد نشده"}), 400
    
    # ساخت کد ۴ رقمی
    code = str(random.randint(1000, 9999))
    expiry = time.time() + 120 # ۲ دقیقه اعتبار
    
    with get_db() as conn:
        c = conn.cursor()
        c.execute("INSERT OR REPLACE INTO otps (phone, code, expiry) VALUES (?, ?, ?)", (phone, code, expiry))
        conn.commit()
    
    # در دنیای واقعی، اینجا کد به سرویس پیامک فرستاده می‌شود.
    # فعلا برای تست، کد را در پاسخ برمی‌گردانیم تا در مرورگر ببینید.
    print(f"🔴 کد تایید برای {phone} : {code}")
    return jsonify({"status": "success", "message": "کد تایید ارسال شد.", "debug_code": code})

# ۲. تایید کد و ورود/ثبت‌نام
@app.route('/api/verify_otp', methods=['POST'])
def verify_otp():
    data = request.json
    phone = data.get('phone')
    code = data.get('code')
    
    with get_db() as conn:
        c = conn.cursor()
        c.execute("SELECT code, expiry FROM otps WHERE phone=?", (phone,))
        otp = c.fetchone()
        
        if not otp or otp['code'] != code:
            return jsonify({"status": "error", "message": "کد وارد شده اشتباه است!"}), 400
        if time.time() > otp['expiry']:
            return jsonify({"status": "error", "message": "کد منقضی شده است!"}), 400
        
        # اگر کد درست بود، چک کن کاربر قبلا ثبت‌نام کرده یا نه
        c.execute("SELECT * FROM users WHERE user_id=?", (phone,))
        user = c.fetchone()
        
        if not user:
            # ثبت‌نام جدید
            c.execute("INSERT INTO users (user_id, name, coins, diamonds, profile_pic, status, created_at) VALUES (?, ?, 200, 0, '', 0, ?)", (phone, f'کاربر {phone[-4:]}', time.time()))
            conn.commit()
            c.execute("SELECT * FROM users WHERE user_id=?", (phone,))
            user = c.fetchone()
            
        c.execute("DELETE FROM otps WHERE phone=?", (phone,)) # پاک کردن کد بعد از استفاده
        conn.commit()
        
    return jsonify({"status": "success", "user": dict(user)})

@app.route('/api/login_check/<phone>', methods=['GET'])
def login_check(phone):
    with get_db() as conn:
        c = conn.cursor()
        c.execute("SELECT * FROM users WHERE user_id=?", (phone,))
        user = c.fetchone()
        if user:
            if user['status'] == 1: return jsonify({"status": "banned"}), 403
            return jsonify({"status": "success", "user": dict(user)})
    return jsonify({"status": "not_found"}), 404

@app.route('/api/upload_pic', methods=['POST'])
def upload_pic():
    user_id = request.form.get('user_id')
    if 'file' not in request.files: return jsonify({"status": "error"}), 400
    file = request.files['file']
    if file:
        filename = f"user_{user_id}_{int(time.time())}.jpg"
        file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
        pic_url = f"/static/uploads/{filename}"
        with get_db() as conn:
            c = conn.cursor()
            c.execute("UPDATE users SET profile_pic = ? WHERE user_id = ?", (pic_url, user_id))
            conn.commit()
        return jsonify({"status": "success", "pic_url": pic_url})

@app.route('/api/messages/<user1>/<user2>', methods=['GET'])
def get_messages(user1, user2):
    with get_db() as conn:
        c = conn.cursor()
        c.execute('''SELECT sender_id, text FROM messages WHERE (sender_id=? AND receiver_id=?) OR (sender_id=? AND receiver_id=?) ORDER BY created_at ASC''', (user1, user2, user2, user1))
        msgs = [dict(m) for m in c.fetchall()]
    return jsonify(msgs)

@app.route('/api/send_message', methods=['POST'])
def send_message():
    data = request.json
    sender_id, receiver_id, text = data.get('sender_id'), data.get('receiver_id'), data.get('text')
    with get_db() as conn:
        c = conn.cursor()
        c.execute("SELECT coins, status FROM users WHERE user_id=?", (sender_id,))
        user = c.fetchone()
        if not user or user['status'] == 1: return jsonify({"status": "error", "message": "حساب شما مسدود است."}), 400
        if user['coins'] < 10: return jsonify({"status": "error", "message": "موجودی کافی نیست!"}), 400
        c.execute("UPDATE users SET coins = coins - 10 WHERE user_id=?", (sender_id,))
        c.execute("INSERT INTO messages (sender_id, receiver_id, text, created_at) VALUES (?, ?, ?, ?)", (sender_id, receiver_id, text, time.time()))
        conn.commit()
    return jsonify({"status": "success"})

@app.route('/api/send_gift', methods=['POST'])
def send_gift():
    data = request.json
    sender_id, receiver_id, gift_id = data.get('sender_id'), data.get('receiver_id'), data.get('gift_id')
    with get_db() as conn:
        c = conn.cursor()
        c.execute("SELECT * FROM gifts WHERE gift_id=?", (gift_id,))
        gift = c.fetchone()
        c.execute("SELECT coins FROM users WHERE user_id=?", (sender_id,))
        user = c.fetchone()
        if not user or user['coins'] < gift['coin_cost']: return jsonify({"status": "error", "message": "سکه کافی نیست!"}), 400
        c.execute("UPDATE users SET coins = coins - ? WHERE user_id=?", (gift['coin_cost'], sender_id))
        c.execute("UPDATE users SET diamonds = diamonds + ? WHERE user_id=?", (gift['diamond_value'], receiver_id))
        conn.commit()
    return jsonify({"status": "success", "message": f"هدیه {gift['name']} ارسال شد!"})

@app.route('/api/buy_coins', methods=['POST'])
def buy_coins():
    data = request.json
    with get_db() as conn:
        c = conn.cursor()
        c.execute("UPDATE users SET coins = coins + ? WHERE user_id=?", (data.get('amount', 1000), data.get('user_id')))
        conn.commit()
    return jsonify({"status": "success"})

@app.route('/admin_action', methods=['POST'])
def admin_action():
    password = request.form.get('pass')
    if password != "123456": return "دسترسی غیرمجاز!"
    user_id = request.form.get('user_id')
    action = request.form.get('action')
    amount = int(request.form.get('amount', 0))
    with get_db() as conn:
        c = conn.cursor()
        if action == 'add_coins': c.execute("UPDATE users SET coins = coins + ? WHERE user_id = ?", (amount, user_id))
        elif action == 'add_diamonds': c.execute("UPDATE users SET diamonds = diamonds + ? WHERE user_id = ?", (amount, user_id))
        elif action == 'ban': c.execute("UPDATE users SET status = 1 - status WHERE user_id = ?", (user_id,))
        conn.commit()
    return f"<script>alert('انجام شد!'); window.location.href='/admin?pass={password}';</script>"

@app.route('/admin')
def admin_panel():
    password = request.args.get('pass')
    if password != "123456": return "دسترسی غیرمجاز!"
    with get_db() as conn:
        c = conn.cursor()
        c.execute("SELECT user_id, name, coins, diamonds, profile_pic, status FROM users")
        users = c.fetchall()
    html = f"""<html><head><meta charset='UTF-8'><title>پنل مدیریت</title>
    <style>body {{ font-family: Tahoma; padding: 20px; background: #f4f4f9; }} table {{ width: 100%; border-collapse: collapse; background: white; }} th, td {{ border: 1px solid #ddd; padding: 10px; text-align: center; }} th {{ background-color: #d63384; color: white; }} .form-box {{ background: white; padding: 20px; border-radius: 10px; margin-bottom: 20px; }} input, select, button {{ padding: 10px; margin: 5px; }} button {{ background: #d63384; color: white; border: none; cursor: pointer; }} .banned {{ color: red; }} .active {{ color: green; }}</style></head><body>
    <h2>👑 پنل مدیریت Love is Life</h2>
    <div class='form-box'><form action='/admin_action?pass={password}' method='POST'>
    <input type='hidden' name='pass' value='{password}'>
    <input type='text' name='user_id' placeholder='شماره کاربر' required>
    <select name='action'><option value='add_coins'>افزودن سکه</option><option value='add_diamonds'>افزودن الماس</option><option value='ban'>مسدود/رفع</option></select>
    <input type='number' name='amount' placeholder='تعداد' value='1000'><button type='submit'>اجرا</button></form></div>
    <table><tr><th>شماره</th><th>نام</th><th>سکه</th><th>الماس</th><th>وضعیت</th><th>عکس</th></tr>"""
    for u in users:
        pic = f"<img src='{u['profile_pic']}' width='40' style='border-radius:50%;'>" if u['profile_pic'] else "بدون عکس"
        status = "<span class='banned'>مسدود 🚫</span>" if u['status'] == 1 else "<span class='active'>فعال ✅</span>"
        html += f"<tr><td>{u['user_id']}</td><td>{u['name']}</td><td>{u['coins']} 🪙</td><td>{u['diamonds']} 💎</td><td>{status}</td><td>{pic}</td></tr>"
    html += "</table></body></html>"
    return html

@app.route('/')
def index():
    with open('index.html', 'r', encoding='utf-8') as f: return f.read()

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)
