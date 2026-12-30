import streamlit as st
import pandas as pd
import calendar
import hashlib
import hmac
import io
import os
import uuid
import time
from datetime import date, datetime, timedelta

# =========================================================
# SMART DEPOSIT - Chu Thiện Phát
# =========================================================

st.set_page_config(
    page_title="SMART DEPOSIT | Tinh tien tiet kiem",
    page_icon="🏦",
    layout="wide",
    initial_sidebar_state="expanded"
)

APP_NAME = "SMART DEPOSIT | TINH TIEN TIET KIEM"
BRAND_NAME = "SMART DEPOSIT"
PROJECT_NAME = "Tinh tien tiet kiem Project"
DEVELOPER = "Chu Thiện Phát"
VERSION = "8.0"
GEMINI_MODEL = "gemini-3.8-flash"
# Tự nhận diện tên logo cũ và mới trong thư mục ứng dụng
LOGO_CANDIDATES = ["logo_smart_deposit.png", "smart_deposit.png"]
LOGO_FILE = next((name for name in LOGO_CANDIDATES if os.path.isfile(name)), None)
POSTER_FILE = "smart_deposit_banner.png"

# Admin password is read only from Streamlit Secrets; never hard-code it here.
def verify_admin_password(entered_password):
    configured = get_secret("ADMIN_PASSWORD")
    if not configured:
        return False, "Chưa cấu hình ADMIN_PASSWORD trong Streamlit Secrets."
    return hmac.compare_digest(entered_password.encode("utf-8"), configured.encode("utf-8")), None

DEFAULT_RATES = {
    "Không kỳ hạn": 0.2,
    "1 tháng": 3.0,
    "2 tháng": 3.2,
    "3 tháng": 3.5,
    "6 tháng": 4.5,
    "9 tháng": 4.6,
    "12 tháng": 5.0,
    "15 tháng": 5.1,
    "18 tháng": 5.2,
    "24 tháng": 5.3,
    "36 tháng": 5.4,
}


# ---------------------- Supabase configuration ----------------------
def get_secret(name, default=""):
    try:
        return str(st.secrets.get(name, default)).strip()
    except Exception:
        return str(default).strip()


@st.cache_resource(show_spinner=False)
def get_supabase_client(url, key):
    from supabase import create_client
    return create_client(url, key)


def connect_supabase():
    """
    Streamlit chạy ở backend nên phải dùng Supabase Secret key hoặc
    legacy service_role key. Publishable key không vượt qua RLS.
    """
    url = get_secret("SUPABASE_URL")
    key = (
        get_secret("SUPABASE_SECRET_KEY")
        or get_secret("SUPABASE_SERVICE_ROLE_KEY")
        or get_secret("SUPABASE_KEY")
    )

    if not url:
        return None, "Thiếu SUPABASE_URL trong Streamlit Cloud → Settings → Secrets."

    if not key:
        return None, (
            "Thiếu SUPABASE_SECRET_KEY. Hãy tạo Secret key trong "
            "Supabase → Project Settings → API Keys và thêm vào Streamlit Secrets."
        )

    if key.startswith("sb_publishable_"):
        return None, (
            "Bạn đang dùng Publishable Key (sb_publishable_). Key này không có "
            "quyền backend để đọc/ghi các bảng đang bật RLS. Hãy dùng Secret key "
            "(sb_secret_) hoặc legacy service_role key. Không chia sẻ key bí mật."
        )

    if not (url.startswith("https://") and ".supabase.co" in url):
        return None, "SUPABASE_URL không đúng định dạng URL dự án Supabase."

    try:
        client = get_supabase_client(url.rstrip("/"), key)
        # Bảng này được tạo trong bộ SQL SMART DEPOSIT; truy vấn kiểm tra quyền/API.
        client.table("interest_rates").select("id").limit(1).execute()
        return client, None
    except Exception as exc:
        detail = str(exc).replace(key, "[KEY ĐÃ ẨN]")[:700]
        return None, (
            f"Không truy cập được bảng public.interest_rates "
            f"({type(exc).__name__}). Chi tiết: {detail}. "
            "Kiểm tra đã chạy đủ 3 phần SQL, đúng Project URL và Secret/service_role key."
        )


def db_log(client, action, entity_type, entity_id=None, details=None, actor="SMART DEPOSIT"):
    try:
        client.table("audit_logs").insert({
            "actor": actor,
            "action": action,
            "entity_type": entity_type,
            "entity_id": str(entity_id) if entity_id is not None else None,
            "details": details or {}
        }).execute()
    except Exception:
        # Audit log không được làm hỏng giao dịch chính.
        pass


def load_rates_from_db(client):
    rows = (
        client.table("interest_rates")
        .select("term_months,term_label,annual_rate,effective_from,is_active")
        .eq("is_active", True)
        .order("effective_from", desc=True)
        .execute().data or []
    )
    result = {}
    for row in rows:
        label = row.get("term_label")
        if label and label not in result:
            result[label] = float(row.get("annual_rate") or 0)
    return result or DEFAULT_RATES.copy()


def deposit_row_to_history(row):
    return {
        "Mã giao dịch": row.get("deposit_code", ""),
        "Khách hàng": row.get("customer_name_snapshot", ""),
        "CCCD/Mã KH": row.get("customer_code_snapshot") or "",
        "Số điện thoại": row.get("phone_snapshot") or "",
        "Tiền gửi": float(row.get("principal") or 0),
        "Kỳ hạn": row.get("term_label", ""),
        "Lãi suất": float(row.get("annual_rate") or 0),
        "Ngày gửi": str(row.get("start_date", "")),
        "Ngày đáo hạn": str(row.get("maturity_date", "")),
        "Số ngày": 0,
        "Phương thức trả lãi": row.get("interest_payment_method", ""),
        "Phương thức đáo hạn": row.get("maturity_instruction", ""),
        "Thuế suất": float(row.get("tax_rate") or 0),
        "Tiền lãi": float(row.get("expected_interest_gross") or 0),
        "Thuế": float(row.get("expected_tax") or 0),
        "Lãi thực nhận": float(row.get("expected_interest_net") or 0),
        "Tiền nhận khi đáo hạn": float(row.get("expected_maturity_amount") or 0),
        "Tổng dòng tiền nhận": float(row.get("principal") or 0) + float(row.get("expected_interest_net") or 0),
        "_db_id": row.get("id")
    }


