
import streamlit as st
import pandas as pd
import plotly.express as px
import calendar
import math
from datetime import date, datetime, timedelta
from io import BytesIO

# =========================================================
# 1. CẤU HÌNH
# =========================================================

st.set_page_config(
    page_title="SMART DEPOSIT - Quản lý tiền gửi",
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

.stApp {
    background: #f5f7fb;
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
    font-weight: 800;
}

.hero p {
    color: #e0ecfa;
    margin-bottom: 0;
}

.info-box {
    background: #eaf3ff;
    border-left: 4px solid #2678c8;
    padding: 15px;
    border-radius: 8px;
    margin: 10px 0;
}

.success-box {
    background: #e9f8f0;
    border-left: 4px solid #15965b;
    padding: 18px;
    border-radius: 8px;
    margin: 10px 0;
}

.warning-box {
    background: #fff6e5;
    border-left: 4px solid #e8a32a;
    padding: 15px;
    border-radius: 8px;
    margin: 10px 0;
}

.result-number {
    font-size: 28px;
    font-weight: 800;
    color: #087443;
}

.section-title {
    font-size: 19px;
    font-weight: 700;
    color: #15365e;
    margin-top: 10px;
    margin-bottom: 12px;
}

div[data-testid="stMetric"] {
    background: white;
    border: 1px solid #e7ebf2;
    padding: 12px;
    border-radius: 10px;
}

.stButton button {
    border-radius: 8px;
    font-weight: 600;
}

footer {
    visibility: hidden;
}
</style>
""", unsafe_allow_html=True)


# =========================================================
# 2. CÁC HÀM TIỆN ÍCH
# =========================================================

def money(value):
    return f"{value:,.0f} đ".replace(",", ".")


def fmt_date(value):
    return value.strftime("%d/%m/%Y")


def fmt_percent(value):
    return f"{value:.2f}%"


def add_months(start_date, months):
    """
    Cộng tháng và xử lý trường hợp tháng mới ít ngày hơn.
    Ví dụ: 31/01 + 1 tháng = 28/02 hoặc 29/02.
    """
    month_index = start_date.month - 1 + months
    year = start_date.year + month_index // 12
    month = month_index % 12 + 1

    day = min(
        start_date.day,
        calendar.monthrange(year, month)[1]
    )

    return date(year, month, day)


def get_term_months(term):
    if term == "Không kỳ hạn":
        return 0

    try:
        return int(term.split()[0])
    except (ValueError, IndexError):
        raise ValueError("Kỳ hạn không hợp lệ.")


def get_maturity_date(start_date, term):
    months = get_term_months(term)

    if months == 0:
        return start_date + timedelta(days=30)

    return add_months(start_date, months)


def calculate_interest(principal, rate, start_date, end_date):
    """
    Công thức:
    Tiền lãi = Tiền gốc x Lãi suất năm x Số ngày / 365
    """
    days = (end_date - start_date).days

    if days <= 0:
        return 0

    return principal * (rate / 100) * days / 365


def build_schedule(
    principal,
    rate,
    start_date,
    maturity_date,
    payment_method,
    tax_rate
):
    """
    Tạo lịch trả lãi dự kiến.
    Hàng tháng: mỗi kỳ một tháng.
    Hàng quý: mỗi kỳ ba tháng.
    Cuối kỳ: trả một lần khi đáo hạn.
    Đầu kỳ: trả lãi ngay ngày gửi.
    """

    schedule = []

    if payment_method == "Đầu kỳ":
        interest = calculate_interest(
            principal, rate, start_date, maturity_date
        )

        schedule.append({
            "Kỳ trả lãi": 1,
            "Ngày trả lãi": fmt_date(start_date),
            "Số ngày": (maturity_date - start_date).days,
            "Lãi trước thuế": interest,
            "Thuế": interest * tax_rate / 100,
            "Lãi thực nhận": interest * (1 - tax_rate / 100)
        })

        return schedule

    if payment_method == "Cuối kỳ":
        intervals = [maturity_date]

    else:
        interval = 1 if payment_method == "Hàng tháng" else 3

        intervals = []
        current = start_date

        while current < maturity_date:
            next_date = min(
                add_months(current, interval),
                maturity_date
            )

            intervals.append(next_date)
            current = next_date

    previous_date = start_date

    for index, payment_date in enumerate(intervals, start=1):
        interest = calculate_interest(
            principal,
            rate,
            previous_date,
            payment_date
        )

        tax = interest * tax_rate / 100

        schedule.append({
            "Kỳ trả lãi": index,
            "Ngày trả lãi": fmt_date(payment_date),
            "Số ngày": (payment_date - previous_date).days,
            "Lãi trước thuế": interest,
            "Thuế": tax,
            "Lãi thực nhận": interest - tax
        })

        previous_date = payment_date

    return schedule


def make_excel(sheets):
    output = BytesIO()

    with pd.ExcelWriter(
        output,
        engine="openpyxl"
    ) as writer:

        for sheet_name, dataframe in sheets.items():
            dataframe.to_excel(
                writer,
                sheet_name=sheet_name[:31],
                index=False
            )

    output.seek(0)
    return output.getvalue()


def make_pdf(result):
    """
    Xuất PDF bằng font mặc định để tránh lỗi font
    trên các máy không có font tiếng Việt.
    Nội dung PDF sử dụng tiếng Việt không dấu.
    """
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib import colors
        from reportlab.platypus import (
            SimpleDocTemplate,
            Paragraph,
            Spacer,
            Table,
            TableStyle
        )
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib.enums import TA_CENTER

        output = BytesIO()

        document = SimpleDocTemplate(
            output,
            pagesize=A4,
            rightMargin=35,
            leftMargin=35,
            topMargin=40,
            bottomMargin=40
        )

        styles = getSampleStyleSheet()

        title = styles["Title"]
        title.alignment = TA_CENTER

        story = [
            Paragraph(
                "SMART DEPOSIT - PHIEU TINH TIEN GUI",
                title
            ),
            Spacer(1, 20)
        ]

        rows = [
            ["THONG TIN", "GIA TRI"],
            ["Ma giao dich", str(result["Mã giao dịch"])],
            ["Khach hang", str(result["Khách hàng"])],
            ["CCCD/Ma khach hang", str(result["CCCD/Mã KH"])],
            ["So dien thoai", str(result["Số điện thoại"])],
            ["So tien gui", money(result["Tiền gửi"])],
            ["Ky han", str(result["Kỳ hạn"])],
            ["Lai suat", fmt_percent(result["Lãi suất"])],
            ["Ngay gui", str(result["Ngày gửi"])],
            ["Ngay dao han", str(result["Ngày đáo hạn"])],
            ["So ngay gui", str(result["Số ngày"])],
            ["Phuong thuc tra lai", str(result["Phương thức trả lãi"])],
            ["Tien lai truoc thue", money(result["Tiền lãi"])],
            ["Thue", money(result["Thuế"])],
            ["Tien lai thuc nhan", money(result["Lãi thực nhận"])],
            ["Tong dong tien nhan", money(result["Tổng dòng tiền nhận"])]
        ]

        table = Table(rows, colWidths=[190, 300])

        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#15365e")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("PADDING", (0, 0), (-1, -1), 8),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE")
        ]))

        story.append(table)
        story.append(Spacer(1, 20))

        story.append(Paragraph(
            "Luu y: Day la phieu tinh toan tham khao, "
            "khong phai chung tu giao dich chinh thuc cua ngan hang.",
            styles["Normal"]
        ))

        document.build(story)

        output.seek(0)
        return output.getvalue()

    except Exception as error:
        st.error(f"Lỗi tạo PDF: {error}")
        return None


# =========================================================
# 3. DỮ LIỆU BAN ĐẦU
# =========================================================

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

if "result" not in st.session_state:
    st.session_state.result = None

if "schedule" not in st.session_state:
    st.session_state.schedule = []


# =========================================================
# 4. SIDEBAR
# =========================================================

with st.sidebar:

    st.markdown("## 🏦 SMART DEPOSIT")
    st.caption("Hệ thống tính toán tiền gửi ngân hàng")

    st.divider()

    role = st.selectbox(
        "Vai trò sử dụng",
        [
            "Khách hàng",
            "Nhân viên ngân hàng",
            "Quản trị viên"
        ]
    )

    st.divider()

    st.markdown("### ⚙️ Cấu hình")

    st.info(
        "Lãi suất mặc định là dữ liệu minh họa. "
        "Vui lòng cập nhật biểu lãi suất thực tế "
        "trước khi sử dụng trong nghiệp vụ ngân hàng."
    )

    st.caption("SMART DEPOSIT v2.0")


# =========================================================
# 5. HEADER
# =========================================================

st.markdown("""
<div class="hero">
    <h1>🏦 SMART DEPOSIT</h1>
    <p>Hệ thống tính toán và quản lý tiền gửi tiết kiệm</p>
    <p>Minh bạch • Chính xác • Thuận tiện • Thân thiện</p>
</div>
""", unsafe_allow_html=True)


# =========================================================
# 6. CÁC TAB
# =========================================================

tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
    "📊 Tổng quan",
    "🧮 Tính tiền gửi",
    "📈 So sánh kỳ hạn",
    "💸 Rút trước hạn",
    "📋 Lịch sử",
    "⚙️ Lãi suất"
])


# =========================================================
# TAB 1 - DASHBOARD
# =========================================================

with tab1:

    st.markdown("### 📊 Tổng quan hoạt động")

    history = st.session_state.history

    total_transactions = len(history)

    total_principal = sum(
        item["Tiền gửi"] for item in history
    )

    total_interest = sum(
        item["Tiền lãi"] for item in history
    )

    average_rate = (
        sum(item["Lãi suất"] for item in history) / total_transactions
        if total_transactions > 0 else 0
    )

    c1, c2, c3, c4 = st.columns(4)

    c1.metric("Số giao dịch", total_transactions)
    c2.metric("Tổng tiền gửi", money(total_principal))
    c3.metric("Tổng tiền lãi", money(total_interest))
    c4.metric("Lãi suất bình quân", fmt_percent(average_rate))

    st.divider()

    left, right = st.columns([1.4, 1])

    with left:

        st.markdown("#### 📈 Biểu đồ tiền gửi")

        if history:

            df = pd.DataFrame(history)

            chart = px.bar(
                df,
                x="Mã giao dịch",
                y="Tiền gửi",
                color="Kỳ hạn",
                title="Giá trị tiền gửi theo giao dịch"
            )

            chart.update_layout(height=380)

            st.plotly_chart(
                chart,
                use_container_width=True
            )

        else:
            st.info(
                "Chưa có dữ liệu. Hãy tạo giao dịch đầu tiên."
            )

    with right:

        st.markdown("#### 💡 Gợi ý tài chính")

        st.markdown("""
        <div class="info-box">
        <b>1. Chia nhỏ khoản tiền gửi</b><br>
        Giúp khách hàng chủ động hơn khi cần sử dụng vốn.
        </div>

        <div class="success-box">
        <b>2. Chọn kỳ hạn phù hợp</b><br>
        Cân nhắc giữa lợi nhuận và nhu cầu thanh khoản.
        </div>

        <div class="warning-box">
        <b>3. Chú ý rút trước hạn</b><br>
        Lãi suất áp dụng có thể thay đổi đáng kể.
        </div>
        """, unsafe_allow_html=True)

    st.markdown("#### Giao dịch gần đây")

    if history:

        st.dataframe(
            pd.DataFrame(history).tail(10),
            use_container_width=True,
            hide_index=True
        )

    else:
        st.caption("Chưa có giao dịch nào.")


# =========================================================
# TAB 2 - TÍNH TIỀN GỬI
# =========================================================

with tab2:

    st.markdown("### 🧮 Công cụ tính tiền gửi")

    col1, col2 = st.columns([1, 1])

    with col1:

        st.markdown("#### 1. Thông tin khách hàng")

        with st.form("deposit_form"):

            customer_name = st.text_input(
                "Họ và tên khách hàng",
                placeholder="Nguyễn Văn A"
            )

            customer_id = st.text_input(
                "CCCD / Mã khách hàng",
                placeholder="Nhập mã khách hàng"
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
                step=1000000
            )

            term = st.selectbox(
                "Kỳ hạn gửi",
                list(st.session_state.rates.keys()),
                index=(
                    list(st.session_state.rates.keys()).index("12 tháng")
                    if "12 tháng" in st.session_state.rates else 0
                )
            )

            rate = st.number_input(
                "Lãi suất (%/năm)",
                min_value=0.0,
                max_value=30.0,
                value=float(st.session_state.rates[term]),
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

            tax_rate = st.number_input(
                "Thuế khấu trừ (% nếu áp dụng)",
                min_value=0.0,
                max_value=100.0,
                value=0.0,
                step=0.5
            )

            submitted = st.form_submit_button(
                "🧮 TÍNH TOÁN TIỀN GỬI",
                type="primary",
                use_container_width=True
            )

    # Xử lý tính toán bên ngoài form
    if submitted:

        try:

            if not transaction_code.strip():
                raise ValueError("Vui lòng nhập mã giao dịch.")

            if deposit_date > date.today():
                raise ValueError("Ngày gửi không được ở tương lai.")

            if not customer_name.strip():
                customer_name = "Khách hàng"

            if term == "Không kỳ hạn":
                maturity = deposit_date + timedelta(days=30)
            else:
                maturity = get_maturity_date(deposit_date, term)

            if maturity <= deposit_date:
                raise ValueError("Ngày đáo hạn không hợp lệ.")

            days = (maturity - deposit_date).days

            schedule = build_schedule(
                principal,
                rate,
                deposit_date,
                maturity,
                payment_method,
                tax_rate
            )

            gross_interest = sum(
                item["Lãi trước thuế"] for item in schedule
            )

            total_tax = sum(
                item["Thuế"] for item in schedule
            )

            net_interest = gross_interest - total_tax

            # Số tiền nhận tại ngày đáo hạn
            if payment_method == "Cuối kỳ":
                maturity_payment = principal + net_interest
            else:
                maturity_payment = principal

            # Tổng dòng tiền trong toàn bộ thời gian gửi
            total_cashflow = principal + net_interest

            result = {
                "Mã giao dịch": transaction_code.strip(),
                "Khách hàng": customer_name,
                "CCCD/Mã KH": customer_id,
                "Số điện thoại": phone,
                "Tiền gửi": principal,
                "Kỳ hạn": term,
                "Lãi suất": rate,
                "Ngày gửi": fmt_date(deposit_date),
                "Ngày đáo hạn": fmt_date(maturity),
                "Số ngày": days,
                "Phương thức trả lãi": payment_method,
                "Phương thức đáo hạn": renewal,
                "Tiền lãi": gross_interest,
                "Thuế": total_tax,
                "Lãi thực nhận": net_interest,
                "Tiền nhận khi đáo hạn": maturity_payment,
                "Tổng dòng tiền nhận": total_cashflow
            }

            st.session_state.result = result
            st.session_state.schedule = schedule

            # Không lưu trùng mã giao dịch
            existing_codes = [
                item["Mã giao dịch"]
                for item in st.session_state.history
            ]

            if transaction_code.strip() not in existing_codes:
                st.session_state.history.append(result)

            st.success("Tính toán thành công!")

        except Exception as error:
            st.error(f"Không thể tính toán: {error}")

    with col2:

        st.markdown("#### 📑 Kết quả tính toán")

        result = st.session_state.result

        if result:

            st.metric(
                "Số tiền gốc",
                money(result["Tiền gửi"])
            )

            st.metric(
                "Tổng tiền lãi trước thuế",
                money(result["Tiền lãi"])
            )

            st.metric(
                "Tiền lãi thực nhận",
                money(result["Lãi thực nhận"])
            )

            st.markdown(
                f"""
                <div class="success-box">
                    <div style="color:#166534;font-size:14px">
                        TIỀN NHẬN TẠI NGÀY ĐÁO HẠN
                    </div>
                    <div class="result-number">
                        {money(result["Tiền nhận khi đáo hạn"])}
                    </div>
                    <div style="color:#166534">
                        Ngày đáo hạn: {result["Ngày đáo hạn"]}
                    </div>
                </div>
                """,
                unsafe_allow_html=True
            )

            st.markdown("#### Thông tin giao dịch")

            detail_df = pd.DataFrame({
                "Thông tin": [
                    "Mã giao dịch",
                    "Khách hàng",
                    "CCCD/Mã khách hàng",
                    "Số điện thoại",
                    "Kỳ hạn",
                    "Lãi suất",
                    "Ngày gửi",
                    "Ngày đáo hạn",
                    "Số ngày",
                    "Phương thức trả lãi",
                    "Phương thức đáo hạn",
                    "Tiền thuế",
                    "Tổng dòng tiền nhận"
                ],
                "Giá trị": [
                    result["Mã giao dịch"],
                    result["Khách hàng"],
                    result["CCCD/Mã KH"],
                    result["Số điện thoại"],
                    result["Kỳ hạn"],
                    fmt_percent(result["Lãi suất"]),
                    result["Ngày gửi"],
                    result["Ngày đáo hạn"],
                    result["Số ngày"],
                    result["Phương thức trả lãi"],
                    result["Phương thức đáo hạn"],
                    money(result["Thuế"]),
                    money(result["Tổng dòng tiền nhận"])
                ]
            })

            st.dataframe(
                detail_df,
                use_container_width=True,
                hide_index=True
            )

            st.markdown("#### 📅 Lịch trả lãi")

            schedule_df = pd.DataFrame(
                st.session_state.schedule
            )

            st.dataframe(
                schedule_df,
                use_container_width=True,
                hide_index=True
            )

            st.markdown("#### 📤 Xuất báo cáo")

            download1, download2 = st.columns(2)

            with download1:

                excel_data = make_excel({
                    "Thong tin tien gui": pd.DataFrame([result]),
                    "Lich tra lai": schedule_df
                })

                st.download_button(
                    "📊 Tải Excel",
                    data=excel_data,
                    file_name="tien_gui_ngan_hang.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True
                )

            with download2:

                pdf_data = make_pdf(result)

                if pdf_data:

                    st.download_button(
                        "📄 Tải PDF",
                        data=pdf_data,
                        file_name="phieu_tien_gui.pdf",
                        mime="application/pdf",
                        use_container_width=True
                    )

            st.info(
                "Đối với trả lãi định kỳ hoặc đầu kỳ, tiền lãi "
                "được chi trả riêng. Vì vậy số tiền nhận tại đáo hạn "
                "chỉ bao gồm tiền gốc, không cộng lại khoản lãi "
                "đã trả trước đó."
            )

        else:

            st.markdown("""
            <div class="info-box">
            <b>Chào mừng đến với Smart Deposit!</b><br><br>
            Nhập thông tin ở bên trái để xem:
            <ul>
                <li>Tiền lãi dự kiến.</li>
                <li>Ngày đáo hạn.</li>
                <li>Tổng số tiền nhận.</li>
                <li>Lịch trả lãi chi tiết.</li>
                <li>Phiếu tính tiền gửi Excel và PDF.</li>
            </ul>
            </div>
            """, unsafe_allow_html=True)


# =========================================================
# TAB 3 - SO SÁNH KỲ HẠN
# =========================================================

with tab3:

    st.markdown("### 📈 So sánh lợi nhuận các kỳ hạn")

    compare_principal = st.number_input(
        "Số tiền muốn so sánh (VND)",
        min_value=100000,
        value=100000000,
        step=1000000,
        key="compare_principal"
    )

    compare_date = st.date_input(
        "Ngày bắt đầu gửi",
        value=date.today(),
        key="compare_date"
    )

    compare_terms = st.multiselect(
        "Chọn kỳ hạn",
        list(st.session_state.rates.keys()),
        default=[
            term for term in [
                "1 tháng", "3 tháng", "6 tháng",
                "12 tháng", "24 tháng"
            ]
            if term in st.session_state.rates
        ]
    )

    if compare_terms:

        comparison = []

        for selected_term in compare_terms:

            maturity = get_maturity_date(
                compare_date,
                selected_term
            )

            selected_rate = st.session_state.rates[selected_term]

            interest = calculate_interest(
                compare_principal,
                selected_rate,
                compare_date,
                maturity
            )

            comparison.append({
                "Kỳ hạn": selected_term,
                "Lãi suất (%/năm)": selected_rate,
                "Số ngày": (maturity - compare_date).days,
                "Tiền gốc": compare_principal,
                "Tiền lãi": interest,
                "Tổng nhận": compare_principal + interest,
                "Ngày đáo hạn": fmt_date(maturity)
            })

        comparison_df = pd.DataFrame(comparison)

        best = comparison_df.loc[
            comparison_df["Tiền lãi"].idxmax()
        ]

        st.success(
            f"Kỳ hạn có lãi cao nhất: {best['Kỳ hạn']} "
            f"với {money(best['Tiền lãi'])}"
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
            title="So sánh tiền lãi giữa các kỳ hạn"
        )

        fig.update_layout(height=400)

        st.plotly_chart(
            fig,
            use_container_width=True
        )

        st.download_button(
            "📥 Xuất Excel",
            data=make_excel({
                "So sanh ky han": comparison_df
            }),
            file_name="so_sanh_ky_han.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )

    else:
        st.info("Vui lòng chọn ít nhất một kỳ hạn.")


# =========================================================
# TAB 4 - RÚT TRƯỚC HẠN
# =========================================================

with tab4:

    st.markdown("### 💸 Mô phỏng rút tiền trước hạn")

    left, right = st.columns(2)

    with left:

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

    with right:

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

    maturity_early = add_months(
        start_early,
        original_term
    )

    if withdrawal_date <= start_early:

        st.error("Ngày rút phải sau ngày gửi.")

    elif withdrawal_date >= maturity_early:

        st.info(
            "Ngày rút đã đến hoặc sau ngày đáo hạn. "
            "Đây không phải trường hợp rút trước hạn."
        )

    else:

        elapsed_days = (
            withdrawal_date - start_early
        ).days

        interest_original = calculate_interest(
            early_principal,
            original_rate,
            start_early,
            withdrawal_date
        )

        interest_early = calculate_interest(
            early_principal,
            penalty_rate,
            start_early,
            withdrawal_date
        )

        lost_interest = max(
            0,
            interest_original - interest_early
        )

        net_early_interest = (
            interest_early * (1 - tax_early / 100)
        )

        received = early_principal + net_early_interest

        a, b, c = st.columns(3)

        a.metric("Số ngày đã gửi", f"{elapsed_days} ngày")

        b.metric(
            "Lãi theo lãi suất ban đầu",
            money(interest_original)
        )

        c.metric(
            "Lãi khi rút trước hạn",
            money(interest_early)
        )

        st.divider()

        x, y = st.columns(2)

        x.metric(
            "Tiền lãi bị giảm",
            money(lost_interest)
        )

        y.metric(
            "Tổng tiền dự kiến nhận",
            money(received)
        )

        st.markdown(
            f"""
            <div class="warning-box">
            <b>Thông tin cho khách hàng</b><br>
            Nếu rút vào ngày {fmt_date(withdrawal_date)},
            khách hàng dự kiến nhận {money(received)}.
            <br>
            Phần lãi giảm ước tính: {money(lost_interest)}.
            </div>
            """,
            unsafe_allow_html=True
        )

        st.caption(
            "Đây là mô phỏng rút toàn bộ tiền gửi trước hạn. "
            "Lãi suất thực tế phải căn cứ quy định của ngân hàng "
            "và điều khoản tiền gửi."
        )


# =========================================================
# TAB 5 - LỊCH SỬ
# =========================================================

with tab5:

    st.markdown("### 📋 Lịch sử giao dịch")

    history = st.session_state.history

    if history:

        history_df = pd.DataFrame(history)

        search = st.text_input(
            "🔍 Tìm mã giao dịch hoặc tên khách hàng",
            placeholder="Nhập từ khóa..."
        )

        if search:

            filtered_df = history_df[
                history_df["Mã giao dịch"].astype(str).str.contains(
                    search,
                    case=False,
                    na=False
                )
                |
                history_df["Khách hàng"].astype(str).str.contains(
                    search,
                    case=False,
                    na=False
                )
            ]

        else:

            filtered_df = history_df

        st.dataframe(
            filtered_df,
            use_container_width=True,
            hide_index=True
        )

        a, b, c = st.columns(3)

        a.metric(
            "Số giao dịch",
            len(filtered_df)
        )

        b.metric(
            "Tổng tiền gửi",
            money(filtered_df["Tiền gửi"].sum())
        )

        c.metric(
            "Tổng lãi dự kiến",
            money(filtered_df["Tiền lãi"].sum())
        )

        st.download_button(
            "📥 Xuất lịch sử Excel",
            data=make_excel({
                "Lich su giao dich": filtered_df
            }),
            file_name="lich_su_giao_dich.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )

        if role == "Quản trị viên":

            st.divider()

            confirm_delete = st.checkbox(
                "Tôi xác nhận muốn xóa toàn bộ lịch sử giao dịch."
            )

            if st.button(
                "🗑️ Xóa toàn bộ lịch sử",
                disabled=not confirm_delete
            ):

                st.session_state.history = []
                st.session_state.result = None
                st.session_state.schedule = []

                st.rerun()

    else:

        st.info("Chưa có giao dịch nào được ghi nhận.")


# =========================================================
# TAB 6 - QUẢN LÝ LÃI SUẤT
# =========================================================

with tab6:

    st.markdown("### ⚙️ Quản lý biểu lãi suất")

    if role not in [
        "Nhân viên ngân hàng",
        "Quản trị viên"
    ]:

        st.warning(
            "Chức năng này dành cho nhân viên ngân hàng "
            "và quản trị viên."
        )

    else:

        st.markdown("""
        <div class="info-box">
        Cập nhật biểu lãi suất áp dụng cho từng kỳ hạn.
        Dữ liệu sau khi lưu sẽ được sử dụng trong công cụ tính toán.
        </div>
        """, unsafe_allow_html=True)

        rates_df = pd.DataFrame([
            {
                "Kỳ hạn": key,
                "Lãi suất (%/năm)": value
            }
            for key, value in st.session_state.rates.items()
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

                    if not name:
                        raise ValueError(
                            "Tên kỳ hạn không được để trống."
                        )

                    if not math.isfinite(value):
                        raise ValueError(
                            "Lãi suất không hợp lệ."
                        )

                    if value < 0 or value > 30:
                        raise ValueError(
                            "Lãi suất phải từ 0 đến 30%."
                        )

                    if name in new_rates:
                        raise ValueError(
                            "Tên kỳ hạn không được trùng."
                        )

                    # Kiểm tra định dạng kỳ hạn
                    if name != "Không kỳ hạn":
                        months = get_term_months(name)

                        if months <= 0:
                            raise ValueError(
                                f"Kỳ hạn '{name}' không hợp lệ."
                            )

                    new_rates[name] = value

                if not new_rates:
                    raise ValueError(
                        "Biểu lãi suất không được để trống."
                    )

                st.session_state.rates = new_rates

                st.success(
                    "Cập nhật biểu lãi suất thành công!"
                )

                st.rerun()

            except Exception as error:

                st.error(
                    f"Không thể lưu biểu lãi suất: {error}"
                )

        st.divider()

        current_rates = pd.DataFrame([
            {
                "Kỳ hạn": key,
                "Lãi suất (%/năm)": value
            }
            for key, value in st.session_state.rates.items()
        ])

        st.download_button(
            "📥 Tải biểu lãi suất Excel",
            data=make_excel({
                "Bieu lai suat": current_rates
            }),
            file_name="bieu_lai_suat.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )


# =========================================================
# 7. FOOTER
# =========================================================

st.divider()

st.markdown("""
<div style="text-align:center;color:#64748b;padding:15px">
    <b>🏦 SMART DEPOSIT</b><br>
    Hệ thống tính toán tiền gửi ngân hàng thông minh<br>
    <small>
    Phiên bản 2.0 | 2026<br>
    Công cụ mô phỏng, không thay thế hệ thống giao dịch
    chính thức của ngân hàng.
    </small>
</div>
""", unsafe_allow_html=True)
