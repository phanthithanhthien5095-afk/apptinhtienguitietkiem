import streamlit as st
import pandas as pd
import calendar
import hashlib
import io
import os
from datetime import date, datetime, timedelta

# =========================================================
# SMART DEPOSIT - Chu Thiện Phát
# =========================================================

st.set_page_config(
    page_title="SMART DEPOSIT | Chu Thiện Phát",
    page_icon="🏦",
    layout="wide",
    initial_sidebar_state="expanded"
)

APP_NAME = "SMART DEPOSIT"
DEVELOPER = "Chu Thiện Phát"
VERSION = "5.0"
# Tự nhận diện tên logo cũ và mới trong thư mục ứng dụng
LOGO_CANDIDATES = ["logo_smart_deposit.png", "smart_deposit.png"]
LOGO_FILE = next((name for name in LOGO_CANDIDATES if os.path.isfile(name)), None)

# Mật khẩu mặc định: phát
# Chỉ lưu mã băm SHA-256, không lưu mật khẩu dạng chữ trong mã nguồn.
ADMIN_PASSWORD_HASH = hashlib.sha256("phát".encode("utf-8")).hexdigest()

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
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value

init_state()

# ---------------------- Sidebar / Login ----------------------
with st.sidebar:
    if LOGO_FILE and os.path.isfile(LOGO_FILE):
        st.image(LOGO_FILE, use_container_width=True)
    else:
        st.markdown("## 🏦 SMART DEPOSIT")

    st.caption(f"Phát triển bởi **{DEVELOPER}**")
    st.divider()
    access_mode = st.selectbox(
        "Chọn vai trò",
        ["Khách hàng", "Nhân viên ngân hàng", "Quản trị viên"],
        key="access_mode"
    )

    role = "Khách hàng"

    if access_mode == "Quản trị viên":
        st.warning("🔒 Khu vực quản trị cần mật khẩu.")
        with st.form("admin_login"):
            password = st.text_input("Mật khẩu Admin", type="password")
            login = st.form_submit_button("Đăng nhập Admin", use_container_width=True)
        if login:
            entered_hash = hashlib.sha256(password.encode("utf-8")).hexdigest()
            st.session_state.admin_authenticated = (
                entered_hash == ADMIN_PASSWORD_HASH
            )
            if st.session_state.admin_authenticated:
                st.success("Đăng nhập thành công.")
            else:
                st.error("Mật khẩu không chính xác.")
        if st.session_state.admin_authenticated:
            role = "Quản trị viên"
            st.success("🟢 Admin đã đăng nhập")
            if st.button("🚪 Đăng xuất Admin", use_container_width=True):
                st.session_state.admin_authenticated = False
                st.rerun()
    elif access_mode == "Nhân viên ngân hàng":
        st.session_state.admin_authenticated = False
        role = "Nhân viên ngân hàng"
        st.info("Nhân viên có thể tính toán và xem biểu lãi suất. Chức năng quản trị chỉ dành cho Admin.")
    else:
        st.session_state.admin_authenticated = False
        role = "Khách hàng"

    st.divider()
    st.caption(f"Phiên bản {VERSION}")
    st.caption("Lãi suất mặc định chỉ mang tính minh họa.")