def load_deposits_from_db(client, limit=1000):
    rows = (
        client.table("deposits")
        .select("*")
        .order("created_at", desc=True)
        .limit(limit)
        .execute().data or []
    )
    return [deposit_row_to_history(row) for row in rows]


def save_deposit_to_db(client, result, schedule, customer_code="", phone="", actor="SMART DEPOSIT"):
    # Chỉ lưu mã khách hàng nội bộ; không nhập/lưu CCCD hoặc dữ liệu định danh nhạy cảm.
    customer_code = (customer_code or "").strip() or None
    phone = (phone or "").strip() or None
    customer_name = (result.get("Khách hàng") or "Khách hàng").strip()

    customer_query = client.table("customers").select("id").limit(1)
    if customer_code:
        found = client.table("customers").select("id").eq("customer_code", customer_code).limit(1).execute().data or []
    else:
        found = []

    customer_payload = {
        "full_name": customer_name,
        "phone": phone,
        "customer_code": customer_code
    }
    if found:
        customer_id = found[0]["id"]
        client.table("customers").update(customer_payload).eq("id", customer_id).execute()
    else:
        created = client.table("customers").insert(customer_payload).execute().data or []
        if not created:
            raise RuntimeError("Không tạo được hồ sơ khách hàng trong Supabase.")
        customer_id = created[0]["id"]

    term = result["Kỳ hạn"]
    months = term_months(term)
    deposit_payload = {
        "deposit_code": result["Mã giao dịch"],
        "customer_id": customer_id,
        "customer_name_snapshot": customer_name,
        "customer_code_snapshot": customer_code,
        "phone_snapshot": phone,
        "principal": float(result["Tiền gửi"]),
        "currency": "VND",
        "term_months": months,
        "term_label": term,
        "annual_rate": float(result["Lãi suất"]),
        "start_date": date.fromisoformat(datetime.strptime(result["Ngày gửi"], "%d/%m/%Y").date().isoformat()).isoformat(),
        "maturity_date": datetime.strptime(result["Ngày đáo hạn"], "%d/%m/%Y").date().isoformat(),
        "interest_payment_method": result["Phương thức trả lãi"],
        "maturity_instruction": result["Phương thức đáo hạn"],
        "tax_rate": float(result.get("Thuế suất", 0)),
        "expected_interest_gross": float(result["Tiền lãi"]),
        "expected_tax": float(result["Thuế"]),
        "expected_interest_net": float(result["Lãi thực nhận"]),
        "expected_maturity_amount": float(result["Tiền nhận khi đáo hạn"]),
        "status": "active",
        "created_by": actor
    }
    inserted = client.table("deposits").insert(deposit_payload).execute().data or []
    if not inserted:
        raise RuntimeError("Supabase không trả về dữ liệu giao dịch sau khi lưu.")

    deposit_id = inserted[0]["id"]
    payment_rows = []
    for item in schedule:
        payment_day = datetime.strptime(item["Ngày trả lãi"], "%d/%m/%Y").date().isoformat()
        # Lịch hiển thị chỉ có ngày trả; suy ra kỳ theo lịch lưu trữ từ ngày gửi.
        payment_rows.append({
            "deposit_id": deposit_id,
            "period_number": int(item["Kỳ"]),
            "period_start": datetime.strptime(item["Ngày bắt đầu kỳ"], "%d/%m/%Y").date().isoformat(),
            "period_end": datetime.strptime(item["Ngày kết thúc kỳ"], "%d/%m/%Y").date().isoformat(),
            "payment_date": payment_day,
            "day_count": int(item["Số ngày"]),
            "interest_gross": float(item["Lãi trước thuế"]),
            "tax_amount": float(item["Thuế"]),
            "interest_net": float(item["Lãi thực nhận"]),
            "payment_status": "projected"
        })
    if payment_rows:
        client.table("interest_payments").insert(payment_rows).execute()

    db_log(client, "CREATE_DEPOSIT", "deposit", deposit_id, {
        "deposit_code": result["Mã giao dịch"],
        "principal": float(result["Tiền gửi"])
    }, actor=actor)
    return deposit_id


def save_rate_to_db(client, term_label, annual_rate, actor="Admin"):
    months = term_months(term_label)
    existing = (
        client.table("interest_rates")
        .select("id")
        .eq("term_months", months)
        .eq("is_active", True)
        .execute().data or []
    )
    if existing:
        client.table("interest_rates").update({
            "term_label": term_label,
            "annual_rate": float(annual_rate),
            "effective_from": date.today().isoformat(),
            "effective_to": None,
            "is_active": True,
            "created_by": actor
        }).eq("term_months", months).eq("is_active", True).execute()
    else:
        client.table("interest_rates").insert({
            "term_months": months,
            "term_label": term_label,
            "annual_rate": float(annual_rate),
            "effective_from": date.today().isoformat(),
            "is_active": True,
            "created_by": actor
        }).execute()
    db_log(client, "UPDATE_INTEREST_RATE", "interest_rate", months, {
        "term_label": term_label, "annual_rate": float(annual_rate)
    }, actor=actor)


def create_chat_conversation(client, session_id):
    rows = client.table("chat_conversations").insert({
        "session_id": session_id,
        "user_label": "SMART DEPOSIT visitor",
        "title": "Tư vấn tiền gửi tiết kiệm"
    }).execute().data or []
    return rows[0]["id"] if rows else None


def save_chat_message(client, conversation_id, role, content):
    if conversation_id:
        client.table("chat_messages").insert({
            "conversation_id": conversation_id,
            "role": role,
            "content": content,
            "model_name": GEMINI_MODEL if role == "assistant" else None
        }).execute()


