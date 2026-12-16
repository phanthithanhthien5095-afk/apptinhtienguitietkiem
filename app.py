import streamlit as st
import pandas as pd
import calendar
import hashlib
import io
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
LOGO_FILE = "logo_smart_deposit.png"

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
