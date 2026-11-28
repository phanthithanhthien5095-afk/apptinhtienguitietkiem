
import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from datetime import date, datetime, timedelta
from dateutil.relativedelta import relativedelta
from io import BytesIO
import calendar
import math
import json

# ============================================================
# 1. CẤU HÌNH ỨNG DỤNG
# ============================================================

st.set_page_config(
    page_title="Smart Deposit | Ngân hàng số",
    page_icon="🏦",
    layout="wide",
    initial_sidebar_state="expanded"
)

st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Be+Vietnam+Pro:wght@400;500;600;700;800&display=swap');

    html, body, [class*="css"] {
        font-family: 'Be Vietnam Pro', sans-serif;
    }

    .main {
        background-color: #f5f7fb;
    }

    .block-container {
        padding-top: 1.5rem;
        padding-bottom: 3rem;
    }

    .hero {
        background: linear-gradient(120deg, #102c54, #1769aa);
        padding: 28px;
        border-radius: 16px;
        color: white;
        margin-bottom: 22px;
    }

    .hero h1 {
        color: white;
        font-size: 30px;
        margin-bottom: 5px;
    }

    .hero p {
        color: #dceafa;
        margin: 0;
    }

    .metric-card {
        background: white;
        border: 1px solid #e7ebf2;
        border-radius: 13px;
        padding: 17px;
        min-height: 115px;
        box-shadow: 0 2px 8px rgba(0,0,0,.025);
    }

    .metric-label {
        color: #64748b;
        font-size: 13px;
        margin-bottom: 8px;
    }

    .metric-value {
        font-size: 23px;
        font-weight: 800;
        color: #12345a;
    }

    .metric-sub {
        color: #16a36a;
        font-size: 12px;
        margin-top: 5px;
    }

    .section-title {
        color: #15365e;
        font-size: 19px;
        font-weight: 700;
        margin-top: 15px;
        margin-bottom: 12px;
    }

    .info-box {
        background: #eaf3ff;
        padding: 15px;
        border-radius: 10px;
        border-left: 4px solid #2678c8;
        margin: 10px 0;
    }

    .success-box {
        background: #e9f8f0;
        padding: 15px;
        border-radius: 10px;
        border-left: 4px solid #15965b;
    }

    .warning-box {
        background: #fff6e5;
        padding: 15px;
        border-radius: 10px;
        border-left: 4px solid #e8a32a;
    }

    div[data-testid="stMetric"] {
        background: white;
        padding: 12px;
        border-radius: 12px;
        border: 1px solid #e7ebf2;
    }

    .stButton button {
        border-radius: 9px;
        font-weight: 600;
    }

    footer {
        visibility: hidden;
    }
</style>
""", unsafe_allow_html=True)


# ============================================================
# 2. HÀM XỬ LÝ VÀ ĐỊNH DẠNG
# ============================================================

def money(value):
    return f"{value:,.0f} đ".replace(",", ".")


def percent(value):
    return f"{value:.2f}%"


def add_months(start_date, months):
    return start_date + relativedelta(months=months)


def year_fraction(start, end, convention="Actual/365"):
    """
    Tính tỷ lệ thời gian theo Actual/365 hoặc Actual/Actual.
    Actual/Actual chia ngày gửi theo từng năm lịch.
    """
    if end <= start:
        return 0

    if convention == "Actual/365":
        return (end - start).days / 365

    total = 0
    current = start

    while current < end:
        next_year = date(current.year + 1, 1, 1)
        segment_end = min(end, next_year)
        denominator = 366 if calendar.isleap(current.year) else 365
        total += (segment_end - current).days / denominator
        current = segment_end

    return total


def calculate_interest(principal, rate, start, end, convention):
    return principal * (rate / 100) * year_fraction(
        start, end, convention
    )


def format_date(d):
    return d.strftime("%d/%m/%Y")


def interest_schedule(principal, rate, start, maturity, frequency,
                      convention):
    """
    Tạo lịch chi trả lãi theo tháng hoặc quý.
    """
    schedule = []
    current = start

    if frequency == "Cuối kỳ":
        interest = calculate_interest(
            principal, rate, start, maturity, convention
        )
        schedule.append({
            "Ngày trả lãi": format_date(maturity),
            "Số ngày": (maturity - start).days,
            "Tiền lãi": interest
        })
        return schedule

    interval = 1 if frequency == "Hàng tháng" else 3

    while current < maturity:
        next_date = min(add_months(current, interval), maturity)

        interest = calculate_interest(
            principal, rate, current, next_date, convention
        )

        schedule.append({
            "Ngày trả lãi": format_date(next_date),
            "Số ngày": (next_date - current).days,
            "Tiền lãi": interest
        })

        current = next_date

    return schedule


def create_excel(dataframes):
    output = BytesIO()

    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        for sheet_name, df in dataframes.items():
            df.to_excel(writer, sheet_name=sheet_name, index=False)

    output.seek(0)
    return output.getvalue()


def create_pdf(info):
    """
    Xuất phiếu tính toán PDF.
    """
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.platypus import (
            SimpleDocTemplate, Paragraph, Spacer, Table,
            TableStyle
        )
        from reportlab.lib import colors
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib.enums import TA_CENTER
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        import os

        output = BytesIO()

        doc = SimpleDocTemplate(
            output,
            pagesize=A4,
            rightMargin=40,
            leftMargin=40,
            topMargin=40,
            bottomMargin=40
        )

        styles = getSampleStyleSheet()

        # Thử sử dụng font Unicode nếu máy có cài font.
        font_name = "Helvetica"
        candidates = [
            "C:/Windows/Fonts/arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"
        ]

        for path in candidates:
            if os.path.exists(path):
                try:
                    pdfmetrics.registerFont(TTFont("Vietnamese", path))
                    font_name = "Vietnamese"
                    break
                except Exception:
                    pass

        story = []

        title_style = styles["Title"]
        title_style.alignment = TA_CENTER
        title_style.fontName = font_name

        normal = styles["Normal"]
        normal.fontName = font_name

        story.append(Paragraph(
            "PHIEU TINH TOAN TIEN GUI TIET KIEM",
            title_style
        ))
        story.append(Spacer(1, 20))

        rows = [
            ["THONG TIN", "GIA TRI"],
            ["Ma giao dich", info["Mã giao dịch"]],
            ["Khach hang", info["Khách hàng"]],
            ["So tien gui", money(info["Tiền gửi"])],
            ["Ky han", info["Kỳ hạn"]],
            ["Lai suat", percent(info["Lãi suất"])],
            ["Ngay gui", info["Ngày gửi"]],
            ["Ngay dao han", info["Ngày đáo hạn"]],
            ["So ngay gui", str(info["Số ngày"])],
            ["Phuong thuc tra lai", info["Phương thức trả lãi"]],
            ["Tien lai du kien", money(info["Tiền lãi"])],
            ["Tien goc", money(info["Tiền gốc"])],
            ["Tong tien nhan", money(info["Tổng nhận"])],
        ]

        table = Table(rows, colWidths=[180, 310])

        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#15365e")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, -1), font_name),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("BACKGROUND", (0, 1), (-1, -1), colors.white),
            ("PADDING", (0, 0), (-1, -1), 9),
        ]))

        story.append(table)
        story.append(Spacer(1, 25))
        story.append(Paragraph(
            "Luu y: Day la phieu tinh toan tham khao, "
            "khong thay the chung tu giao dich chinh thuc cua ngan hang.",
            normal
        ))

        doc.build(story)
        output.seek(0)
        return output.getvalue()

    except Exception:
        return None


# ============================================================
# 3. DỮ LIỆU MẶC ĐỊNH
# ============================================================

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
    "36 tháng": 5.4
}

if "rates" not in st.session_state:
    st.session_state.rates = DEFAULT_RATES.copy()

if "history" not in st.session_state:
    st.session_state.history = []

if "transaction_result" not in st.session_state:
    st.session_state.transaction_result = None


# ============================================================
# 4. SIDEBAR
# ============================================================

with st.sidebar:
    st.markdown("## 🏦 SMART DEPOSIT")
    st.caption("Hệ thống quản lý tiền gửi thông minh")

    st.divider()

    role = st.selectbox(
        "Chế độ sử dụng",
        ["Khách hàng", "Nhân viên ngân hàng", "Quản trị viên"]
    )

    st.divider()

    st.markdown("### ⚙️ Cài đặt")

    currency = st.selectbox(
        "Đơn vị tiền tệ",
        ["VND"]
    )

    convention = st.selectbox(
        "Quy ước tính ngày",
        ["Actual/365", "Actual/Actual"]
    )

    st.info(
        "Lãi suất trong ứng dụng là dữ liệu mẫu. "
        "Cần cập nhật theo biểu lãi suất chính thức "
        "của ngân hàng trước khi tư vấn hoặc giao dịch."
    )

    st.divider()

    st.caption("Smart Deposit v1.0")
    st.caption("© 2026 - Deposit Calculator")


# ============================================================
# 5. HEADER
# ============================================================

st.markdown("""
<div class="hero">
    <h1>🏦 SMART DEPOSIT</h1>
    <p>Giải pháp tính toán và quản lý tiền gửi tiết kiệm thông minh</p>
    <p>Minh bạch • Chính xác • Thuận tiện • Tối ưu lợi nhuận</p>
</div>
""", unsafe_allow_html=True)


# ============================================================
# 6. TABS CHỨC NĂNG
# ============================================================

tabs = st.tabs([
    "📊 Tổng quan",
    "🧮 Tính tiền gửi",
    "📈 So sánh kỳ hạn",
    "💸 Rút trước hạn",
    "📋 Lịch sử giao dịch",
    "⚙️ Quản lý lãi suất"
])


# ============================================================
# TAB 1: TỔNG QUAN
# ============================================================

with tabs[0]:

    st.markdown("### Tổng quan hệ thống")

    history = st.session_state.history

    total_transactions = len(history)
    total_principal = sum(x["Tiền gửi"] for x in history)
    total_interest = sum(x["Tiền lãi"] for x in history)

    c1, c2, c3, c4 = st.columns(4)

    with c1:
        st.metric("Số giao dịch", f"{total_transactions:,}")

    with c2:
        st.metric("Tổng tiền gửi", money(total_principal))

    with c3:
        st.metric("Tổng lãi dự kiến", money(total_interest))

    with c4:
        avg_rate = (
            sum(x["Lãi suất"] for x in history) / total_transactions
            if total_transactions else 0
        )
        st.metric("Lãi suất bình quân", percent(avg_rate))

    st.divider()

    left, right = st.columns([1.4, 1])

    with left:
        st.markdown("#### 📊 Biểu đồ tiền gửi theo kỳ hạn")

        if history:
            df = pd.DataFrame(history)

            chart = px.bar(
                df,
                x="Kỳ hạn",
                y="Tiền gửi",
                color="Kỳ hạn",
                title="Giá trị tiền gửi theo giao dịch",
                text_auto=".2s"
            )

            chart.update_layout(
                showlegend=False,
                height=350,
                xaxis_title="Kỳ hạn",
                yaxis_title="Số tiền (VND)"
            )

            st.plotly_chart(chart, use_container_width=True)

        else:
            st.info("Chưa có giao dịch. Hãy tạo giao dịch đầu tiên!")

    with right:
        st.markdown("#### 💡 Gợi ý tài chính")

        st.markdown("""
        <div class="info-box">
        <b>1. Chia nhỏ khoản tiền gửi</b><br>
        Có thể chia tiền thành nhiều sổ để linh hoạt
        khi cần rút trước hạn.
        </div>
        <div class="success-box">
        <b>2. Lựa chọn kỳ hạn phù hợp</b><br>
        Kỳ hạn dài thường có lãi suất cao hơn,
        nhưng cần cân nhắc nhu cầu sử dụng vốn.
        </div>
        <div class="warning-box">
        <b>3. Lưu ý rút trước hạn</b><br>
        Tiền rút trước hạn có thể chỉ được hưởng
        lãi suất không kỳ hạn theo quy định ngân hàng.
        </div>
        """, unsafe_allow_html=True)

    st.markdown("#### 🕒 Giao dịch gần đây")

    if history:
        st.dataframe(
            pd.DataFrame(history).tail(10),
            use_container_width=True,
            hide_index=True
        )
    else:
        st.caption("Chưa có dữ liệu giao dịch.")


# ============================================================
# TAB 2: TÍNH TIỀN GỬI
# ============================================================

with tabs[1]:

    st.markdown("### 🧮 Công cụ tính tiền gửi ngân hàng")

    col1, col2 = st.columns([1.05, 1])

    with col1:

        st.markdown("#### 1. Thông tin khách hàng")

        customer_name = st.text_input(
            "Họ và tên khách hàng",
            placeholder="Nguyễn Văn A"
        )

        customer_id = st.text_input(
            "Số CCCD / Mã khách hàng",
            placeholder="Nhập mã khách hàng (không bắt buộc)"
        )

        phone = st.text_input(
            "Số điện thoại",
            placeholder="09xxxxxxxx"
        )

        transaction_code = st.text_input(
            "Mã giao dịch",
            value="SD" + datetime.now().strftime("%Y%m%d%H%M%S")
        )

        st.markdown("#### 2. Thông tin tiền gửi")

        principal = st.number_input(
            "Số tiền gửi (VND)",
            min_value=100000,
            max_value=1000000000000,
            value=100000000,
            step=1000000,
            format="%d"
        )

        term = st.selectbox(
            "Kỳ hạn gửi",
            list(st.session_state.rates.keys()),
            index=list(st.session_state.rates.keys()).index("12 tháng")
            if "12 tháng" in st.session_state.rates else 0
        )

        default_rate = st.session_state.rates[term]

        rate = st.number_input(
            "Lãi suất (%/năm)",
            min_value=0.0,
            max_value=30.0,
            value=float(default_rate),
            step=0.05,
            format="%.2f"
        )

        deposit_date = st.date_input(
            "Ngày bắt đầu gửi",
            value=date.today()
        )

        payment_method = st.selectbox(
            "Phương thức trả lãi",
            [
                "Cuối kỳ",
                "Hàng tháng",
                "Hàng quý",
                "Đầu kỳ"
            ]
        )

        renewal = st.selectbox(
            "Phương thức đáo hạn",
            [
                "Tất toán khi đến hạn",
                "Tái tục gốc",
                "Tái tục cả gốc và lãi"
            ]
        )

        st.markdown("#### 3. Tùy chọn nâng cao")

        early_rate = st.number_input(
            "Lãi suất rút trước hạn (%/năm)",
            min_value=0.0,
            max_value=10.0,
            value=0.2,
            step=0.05
        )

        tax_rate = st.number_input(
            "Thuế khấu trừ (% nếu áp dụng)",
            min_value=0.0,
            max_value=100.0,
            value=0.0,
            step=0.5
        )

        calculate_button = st.button(
            "🧮 TÍNH TOÁN TIỀN GỬI",
            type="primary",
            use_container_width=True
        )

    # --------------------------------------------------------
    # KẾT QUẢ
    # --------------------------------------------------------

    with col2:

        st.markdown("#### 📑 Kết quả tính toán")

        if calculate_button:

            if payment_method == "Đầu kỳ":
                # Tính lãi dự kiến trả ngay từ đầu.
                maturity = add_months(
                    deposit_date,
                    int(term.split()[0])
                ) if term != "Không kỳ hạn" else deposit_date + timedelta(days=30)

                days = (maturity - deposit_date).days

                gross_interest = calculate_interest(
                    principal, rate, deposit_date, maturity, convention
                )

                interest_paid = gross_interest
                maturity_interest = 0

            else:
                maturity = add_months(
                    deposit_date,
                    int(term.split()[0])
                ) if term != "Không kỳ hạn" else deposit_date + timedelta(days=30)

                days = (maturity - deposit_date).days

                gross_interest = calculate_interest(
                    principal, rate, deposit_date, maturity, convention
                )

                if payment_method == "Cuối kỳ":
                    interest_paid = 0
                    maturity_interest = gross_interest

                else:
                    interest_paid = 0
                    maturity_interest = 0

            tax = gross_interest * tax_rate / 100
            net_interest = gross_interest - tax

            if payment_method == "Cuối kỳ":
                amount_at_maturity = principal + net_interest
            else:
                amount_at_maturity = principal + (
                    net_interest if payment_method == "Đầu kỳ" else 0
                )

            # Lịch chi trả lãi
            if payment_method == "Đầu kỳ":
                schedule = [{
                    "Ngày trả lãi": format_date(deposit_date),
                    "Số ngày": days,
                    "Tiền lãi": gross_interest
                }]
            elif payment_method == "Cuối kỳ":
                schedule = interest_schedule(
                    principal, rate, deposit_date, maturity,
                    "Cuối kỳ", convention
                )
            else:
                schedule = interest_schedule(
                    principal, rate, deposit_date, maturity,
                    payment_method, convention
                )

            # Trường hợp trả lãi định kỳ
            if payment_method in ["Hàng tháng", "Hàng quý"]:
                for item in schedule:
                    item["Tiền lãi sau thuế"] = (
                        item["Tiền lãi"] * (1 - tax_rate / 100)
                    )

            result = {
                "Mã giao dịch": transaction_code,
                "Khách hàng": customer_name or "Khách hàng",
                "CCCD/Mã KH": customer_id,
                "Số điện thoại": phone,
                "Tiền gửi": principal,
                "Kỳ hạn": term,
                "Lãi suất": rate,
                "Ngày gửi": format_date(deposit_date),
                "Ngày đáo hạn": format_date(maturity),
                "Số ngày": days,
                "Phương thức trả lãi": payment_method,
                "Phương thức đáo hạn": renewal,
                "Tiền lãi": gross_interest,
                "Thuế": tax,
                "Lãi thực nhận": net_interest,
                "Tiền gốc": principal,
                "Tổng nhận": amount_at_maturity,
                "Lãi suất rút trước hạn": early_rate
            }

            st.session_state.transaction_result = result

            # Lưu lịch sử khi bấm tính toán.
            if not any(
                x["Mã giao dịch"] == transaction_code
                for x in st.session_state.history
            ):
                st.session_state.history.append(result)

        result = st.session_state.transaction_result

        if result:

            st.markdown("### 💰 Tổng kết khoản tiền gửi")

            st.metric(
                "Số tiền gốc",
                money(result["Tiền gửi"])
            )

            st.metric(
                "Tổng tiền lãi dự kiến",
                money(result["Tiền lãi"]),
                delta=percent(result["Lãi suất"])
            )

            st.metric(
                "Tiền lãi sau thuế",
                money(result["Lãi thực nhận"])
            )

            st.markdown(
                f"""
                <div class="success-box">
                    <div style="font-size:14px;color:#166534">
                        TỔNG TIỀN GỐC VÀ LÃI DỰ KIẾN
                    </div>
                    <div style="font-size:28px;font-weight:800;color:#087443">
                        {money(result["Tổng nhận"])}
                    </div>
                    <div style="font-size:13px;color:#166534">
                        Ngày đáo hạn: {result["Ngày đáo hạn"]}
                    </div>
                </div>
                """,
                unsafe_allow_html=True
            )

            st.markdown("#### 📌 Chi tiết khoản tiền gửi")

            details = {
                "Thông tin": [
                    "Mã giao dịch",
                    "Khách hàng",
                    "CCCD/Mã khách hàng",
                    "Số điện thoại",
                    "Kỳ hạn",
                    "Ngày gửi",
                    "Ngày đáo hạn",
                    "Số ngày gửi",
                    "Lãi suất năm",
                    "Phương thức trả lãi",
                    "Phương thức đáo hạn"
                ],
                "Giá trị": [
                    result["Mã giao dịch"],
                    result["Khách hàng"],
                    result["CCCD/Mã KH"],
                    result["Số điện thoại"],
                    result["Kỳ hạn"],
                    result["Ngày gửi"],
                    result["Ngày đáo hạn"],
                    result["Số ngày"],
                    percent(result["Lãi suất"]),
                    result["Phương thức trả lãi"],
                    result["Phương thức đáo hạn"]
                ]
            }

            st.dataframe(
                pd.DataFrame(details),
                use_container_width=True,
                hide_index=True
            )

            st.markdown("#### 📅 Lịch trả lãi dự kiến")

            schedule_df = pd.DataFrame(
                schedule if calculate_button else []
            )

            if not schedule_df.empty:
                st.dataframe(
                    schedule_df,
                    use_container_width=True,
                    hide_index=True
                )

            st.markdown("#### 📤 Xuất kết quả")

            e1, e2 = st.columns(2)

            with e1:
                excel = create_excel({
                    "Thong tin tien gui": pd.DataFrame([result]),
                    "Lich tra lai": schedule_df
                })

                st.download_button(
                    "📊 Tải Excel",
                    data=excel,
                    file_name="phieu_tinh_tien_gui.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True
                )

            with e2:
                pdf = create_pdf(result)

                if pdf:
                    st.download_button(
                        "📄 Tải PDF",
                        data=pdf,
                        file_name="phieu_tinh_tien_gui.pdf",
                        mime="application/pdf",
                        use_container_width=True
                    )
                else:
                    st.warning("Không thể tạo PDF. Kiểm tra thư viện reportlab.")

            st.info(
                "Lưu ý: Tổng nhận tại ngày đáo hạn phụ thuộc phương thức "
                "trả lãi. Với trả lãi định kỳ, tiền lãi đã được chi trả "
                "theo từng kỳ và không cộng vào khoản nhận cuối kỳ."
            )

        else:
            st.markdown("""
            <div class="info-box">
            <b>Chào mừng bạn đến với Smart Deposit!</b><br><br>
            Nhập thông tin tiền gửi ở bên trái và nhấn
            <b>TÍNH TOÁN TIỀN GỬI</b> để xem:
            <ul>
                <li>Tiền lãi dự kiến.</li>
                <li>Tổng tiền gốc và lãi.</li>
                <li>Ngày đáo hạn.</li>
                <li>Lịch trả lãi chi tiết.</li>
                <li>Phiếu tính tiền gửi có thể xuất file.</li>
            </ul>
            </div>
            """, unsafe_allow_html=True)


# ============================================================
# TAB 3: SO SÁNH KỲ HẠN
# ============================================================

with tabs[2]:

    st.markdown("### 📈 So sánh lợi nhuận các kỳ hạn")

    st.caption(
        "Công cụ giúp khách hàng lựa chọn kỳ hạn có mức sinh lời phù hợp."
    )

    compare_principal = st.number_input(
        "Số tiền muốn so sánh (VND)",
        min_value=100000,
        value=100000000,
        step=1000000,
        key="compare_principal"
    )

    compare_date = st.date_input(
        "Ngày gửi dự kiến",
        value=date.today(),
        key="compare_date"
    )

    compare_terms = st.multiselect(
        "Chọn các kỳ hạn muốn so sánh",
        list(st.session_state.rates.keys()),
        default=[
            x for x in ["1 tháng", "3 tháng", "6 tháng", "12 tháng", "24 tháng"]
            if x in st.session_state.rates
        ]
    )

    if compare_terms:

        comparison = []

        for selected_term in compare_terms:

            if selected_term == "Không kỳ hạn":
                months = 1
            else:
                months = int(selected_term.split()[0])

            maturity = add_months(compare_date, months)

            selected_rate = st.session_state.rates[selected_term]

            interest = calculate_interest(
                compare_principal,
                selected_rate,
                compare_date,
                maturity,
                convention
            )

            comparison.append({
                "Kỳ hạn": selected_term,
                "Lãi suất (%/năm)": selected_rate,
                "Số ngày": (maturity - compare_date).days,
                "Tiền gốc": compare_principal,
                "Tiền lãi": interest,
                "Tổng nhận": compare_principal + interest,
                "Ngày đáo hạn": format_date(maturity)
            })

        comparison_df = pd.DataFrame(comparison)

        best = comparison_df.loc[
            comparison_df["Tiền lãi"].idxmax()
        ]

        st.success(
            f"Kỳ hạn có tiền lãi cao nhất trong các lựa chọn: "
            f"{best['Kỳ hạn']} – {money(best['Tiền lãi'])}"
        )

        st.dataframe(
            comparison_df.style.format({
                "Lãi suất (%/năm)": "{:.2f}%",
                "Tiền gốc": "{:,.0f} đ",
                "Tiền lãi": "{:,.0f} đ",
                "Tổng nhận": "{:,.0f} đ"
            }),
            use_container_width=True,
            hide_index=True
        )

        fig = px.bar(
            comparison_df,
            x="Kỳ hạn",
            y="Tiền lãi",
            color="Kỳ hạn",
            text_auto=".3s",
            title="So sánh tiền lãi theo kỳ hạn"
        )

        fig.update_layout(
            showlegend=False,
            height=400,
            yaxis_title="Tiền lãi (VND)"
        )

        st.plotly_chart(fig, use_container_width=True)

        excel = create_excel({
            "So sanh ky han": comparison_df
        })

        st.download_button(
            "📥 Xuất bảng so sánh Excel",
            data=excel,
            file_name="so_sanh_ky_han.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )

    else:
        st.info("Hãy chọn ít nhất một kỳ hạn để so sánh.")


# ============================================================
# TAB 4: RÚT TRƯỚC HẠN
# ============================================================

with tabs[3]:

    st.markdown("### 💸 Mô phỏng rút tiền trước hạn")

    st.caption(
        "Giúp khách hàng biết số tiền lãi có thể bị giảm khi rút trước hạn."
    )

    c1, c2 = st.columns(2)

    with c1:

        early_principal = st.number_input(
            "Số tiền gửi ban đầu (VND)",
            min_value=100000,
            value=100000000,
            step=1000000,
            key="early_principal"
        )

        original_rate = st.number_input(
            "Lãi suất ban đầu (%/năm)",
            min_value=0.0,
            value=5.0,
            step=0.05,
            key="original_rate"
        )

        start_early = st.date_input(
            "Ngày gửi",
            value=date.today() - timedelta(days=90),
            key="start_early"
        )

        original_term = st.selectbox(
            "Kỳ hạn ban đầu",
            [1, 2, 3, 6, 9, 12, 15, 18, 24, 36],
            index=5,
            format_func=lambda x: f"{x} tháng",
            key="original_term"
        )

    with c2:

        withdrawal_date = st.date_input(
            "Ngày dự kiến rút",
            value=date.today(),
            key="withdrawal_date"
        )

        penalty_rate = st.number_input(
            "Lãi suất rút trước hạn (%/năm)",
            min_value=0.0,
            max_value=10.0,
            value=0.2,
            step=0.05,
            key="penalty_rate"
        )

        tax_early = st.number_input(
            "Thuế khấu trừ (% nếu áp dụng)",
            min_value=0.0,
            max_value=100.0,
            value=0.0,
            step=0.5,
            key="tax_early"
        )

    original_maturity = add_months(start_early, original_term)

    if withdrawal_date <= start_early:
        st.error("Ngày rút phải sau ngày gửi.")
    elif withdrawal_date >= original_maturity:
        st.info(
            "Ngày rút đã đến hoặc sau ngày đáo hạn. "
            "Không còn là trường hợp rút trước hạn."
        )
    else:

        elapsed_days = (withdrawal_date - start_early).days

        original_interest = calculate_interest(
            early_principal,
            original_rate,
            start_early,
            withdrawal_date,
            convention
        )

        early_interest = calculate_interest(
            early_principal,
            penalty_rate,
            start_early,
            withdrawal_date,
            convention
        )

        lost_interest = original_interest - early_interest

        actual_interest = early_interest * (1 - tax_early / 100)

        early_total = early_principal + actual_interest

        col_a, col_b, col_c = st.columns(3)

        col_a.metric(
            "Số ngày thực gửi",
            f"{elapsed_days} ngày"
        )

        col_b.metric(
            "Lãi nếu giữ theo lãi suất ban đầu",
            money(original_interest)
        )

        col_c.metric(
            "Lãi khi rút trước hạn",
            money(early_interest)
        )

        st.divider()

        st.markdown("#### Kết quả mô phỏng")

        r1, r2 = st.columns(2)

        with r1:
            st.metric(
                "Tiền lãi bị giảm",
                money(lost_interest),
                delta=f"-{percent(lost_interest / original_interest * 100)}"
                if original_interest > 0 else None,
                delta_color="inverse"
            )

        with r2:
            st.metric(
                "Tổng tiền dự kiến nhận",
                money(early_total)
            )

        st.markdown(
            f"""
            <div class="warning-box">
            <b>Khuyến nghị:</b><br>
            Nếu rút tiền vào ngày {format_date(withdrawal_date)},
            khách hàng dự kiến nhận {money(early_total)}.
            Khoản lãi bị giảm khoảng {money(lost_interest)}
            so với lãi tính theo mức lãi suất ban đầu cho thời gian đã gửi.
            </div>
            """,
            unsafe_allow_html=True
        )

        st.caption(
            "Mô phỏng giả định toàn bộ khoản tiền được rút trước hạn. "
            "Lãi suất thực tế và cách xử lý rút trước hạn phải tuân theo "
            "hợp đồng, quy định ngân hàng và pháp luật hiện hành."
        )


# ============================================================
# TAB 5: LỊCH SỬ GIAO DỊCH
# ============================================================

with tabs[4]:

    st.markdown("### 📋 Quản lý lịch sử tính tiền gửi")

    history = st.session_state.history

    if history:

        df_history = pd.DataFrame(history)

        search = st.text_input(
            "🔍 Tìm theo mã giao dịch hoặc tên khách hàng",
            placeholder="Nhập từ khóa..."
        )

        if search:
            filtered = df_history[
                df_history["Mã giao dịch"].astype(str).str.contains(
                    search, case=False, na=False
                ) |
                df_history["Khách hàng"].astype(str).str.contains(
                    search, case=False, na=False
                )
            ]
        else:
            filtered = df_history

        st.dataframe(
            filtered,
            use_container_width=True,
            hide_index=True
        )

        st.markdown("#### 📊 Thống kê lịch sử")

        a, b, c = st.columns(3)

        a.metric("Số giao dịch", len(filtered))

        b.metric(
            "Tổng tiền gửi",
            money(filtered["Tiền gửi"].sum())
        )

        c.metric(
            "Tổng lãi dự kiến",
            money(filtered["Tiền lãi"].sum())
        )

        excel = create_excel({
            "Lich su giao dich": filtered
        })

        st.download_button(
            "📥 Xuất toàn bộ lịch sử Excel",
            data=excel,
            file_name="lich_su_tien_gui.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )

        if role == "Quản trị viên":

            st.divider()

            if st.checkbox("Tôi xác nhận muốn xóa toàn bộ lịch sử"):
                if st.button(
                    "🗑️ Xóa lịch sử",
                    type="secondary"
                ):
                    st.session_state.history = []
                    st.session_state.transaction_result = None
                    st.rerun()

    else:
        st.info(
            "Chưa có dữ liệu. Hãy thực hiện tính toán tiền gửi "
            "để tạo lịch sử giao dịch."
        )


# ============================================================
# TAB 6: QUẢN LÝ LÃI SUẤT
# ============================================================

with tabs[5]:

    st.markdown("### ⚙️ Quản lý biểu lãi suất ngân hàng")

    if role not in ["Nhân viên ngân hàng", "Quản trị viên"]:
        st.warning(
            "Chức năng này dành cho nhân viên ngân hàng "
            "hoặc quản trị viên."
        )

    else:

        st.markdown("""
        <div class="info-box">
        <b>Hướng dẫn:</b> Cập nhật mức lãi suất áp dụng cho từng kỳ hạn.
        Lãi suất sau khi lưu sẽ được sử dụng trong công cụ tính tiền gửi
        và so sánh kỳ hạn.
        </div>
        """, unsafe_allow_html=True)

        rates_df = pd.DataFrame([
            {
                "Kỳ hạn": k,
                "Lãi suất (%/năm)": v
            }
            for k, v in st.session_state.rates.items()
        ])

        edited_rates = st.data_editor(
            rates_df,
            use_container_width=True,
            hide_index=True,
            num_rows="dynamic",
            column_config={
                "Kỳ hạn": st.column_config.TextColumn(
                    "Kỳ hạn",
                    required=True
                ),
                "Lãi suất (%/năm)": st.column_config.NumberColumn(
                    "Lãi suất (%/năm)",
                    min_value=0.0,
                    max_value=30.0,
                    step=0.05,
                    format="%.2f%%",
                    required=True
                )
            },
            key="rate_editor"
        )

        if st.button(
            "💾 LƯU BIỂU LÃI SUẤT",
            type="primary"
        ):

            try:
                new_rates = {}

                for _, row in edited_rates.iterrows():
                    name = str(row["Kỳ hạn"]).strip()
                    value = float(row["Lãi suất (%/năm)"])

                    if not name or not math.isfinite(value):
                        raise ValueError("Dữ liệu không hợp lệ.")

                    if value < 0 or value > 30:
                        raise ValueError("Lãi suất phải từ 0 đến 30%.")

                    if name in new_rates:
                        raise ValueError("Kỳ hạn bị trùng.")

                    new_rates[name] = value

                if not new_rates:
                    raise ValueError("Biểu lãi suất không được để trống.")

                st.session_state.rates = new_rates

                st.success("Đã cập nhật biểu lãi suất thành công!")
                st.rerun()

            except Exception as e:
                st.error(f"Không thể lưu: {e}")

        st.divider()

        st.markdown("#### 📥 Tải biểu lãi suất")

        rate_export = pd.DataFrame([
            {
                "Kỳ hạn": k,
                "Lãi suất (%/năm)": v
            }
            for k, v in st.session_state.rates.items()
        ])

        excel_rates = create_excel({
            "Bieu lai suat": rate_export
        })

        st.download_button(
            "Tải biểu lãi suất Excel",
            data=excel_rates,
            file_name="bieu_lai_suat.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )


# ============================================================
# 7. FOOTER
# ============================================================

st.divider()

st.markdown("""
<div style="text-align:center;color:#64748b;padding:15px">
    <b>🏦 SMART DEPOSIT</b><br>
    Hệ thống tính toán tiền gửi ngân hàng thông minh<br>
    <small>
    Phiên bản 1.0 | Công cụ mô phỏng và hỗ trợ tính toán.<br>
    Không thay thế hệ thống giao dịch, hợp đồng tiền gửi
    hoặc biểu lãi suất chính thức của ngân hàng.
    </small>
</div>
""", unsafe_allow_html=True)