# ---------------------- CSS ----------------------
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Be+Vietnam+Pro:wght@400;500;600;700;800&display=swap');
html, body, [class*="css"] {font-family:'Be Vietnam Pro',sans-serif;}
.stApp {background:#f4f7fb;}
.block-container {padding-top:1.2rem;padding-bottom:2.5rem;}
.hero {background:linear-gradient(120deg,#102c54,#1769aa);padding:24px 28px;border-radius:16px;color:white;margin-bottom:18px;}
.hero h1 {color:white;font-size:30px;font-weight:800;margin:0;}
.hero p {color:#e4efff;margin:6px 0 0 0;}
.section-title {font-size:20px;font-weight:700;color:#15365e;}
.info-box {background:#eaf3ff;border-left:4px solid #2678c8;padding:14px;border-radius:8px;margin:8px 0;}
.success-box {background:#e9f8f0;border-left:4px solid #15965b;padding:16px;border-radius:8px;margin:8px 0;}
.warning-box {background:#fff6e5;border-left:4px solid #e8a32a;padding:14px;border-radius:8px;margin:8px 0;}
div[data-testid="stMetric"] {background:white;border:1px solid #e7ebf2;padding:12px;border-radius:10px;}
footer {visibility:hidden;}
</style>
""", unsafe_allow_html=True)

# ---------------------- Helpers ----------------------
def money(value):
    return f"{value:,.0f} đ".replace(",", ".")

def fmt_date(value):
    return value.strftime("%d/%m/%Y")

def add_months(start_date, months):
    idx = start_date.month - 1 + int(months)
    year = start_date.year + idx // 12
    month = idx % 12 + 1
    day = min(start_date.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)

def term_months(term):
    if term == "Không kỳ hạn":
        return 0
    try:
        return int(str(term).split()[0])
    except (ValueError, IndexError):
        raise ValueError("Kỳ hạn phải có dạng số tháng, ví dụ: 12 tháng.")

def maturity_date(start, term):
    months = term_months(term)
    return start + timedelta(days=30) if months == 0 else add_months(start, months)

def interest_amount(principal, annual_rate, start, end):
    days = max(0, (end - start).days)
    return principal * (annual_rate / 100) * days / 365

def build_schedule(principal, rate, start, maturity, method, tax_rate):
    if method == "Đầu kỳ":
        dates = [start]
        periods = [(start, maturity)]
    else:
        interval = {"Hàng tháng": 1, "Hàng quý": 3}.get(method)
        if interval:
            dates, periods = [], []
            previous = start
            while previous < maturity:
                payment = min(add_months(previous, interval), maturity)
                dates.append(payment)
                periods.append((previous, payment))
                previous = payment
        else:
            dates = [maturity]
            periods = [(start, maturity)]

    rows = []
    for i, (period_start, period_end) in enumerate(periods, 1):
        gross = interest_amount(principal, rate, period_start, period_end)
        tax = gross * tax_rate / 100
        payment_date = start if method == "Đầu kỳ" else period_end
        rows.append({
            "Kỳ": i,
            "Ngày bắt đầu kỳ": fmt_date(period_start),
            "Ngày kết thúc kỳ": fmt_date(period_end),
            "Ngày trả lãi": fmt_date(payment_date),
            "Số ngày": (period_end - period_start).days,
            "Lãi trước thuế": round(gross, 2),
            "Thuế": round(tax, 2),
            "Lãi thực nhận": round(gross - tax, 2)
        })
    return rows

def excel_bytes(sheets):
    try:
        buff = io.BytesIO()
        with pd.ExcelWriter(buff, engine="openpyxl") as writer:
            for name, frame in sheets.items():
                frame.to_excel(writer, sheet_name=name[:31], index=False)
        buff.seek(0)
        return buff.getvalue()
    except Exception:
        return None

def show_download(frame, base_name, key):
    data = excel_bytes({"Du lieu": frame})
    if data:
        st.download_button(
            "📊 Tải Excel", data=data, file_name=f"{base_name}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            key=key
        )
    else:
        st.download_button(
            "📥 Tải CSV", data=frame.to_csv(index=False).encode("utf-8-sig"),
            file_name=f"{base_name}.csv", mime="text/csv", key=f"{key}_csv"
        )

def init_state():
    defaults = {
        "rates": DEFAULT_RATES.copy(),
        "history": [],
        "result": None,
        "schedule": [],
        "admin_authenticated": False,
        "employee_authenticated": False,
        "chat_messages": [],
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value

init_state()

supabase_client, supabase_error = connect_supabase()
if "db_loaded" not in st.session_state:
    st.session_state.db_loaded = False
if supabase_client and not st.session_state.db_loaded:
    try:
        st.session_state.rates = load_rates_from_db(supabase_client)
        # Public mode: do NOT load all customers/deposits into visitor sessions.
        # The full database history is queried only inside the authenticated Admin tab.
        st.session_state.history = []
        st.session_state.db_loaded = True
    except Exception as exc:
        supabase_error = (f"Không đọc được bảng interest_rates ({type(exc).__name__}): {str(exc)[:500]}. "
                         "Kiểm tra tên cột, Project URL và Secret key.")
elif not supabase_client:
    st.session_state.db_loaded = False

# ---------------------- Sidebar / Login ----------------------
with st.sidebar:
    if LOGO_FILE and os.path.isfile(LOGO_FILE):
        st.image(LOGO_FILE, use_container_width=True)
    else:
        st.markdown("## 🏦 SMART DEPOSIT")

    st.caption(f"Phát triển bởi **{DEVELOPER}**")
    st.divider()
    st.info("Khách hàng có thể sử dụng ứng dụng tự do, không cần đăng nhập.")
    admin_mode = st.toggle("🔐 Đăng nhập khu vực Admin", value=st.session_state.admin_authenticated)
    if not admin_mode and st.session_state.admin_authenticated:
        st.session_state.admin_authenticated = False
        st.rerun()
    role = "Khách hàng"
    if admin_mode and not st.session_state.admin_authenticated:
        with st.form("admin_login"):
            password = st.text_input("Mật khẩu Admin", type="password")
            login = st.form_submit_button("Đăng nhập Admin", use_container_width=True)
        if login:
            ok, config_error = verify_admin_password(password)
            if config_error:
                st.error(config_error)
            elif ok:
                st.session_state.admin_authenticated = True
                st.rerun()
            else:
                st.error("Mật khẩu không chính xác.")
    if st.session_state.admin_authenticated:
        role = "Quản trị viên"
        st.success("🟢 Admin đã đăng nhập")
        if st.button("🚪 Đăng xuất Admin", use_container_width=True):
            st.session_state.admin_authenticated = False
            st.rerun()

    st.divider()
    st.caption(f"Phiên bản {VERSION}")
    if supabase_client:
        st.success("🟢 Supabase đã kết nối")
    else:
        st.warning("🟠 Supabase chưa kết nối — dữ liệu mới chỉ lưu trong phiên")
    st.caption("Lãi suất mặc định chỉ mang tính minh họa. Khách hàng truy cập công khai; dữ liệu đã lưu chỉ Admin được xem trong ứng dụng.")

if supabase_error:
    st.warning(f"⚠️ Supabase: {supabase_error}")

# ---------------------- Header ----------------------
# Poster đặt cùng thư mục app.py; nếu chưa tải ảnh lên, ứng dụng vẫn chạy bình thường.
if os.path.isfile(POSTER_FILE):
    st.image(POSTER_FILE, use_container_width=True)
else:
    st.info(
        "Bạn có thể thêm poster bằng cách tải ảnh lên GitHub cùng cấp với app.py "
        "và đặt tên chính xác: smart_deposit_banner.png"
    )

left, right = st.columns([1, 4])
with left:
    if LOGO_FILE and os.path.isfile(LOGO_FILE):
        st.image(LOGO_FILE, use_container_width=True)
    else:
        st.markdown("# 🏦")
with right:
    st.markdown(f"""
    <div class="hero">
      <h1>{APP_NAME}</h1>
      <p>Dự án: {PROJECT_NAME}</p>
      <p>Hệ thống tính toán và quản lý tiền gửi tiết kiệm</p>
      <p>Minh bạch • Thuận tiện • Dễ sử dụng</p>
      <p>👨‍💻 Phát triển bởi: <b>{DEVELOPER}</b></p>
    </div>
    """, unsafe_allow_html=True)

tabs = st.tabs([
    "📊 Tổng quan", "🧮 Tính tiền gửi", "📈 So sánh kỳ hạn",
    "💸 Rút trước hạn", "📋 Lịch sử", "⚙️ Lãi suất", "🛡️ Admin", "🤖 Trợ lý AI"
])

# ---------------------- Tab 1: Dashboard ----------------------
with tabs[0]:
    st.markdown("### 📊 Tổng quan hoạt động")
    history = st.session_state.history
    total_principal = sum(x["Tiền gửi"] for x in history)
    total_interest = sum(x["Tiền lãi"] for x in history)
    avg_rate = sum(x["Lãi suất"] for x in history) / len(history) if history else 0
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Số giao dịch", len(history))
    c2.metric("Tổng tiền gửi", money(total_principal))
    c3.metric("Tổng lãi dự kiến", money(total_interest))
    c4.metric("Lãi suất bình quân", f"{avg_rate:.2f}%")
    st.divider()
    if history:
        df = pd.DataFrame(history)
        st.markdown("#### Biểu đồ tiền gửi theo giao dịch")
        st.bar_chart(df.set_index("Mã giao dịch")[["Tiền gửi"]])
        st.markdown("#### Giao dịch gần đây")
        st.dataframe(df.tail(10), use_container_width=True, hide_index=True)
    else:
        st.info("Chưa có giao dịch trong phiên này.")
    if supabase_client:
        st.markdown('<div class="info-box"><b>Trạng thái:</b> Lịch sử được đọc từ cơ sở dữ liệu Supabase.</div>', unsafe_allow_html=True)
    else:
        st.markdown('<div class="warning-box"><b>Lưu ý:</b> Supabase chưa kết nối; dữ liệu mới chỉ tồn tại trong phiên hiện tại.</div>', unsafe_allow_html=True)

# ---------------------- Tab 2: Deposit calculator ----------------------
with tabs[1]:
    st.markdown("### 🧮 Tính tiền gửi ngân hàng")
    form_col, result_col = st.columns([1, 1])
    with form_col:
        with st.form("deposit_form"):
            st.markdown("#### 1. Thông tin khách hàng")
            st.caption("Không nhập CCCD, mật khẩu, OTP hoặc số thẻ. Chỉ nhập mã khách hàng nội bộ nếu có.")
            customer = st.text_input("Họ và tên", placeholder="Nguyễn Văn A")
            customer_id = st.text_input("Mã khách hàng (không nhập CCCD)")
            phone = st.text_input("Số điện thoại")
            code = st.text_input("Mã giao dịch", value="SD" + datetime.now().strftime("%Y%m%d%H%M%S"))
            st.markdown("#### 2. Thông tin tiền gửi")
            principal = st.number_input("Số tiền gửi (VND)", min_value=100000, max_value=10**12, value=100000000, step=1000000)
            terms = list(st.session_state.rates.keys())
            default_idx = terms.index("12 tháng") if "12 tháng" in terms else 0
            term = st.selectbox("Kỳ hạn", terms, index=default_idx)
            rate = st.number_input("Lãi suất (%/năm)", min_value=0.0, max_value=30.0, value=float(st.session_state.rates[term]), step=0.05, format="%.2f")
            start = st.date_input("Ngày gửi", value=date.today())
            method = st.selectbox("Phương thức trả lãi", ["Cuối kỳ", "Hàng tháng", "Hàng quý", "Đầu kỳ"])
            renewal = st.selectbox("Phương thức đáo hạn", ["Tất toán khi đến hạn", "Tái tục gốc", "Tái tục cả gốc và lãi"])
            tax_rate = st.number_input("Thuế khấu trừ (% nếu áp dụng)", min_value=0.0, max_value=100.0, value=0.0, step=0.5)
            submitted = st.form_submit_button("🧮 TÍNH TOÁN", type="primary", use_container_width=True)

    if submitted:
        try:
            if not code.strip():
                raise ValueError("Vui lòng nhập mã giao dịch.")
            if start > date.today():
                raise ValueError("Ngày gửi không được ở tương lai.")
            if principal <= 0:
                raise ValueError("Số tiền gửi phải lớn hơn 0.")
            customer = customer.strip() or "Khách hàng"
            maturity = maturity_date(start, term)
            if maturity <= start:
                raise ValueError("Ngày đáo hạn không hợp lệ.")
            schedule = build_schedule(principal, rate, start, maturity, method, tax_rate)
            gross = sum(x["Lãi trước thuế"] for x in schedule)
            tax = sum(x["Thuế"] for x in schedule)
            net = gross - tax
            maturity_payment = principal + net if method == "Cuối kỳ" else principal
            result = {
                "Mã giao dịch": code.strip(), "Khách hàng": customer,
                "CCCD/Mã KH": customer_id, "Số điện thoại": phone,
                "Tiền gửi": principal, "Kỳ hạn": term, "Lãi suất": rate,
                "Ngày gửi": fmt_date(start), "Ngày đáo hạn": fmt_date(maturity),
                "Số ngày": (maturity-start).days, "Phương thức trả lãi": method,
                "Phương thức đáo hạn": renewal, "Thuế suất": tax_rate, "Tiền lãi": gross, "Thuế": tax,
                "Lãi thực nhận": net, "Tiền nhận khi đáo hạn": maturity_payment,
                "Tổng dòng tiền nhận": principal + net
            }
            st.session_state.result = result
            st.session_state.schedule = schedule
            existing = [x["Mã giao dịch"] for x in st.session_state.history]
            if result["Mã giao dịch"] not in existing:
                st.session_state.history.insert(0, result)
            else:
                st.info("Mã giao dịch này đã có trong lịch sử phiên.")
            st.success("Đã tính toán. Chỉ lưu lên hệ thống khi bạn nhấn nút Lưu bên dưới.")
            st.session_state.result = result
            st.session_state.schedule = schedule
        except Exception as exc:
            st.error(f"Không thể tính toán: {exc}")

    with result_col:
        st.markdown("#### 📑 Kết quả")
        result = st.session_state.result
        if result:
            st.metric("Tiền gốc", money(result["Tiền gửi"]))
            st.metric("Lãi trước thuế", money(result["Tiền lãi"]))
            st.metric("Lãi thực nhận", money(result["Lãi thực nhận"]))
            st.markdown(f"""
            <div class="success-box">
              <b>TIỀN NHẬN TẠI NGÀY ĐÁO HẠN</b>
              <h2 style="color:#087443;margin:6px 0">{money(result["Tiền nhận khi đáo hạn"])}</h2>
              Ngày đáo hạn: {result["Ngày đáo hạn"]}
            </div>
            """, unsafe_allow_html=True)
            detail = pd.DataFrame([{"Thông tin": k, "Giá trị": money(v) if isinstance(v, (int,float)) and k not in ["Lãi suất","Số ngày"] else (f"{v:.2f}%" if k == "Lãi suất" else str(v))} for k,v in result.items()])
            st.dataframe(detail, use_container_width=True, hide_index=True)
            schedule_df = pd.DataFrame(st.session_state.schedule)
            st.markdown("#### 📅 Lịch trả lãi")
            st.dataframe(schedule_df, use_container_width=True, hide_index=True)
            st.caption("Thông tin chỉ được gửi lên Supabase khi bạn chủ động nhấn nút lưu.")
            if supabase_client:
                if st.button("💾 Lưu thông tin vào Supabase", type="primary", key="save_public_deposit"):
                    try:
                        saved_id = save_deposit_to_db(
                            supabase_client, result, st.session_state.schedule,
                            customer_code=result.get("CCCD/Mã KH", ""),
                            phone=result.get("Số điện thoại", ""), actor="Public visitor"
                        )
                        st.success(f"Đã lưu thành công. Mã bản ghi: {saved_id}")
                    except Exception as db_exc:
                        st.error(f"Không lưu được dữ liệu ({type(db_exc).__name__}). Kiểm tra schema customers/deposits/interest_payments.")
            else:
                st.warning("Supabase chưa kết nối; hiện chỉ lưu trong phiên trình duyệt.")
            x1, x2 = st.columns(2)
            with x1:
                show_download(pd.DataFrame([result]), "phieu_tien_gui", "download_deposit")
            with x2:
                show_download(schedule_df, "lich_tra_lai", "download_schedule")
            st.caption("Với hình thức trả lãi định kỳ hoặc đầu kỳ, tiền lãi đã trả riêng; tiền nhận khi đáo hạn chỉ gồm gốc.")
        else:
            st.info("Nhập thông tin và nhấn Tính toán để xem kết quả.")

# ---------------------- Tab 3: Compare ----------------------
with tabs[2]:
    st.markdown("### 📈 So sánh lợi nhuận theo kỳ hạn")
    amount = st.number_input("Số tiền gửi để so sánh (VND)", min_value=100000, value=100000000, step=1000000, key="compare_amount")
    compare_start = st.date_input("Ngày bắt đầu", value=date.today(), key="compare_start")
    choices = st.multiselect("Chọn kỳ hạn", list(st.session_state.rates.keys()), default=[x for x in ["1 tháng","3 tháng","6 tháng","12 tháng","24 tháng"] if x in st.session_state.rates])
    if choices:
        rows = []
        for t in choices:
            end = maturity_date(compare_start, t)
            r = st.session_state.rates[t]
            interest = interest_amount(amount, r, compare_start, end)
            rows.append({"Kỳ hạn":t,"Lãi suất (%/năm)":r,"Số ngày":(end-compare_start).days,"Tiền lãi":round(interest,2),"Tổng nhận":round(amount+interest,2),"Ngày đáo hạn":fmt_date(end)})
        comp = pd.DataFrame(rows)
        best = comp.loc[comp["Tiền lãi"].idxmax()]
        st.success(f"Lãi cao nhất trong các lựa chọn: {best['Kỳ hạn']} — {money(best['Tiền lãi'])}")
        st.dataframe(comp, use_container_width=True, hide_index=True)
        st.bar_chart(comp.set_index("Kỳ hạn")[["Tiền lãi"]])
        show_download(comp, "so_sanh_ky_han", "download_compare")
    else:
        st.info("Chọn ít nhất một kỳ hạn.")

# ---------------------- Tab 4: Early withdrawal ----------------------
with tabs[3]:
    st.markdown("### 💸 Mô phỏng rút tiền trước hạn")
    a, b = st.columns(2)
    with a:
        early_principal = st.number_input("Số tiền gửi (VND)", min_value=100000, value=100000000, step=1000000, key="early_principal")
        original_rate = st.number_input("Lãi suất ban đầu (%/năm)", min_value=0.0, value=5.0, step=0.05, key="original_rate")
        early_start = st.date_input("Ngày gửi", value=date.today()-timedelta(days=90), key="early_start")
        original_months = st.selectbox("Kỳ hạn ban đầu", [1,2,3,6,9,12,15,18,24,36], index=5, format_func=lambda x:f"{x} tháng", key="early_months")
    with b:
        withdrawal = st.date_input("Ngày dự kiến rút", value=date.today(), key="withdrawal")
        penalty_rate = st.number_input("Lãi suất rút trước hạn (%/năm)", min_value=0.0, max_value=10.0, value=0.2, step=0.05, key="penalty_rate")
        early_tax = st.number_input("Thuế khấu trừ (% nếu áp dụng)", min_value=0.0, max_value=100.0, value=0.0, step=0.5, key="early_tax")
    end_date = add_months(early_start, original_months)
    if withdrawal <= early_start:
        st.error("Ngày rút phải sau ngày gửi.")
    elif withdrawal >= end_date:
        st.info("Ngày rút đã đến hoặc sau đáo hạn, không còn là rút trước hạn.")
    else:
        days = (withdrawal-early_start).days
        interest_original = interest_amount(early_principal, original_rate, early_start, withdrawal)
        interest_early = interest_amount(early_principal, penalty_rate, early_start, withdrawal)
        received = early_principal + interest_early*(1-early_tax/100)
        c1,c2,c3 = st.columns(3)
        c1.metric("Số ngày thực gửi", f"{days} ngày")
        c2.metric("Lãi theo lãi suất ban đầu", money(interest_original))
        c3.metric("Lãi rút trước hạn", money(interest_early))
        st.metric("Tổng tiền dự kiến nhận", money(received))
        st.warning(f"Phần lãi giảm ước tính: {money(max(0,interest_original-interest_early))}. Đây là mô phỏng; cần đối chiếu điều khoản thực tế của ngân hàng.")

# ---------------------- Tab 5: History ----------------------
with tabs[4]:
    st.markdown("### 📋 Lịch sử tính toán trong phiên")
    history = st.session_state.history
    if history:
        hist_df = pd.DataFrame(history)
        query = st.text_input("Tìm mã giao dịch hoặc tên khách hàng", key="history_search")
        filtered = hist_df
        if query:
            mask = hist_df["Mã giao dịch"].astype(str).str.contains(query, case=False, na=False) | hist_df["Khách hàng"].astype(str).str.contains(query, case=False, na=False)
            filtered = hist_df[mask]
        st.dataframe(filtered, use_container_width=True, hide_index=True)
        c1,c2,c3 = st.columns(3)
        c1.metric("Số giao dịch", len(filtered))
        c2.metric("Tổng tiền gửi", money(filtered["Tiền gửi"].sum()))
        c3.metric("Tổng lãi", money(filtered["Tiền lãi"].sum()))
        show_download(filtered, "lich_su_giao_dich", "download_history")
    else:
        st.info("Chưa có giao dịch nào trong phiên này.")

# ---------------------- Tab 6: Rates ----------------------
with tabs[5]:
    st.markdown("### ⚙️ Biểu lãi suất")
    rates_df = pd.DataFrame([{"Kỳ hạn":k,"Lãi suất (%/năm)":v} for k,v in st.session_state.rates.items()])
    st.dataframe(rates_df, use_container_width=True, hide_index=True)
    if st.session_state.admin_authenticated:
        st.markdown("#### Cập nhật lãi suất")
        selected_term = st.selectbox("Kỳ hạn cần cập nhật", list(st.session_state.rates.keys()), key="rate_term")
        new_rate = st.number_input("Lãi suất mới (%/năm)", min_value=0.0, max_value=30.0, value=float(st.session_state.rates[selected_term]), step=0.05, key="rate_value")
        if st.button("💾 Cập nhật lãi suất"):
            try:
                if supabase_client:
                    save_rate_to_db(supabase_client, selected_term, float(new_rate), actor=role)
                st.session_state.rates[selected_term] = float(new_rate)
                st.success("Đã cập nhật lãi suất" + (" trong Supabase." if supabase_client else " tạm thời trong phiên."))
                st.rerun()
            except Exception as exc:
                st.error(f"Không cập nhật được lãi suất: {type(exc).__name__}: {exc}")
        st.markdown("#### Thêm kỳ hạn")
        new_term = st.text_input("Tên kỳ hạn mới", placeholder="Ví dụ: 48 tháng")
        new_term_rate = st.number_input("Lãi suất kỳ hạn mới", min_value=0.0, max_value=30.0, value=5.5, step=0.05, key="new_term_rate")
        if st.button("➕ Thêm kỳ hạn"):
            try:
                if not new_term.strip():
                    raise ValueError("Nhập tên kỳ hạn.")
                if new_term in st.session_state.rates:
                    raise ValueError("Kỳ hạn đã tồn tại.")
                if new_term != "Không kỳ hạn" and term_months(new_term) <= 0:
                    raise ValueError("Tên kỳ hạn không hợp lệ, ví dụ 48 tháng.")
                if supabase_client:
                    save_rate_to_db(supabase_client, new_term.strip(), float(new_term_rate), actor=role)
                st.session_state.rates[new_term.strip()] = float(new_term_rate)
                st.success("Đã thêm kỳ hạn" + (" vào Supabase." if supabase_client else " tạm thời trong phiên."))
                st.rerun()
            except Exception as exc:
                st.error(str(exc))
    else:
        st.info("Chỉ Admin được cập nhật biểu lãi suất.")
    show_download(rates_df, "bieu_lai_suat", "download_rates")

# ---------------------- Tab 7: Admin ----------------------
with tabs[6]:
    if not st.session_state.admin_authenticated:
        st.error("🔒 Khu vực này chỉ dành cho Admin. Hãy đăng nhập ở thanh bên.")
    elif not supabase_client:
        st.error("Supabase chưa kết nối. Kiểm tra Secrets và Logs.")
    else:
        st.markdown("## 🛡️ TRUNG TÂM QUẢN TRỊ")
        st.markdown(f"""<div class="hero"><h1>ADMIN CONTROL PANEL</h1>
        <p>Xin chào {DEVELOPER}. Quản lý dữ liệu SMART DEPOSIT.</p></div>""", unsafe_allow_html=True)
        try:
            db_rows = (supabase_client.table("deposits").select("*")
                       .order("created_at", desc=True).limit(1000).execute().data or [])
            customer_rows = (supabase_client.table("customers").select("*")
                             .order("created_at", desc=True).limit(1000).execute().data or [])
            log_rows = (supabase_client.table("audit_logs").select("*")
                        .order("id", desc=True).limit(100).execute().data or [])
            total_principal = sum(float(x.get("principal") or 0) for x in db_rows)
            total_interest = sum(float(x.get("expected_interest_gross") or 0) for x in db_rows)
            a,b,c,d = st.columns(4)
            a.metric("Số bản ghi tiền gửi", len(db_rows))
            b.metric("Tổng tiền gửi", money(total_principal))
            c.metric("Tổng lãi dự kiến", money(total_interest))
            d.metric("Số khách hàng", len(customer_rows))
            st.markdown("### 📋 Toàn bộ bản ghi tiền gửi")
            if db_rows:
                admin_df = pd.DataFrame(db_rows)
                st.dataframe(admin_df, use_container_width=True, hide_index=True)
                show_download(admin_df, "admin_toan_bo_giao_dich", "admin_download")
            else:
                st.info("Chưa có bản ghi tiền gửi trong Supabase.")
            st.markdown("### 👥 Danh sách khách hàng")
            if customer_rows:
                customer_df = pd.DataFrame(customer_rows)
                st.dataframe(customer_df, use_container_width=True, hide_index=True)
                show_download(customer_df, "admin_khach_hang", "admin_customers_download")
            else:
                st.info("Chưa có hồ sơ khách hàng.")
            with st.expander("Nhật ký hoạt động gần đây"):
                if log_rows:
                    st.dataframe(pd.DataFrame(log_rows), use_container_width=True, hide_index=True)
                else:
                    st.info("Chưa có nhật ký hoạt động.")
            st.warning("Đã tắt chức năng xóa hàng loạt để tránh mất dữ liệu ngoài ý muốn.")
        except Exception as exc:
            st.error(f"Không đọc được dữ liệu Admin ({type(exc).__name__}): {str(exc)[:500]}")
        st.divider()
        st.write(f"**Người phát triển:** {DEVELOPER}")
        st.write(f"**Phiên bản:** {VERSION}")



# ---------------------- Tab 8: Gemini Chatbot ----------------------
with tabs[7]:
    st.markdown("### 🤖 Trợ lý SMART DEPOSIT")
    st.write(
        "Trợ lý AI hỗ trợ giải thích cách tính lãi, kỳ hạn, ngày đáo hạn, "
        "so sánh các phương án gửi tiết kiệm và hướng dẫn sử dụng ứng dụng."
    )

    st.markdown(
        '<div class="warning-box"><b>Lưu ý bảo mật:</b> Không nhập mật khẩu, '
        'số thẻ, mã OTP, CCCD, số tài khoản hoặc dữ liệu cá nhân nhạy cảm. '
        'Chatbot chỉ cung cấp thông tin tham khảo, không thay thế tư vấn chính thức '
        'của ngân hàng.</div>',
        unsafe_allow_html=True
    )

    def read_gemini_api_key():
        """Đọc API key từ Streamlit Secrets; không ghi key vào mã nguồn."""
        try:
            return str(st.secrets.get("GEMINI_API_KEY", "")).strip()
        except Exception:
            return ""

    api_key = read_gemini_api_key()

    if not api_key:
        st.error("Chưa tìm thấy GEMINI_API_KEY trong Streamlit Secrets.")
        st.markdown(
            """
            **Cách thêm API key:**
            1. Mở ứng dụng trên Streamlit Cloud.
            2. Chọn **Manage app** → **Settings** → **Secrets**.
            3. Thêm nội dung sau, thay phần giá trị bằng API key thật của bạn:

            ```toml
            GEMINI_API_KEY = "DAN_API_KEY_GEMINI_CUA_BAN_VAO_DAY"
            ```

            4. Lưu Secrets và khởi động lại ứng dụng.

            Khi chạy trên máy cá nhân, tạo file `.streamlit/secrets.toml`
            trong thư mục dự án với cùng nội dung trên. Không tải file chứa
            API key lên GitHub.
            """
        )
    else:
        st.caption(f"Mô hình AI: `{GEMINI_MODEL}`")

        # Hiển thị lịch sử hội thoại trong phiên hiện tại.
        for message in st.session_state.chat_messages:
            with st.chat_message(message["role"]):
                st.markdown(message["content"])

        with st.form("gemini_chat_form", clear_on_submit=True):
            user_prompt = st.text_area(
                "Tin nhắn của bạn",
                placeholder="Ví dụ: Tôi gửi 100 triệu trong 12 tháng thì cách tính lãi như thế nào?",
                height=100,
                max_chars=4000
            )
            send_message = st.form_submit_button(
                "📨 Gửi câu hỏi",
                type="primary",
                use_container_width=True
            )

        col_clear, col_note = st.columns([1, 3])
        with col_clear:
            clear_chat = st.button("🧹 Xóa hội thoại", use_container_width=True)
        with col_note:
            st.caption("Lịch sử chatbot được lưu trong Supabase khi database đã kết nối; nếu chưa kết nối, chỉ lưu trong phiên hiện tại.")

        if clear_chat:
            st.session_state.chat_messages = []
            st.session_state.chat_conversation_id = None
            st.session_state.chat_session_id = None
            st.rerun()

        if send_message:
            clean_prompt = user_prompt.strip()
            if not clean_prompt:
                st.warning("Bạn hãy nhập câu hỏi trước khi gửi.")
            else:
                # Lưu câu hỏi của người dùng vào lịch sử phiên.
                st.session_state.chat_messages.append({
                    "role": "user",
                    "content": clean_prompt
                })
                if supabase_client:
                    try:
                        if not st.session_state.get("chat_conversation_id"):
                            st.session_state.chat_session_id = str(uuid.uuid4())
                            st.session_state.chat_conversation_id = create_chat_conversation(
                                supabase_client, st.session_state.chat_session_id
                            )
                        save_chat_message(
                            supabase_client,
                            st.session_state.get("chat_conversation_id"),
                            "user",
                            clean_prompt
                        )
                    except Exception as chat_db_exc:
                        st.warning(f"Chưa lưu được tin nhắn vào Supabase: {type(chat_db_exc).__name__}")

                rate_context = "\n".join(
                    f"- {term}: {rate:.2f}%/năm"
                    for term, rate in st.session_state.rates.items()
                )
                conversation_context = []
                for item in st.session_state.chat_messages[-12:]:
                    speaker = "Người dùng" if item["role"] == "user" else "Trợ lý"
                    conversation_context.append(f"{speaker}: {item['content']}")

                system_context = f"""
Bạn là trợ lý AI của ứng dụng {APP_NAME}, được phát triển bởi {DEVELOPER}.
Hãy trả lời bằng tiếng Việt, thân thiện, rõ ràng, có cấu trúc.
Bạn hỗ trợ giải thích tiền gửi tiết kiệm, lãi suất, kỳ hạn, ngày đáo hạn,
cách dùng ứng dụng và các phép tính tài chính cơ bản.
Biểu lãi suất hiện có trong ứng dụng (chỉ là dữ liệu minh họa, không khẳng định
là lãi suất chính thức của bất kỳ ngân hàng nào):
{rate_context}

Quy tắc:
- Không tự nhận là nhân viên hoặc đại diện của ngân hàng thật.
- Không cam kết lợi nhuận, không khẳng định lãi suất minh họa là lãi suất thị trường.
- Khi tính toán, nêu rõ giả định, số ngày và công thức; khuyến khích đối chiếu hợp đồng.
- Nếu thiếu dữ liệu, hỏi lại thay vì tự bịa.
- Không yêu cầu người dùng cung cấp mật khẩu, OTP, số thẻ, CCCD hoặc thông tin bí mật.
- Nếu được hỏi về giao dịch thực tế, nói rõ bạn không truy cập được hệ thống ngân hàng.
"""
                prompt_for_model = (
                    system_context
                    + "\n\nLịch sử hội thoại gần đây:\n"
                    + "\n".join(conversation_context)
                    + "\n\nHãy trả lời tin nhắn mới nhất của người dùng."
                )

                try:
                    from google import genai

                    client = genai.Client(api_key=api_key)
                    answer = ""
                    last_error = None

                    # Retry với exponential backoff cho lỗi tạm thời từ Gemini.
                    # Không retry lỗi xác thực hoặc lỗi request không hợp lệ.
                    for attempt in range(3):
                        try:
                            with st.spinner(
                                f"Gemini đang xử lý... (lần thử {attempt + 1}/3)"
                            ):
                                response = client.models.generate_content(
                                    model=GEMINI_MODEL,
                                    contents=prompt_for_model
                                )
                            answer = (getattr(response, "text", None) or "").strip()
                            if answer:
                                break
                        except Exception as api_exc:
                            last_error = api_exc
                            status_code = (
                                getattr(api_exc, "code", None)
                                or getattr(api_exc, "status_code", None)
                            )
                            error_text = str(api_exc).upper()
                            temporary_statuses = {429, 500, 502, 503, 504}
                            try:
                                is_temporary = int(status_code) in temporary_statuses
                            except (TypeError, ValueError):
                                is_temporary = any(
                                    token in error_text
                                    for token in (
                                        "429", "500", "502", "503", "504",
                                        "RESOURCE_EXHAUSTED", "UNAVAILABLE",
                                        "INTERNAL", "BAD GATEWAY", "GATEWAY TIMEOUT"
                                    )
                                )

                            if is_temporary and attempt < 2:
                                time.sleep(2 ** (attempt + 1))  # 2 giây, sau đó 4 giây
                                continue
                            raise

                    if not answer:
                        if last_error:
                            raise last_error
                        answer = (
                            "Gemini không trả về nội dung. Bạn hãy thử diễn đạt "
                            "câu hỏi ngắn gọn hơn."
                        )

                    st.session_state.chat_messages.append({
                        "role": "assistant",
                        "content": answer
                    })
                    if supabase_client:
                        try:
                            save_chat_message(
                                supabase_client,
                                st.session_state.get("chat_conversation_id"),
                                "assistant",
                                answer
                            )
                        except Exception as chat_db_exc:
                            st.warning(
                                "Gemini đã trả lời nhưng chưa lưu được câu trả lời "
                                f"vào Supabase: {type(chat_db_exc).__name__}"
                            )
                    st.rerun()

                except ImportError:
                    st.error(
                        "Thiếu thư viện google-genai. Hãy kiểm tra requirements.txt "
                        "và khởi động lại ứng dụng."
                    )
                except Exception as exc:
                    # Không hiển thị API key hoặc dữ liệu cấu hình trong thông báo.
                    st.error(
                        "Gemini hiện chưa thể xử lý yêu cầu. Nếu máy chủ đang quá tải, "
                        "hãy chờ một chút rồi thử lại. "
                        f"Chi tiết lỗi: {type(exc).__name__}: {exc}"
                    )


# ---------------------- Footer ----------------------
st.divider()
st.markdown(f"""
<div style="text-align:center;color:#64748b;padding:12px">
  <b>🏦 {APP_NAME}</b><br>
  Dự án: {PROJECT_NAME}<br>
  Phát triển bởi <b>{DEVELOPER}</b><br>
  Version {VERSION} · © 2026
</div>
""", unsafe_allow_html=True)