# ---------------------- Header ----------------------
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
      <p>Hệ thống tính toán và quản lý tiền gửi tiết kiệm</p>
      <p>Minh bạch • Thuận tiện • Dễ sử dụng</p>
      <p>👨‍💻 Phát triển bởi: <b>{DEVELOPER}</b></p>
    </div>
    """, unsafe_allow_html=True)

tabs = st.tabs([
    "📊 Tổng quan", "🧮 Tính tiền gửi", "📈 So sánh kỳ hạn",
    "💸 Rút trước hạn", "📋 Lịch sử", "⚙️ Lãi suất", "🛡️ Admin"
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
    st.markdown('<div class="info-box"><b>Lưu ý:</b> Số liệu trên là dữ liệu mô phỏng được tạo trong phiên chạy hiện tại.</div>', unsafe_allow_html=True)

# ---------------------- Tab 2: Deposit calculator ----------------------
with tabs[1]:
    st.markdown("### 🧮 Tính tiền gửi ngân hàng")
    form_col, result_col = st.columns([1, 1])
    with form_col:
        with st.form("deposit_form"):
            st.markdown("#### 1. Thông tin khách hàng")
            customer = st.text_input("Họ và tên", placeholder="Nguyễn Văn A")
            customer_id = st.text_input("CCCD / Mã khách hàng")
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
                "Phương thức đáo hạn": renewal, "Tiền lãi": gross, "Thuế": tax,
                "Lãi thực nhận": net, "Tiền nhận khi đáo hạn": maturity_payment,
                "Tổng dòng tiền nhận": principal + net
            }
            st.session_state.result = result
            st.session_state.schedule = schedule
            existing = [x["Mã giao dịch"] for x in st.session_state.history]
            if result["Mã giao dịch"] not in existing:
                st.session_state.history.append(result)
            st.success("Đã tính toán thành công.")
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
    st.markdown("### 📋 Lịch sử giao dịch")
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
    if role in ["Nhân viên ngân hàng", "Quản trị viên"]:
        st.markdown("#### Cập nhật lãi suất")
        selected_term = st.selectbox("Kỳ hạn cần cập nhật", list(st.session_state.rates.keys()), key="rate_term")
        new_rate = st.number_input("Lãi suất mới (%/năm)", min_value=0.0, max_value=30.0, value=float(st.session_state.rates[selected_term]), step=0.05, key="rate_value")
        if st.button("💾 Cập nhật lãi suất"):
            st.session_state.rates[selected_term] = float(new_rate)
            st.success("Đã cập nhật lãi suất.")
            st.rerun()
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
                st.session_state.rates[new_term.strip()] = float(new_term_rate)
                st.success("Đã thêm kỳ hạn.")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))
    else:
        st.info("Đăng nhập bằng vai trò Nhân viên hoặc Admin để chỉnh sửa biểu lãi suất.")
    show_download(rates_df, "bieu_lai_suat", "download_rates")

# ---------------------- Tab 7: Admin ----------------------
with tabs[6]:
    if not st.session_state.admin_authenticated:
        st.error("🔒 Khu vực này chỉ dành cho Admin. Hãy đăng nhập ở thanh bên.")
    else:
        st.markdown("## 🛡️ TRUNG TÂM QUẢN TRỊ")
        st.markdown(f"""
        <div class="hero">
          <h1>ADMIN CONTROL PANEL</h1>
          <p>Xin chào quản trị viên {DEVELOPER}!</p>
          <p>Quản lý giao dịch, biểu lãi suất và dữ liệu ứng dụng.</p>
        </div>
        """, unsafe_allow_html=True)
        history = st.session_state.history
        total_money = sum(x["Tiền gửi"] for x in history)
        total_interest = sum(x["Tiền lãi"] for x in history)
        a,b,c,d = st.columns(4)
        a.metric("Giao dịch", len(history))
        b.metric("Tổng tiền gửi", money(total_money))
        c.metric("Tổng lãi dự kiến", money(total_interest))
        d.metric("Số kỳ hạn", len(st.session_state.rates))
        st.markdown("### 📋 Toàn bộ giao dịch")
        if history:
            admin_df = pd.DataFrame(history)
            st.dataframe(admin_df, use_container_width=True, hide_index=True)
            show_download(admin_df, "admin_toan_bo_giao_dich", "admin_download")
        else:
            st.info("Chưa có giao dịch.")
        st.markdown("### 💰 Quản lý lãi suất")
        admin_rates = pd.DataFrame([{"Kỳ hạn":k,"Lãi suất (%/năm)":v} for k,v in st.session_state.rates.items()])
        st.dataframe(admin_rates, use_container_width=True, hide_index=True)
        if st.button("🔄 Khôi phục lãi suất mặc định"):
            st.session_state.rates = DEFAULT_RATES.copy()
            st.success("Đã khôi phục biểu lãi suất.")
            st.rerun()
        st.markdown("### 🗑️ Xóa lịch sử giao dịch")
        confirm = st.checkbox("Tôi xác nhận xóa toàn bộ lịch sử giao dịch.", key="admin_delete_confirm")
        if st.button("XÓA TOÀN BỘ LỊCH SỬ", disabled=not confirm):
            st.session_state.history = []
            st.session_state.result = None
            st.session_state.schedule = []
            st.success("Đã xóa lịch sử.")
            st.rerun()
        st.divider()
        st.write(f"**Người phát triển:** {DEVELOPER}")
        st.write(f"**Ứng dụng:** {APP_NAME}")
        st.write(f"**Phiên bản:** {VERSION}")

# ---------------------- Footer ----------------------
st.divider()
st.markdown(f"""
<div style="text-align:center;color:#64748b;padding:12px">
  <b>🏦 {APP_NAME}</b><br>
  Phát triển bởi <b>{DEVELOPER}</b><br>
  Version {VERSION} · © 2026
</div>
""", unsafe_allow_html=True)
