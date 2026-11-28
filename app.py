
import streamlit as st
import pandas as pd
import calendar
import math
import io
import unicodedata
from datetime import date, datetime, timedelta

# =========================================================
# 1. CẤU HÌNH ỨNG DỤNG
# =========================================================

st.set_page_config(
    page_title="SMART DEPOSIT - Ngân hàng thông minh",
    page_icon="🏦",
    layout="wide",
    initial_sidebar_state="expanded"
)

# =========================================================
# 2. GIAO DIỆN
# =========================================================

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Be+Vietnam+Pro:wght@400;500;600;700;800&display=swap');

html, body, [class*="css"] {
    font-family: 'Be Vietnam Pro', sans-serif;
}

.stApp {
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
    font-weight: 800;
}

.hero p {
    color: #e0ecfa;
    margin-bottom: 5px;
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
    color: #15365e;
    font-size: 20px;
    font-weight: 700;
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
# 3. HÀM TIỆN ÍCH
# =========================================================

def money(value):
    return f"{value:,.0f} đ".replace(",", ".")


def fmt_date(value):
    return value.strftime("%d/%m/%Y")


def fmt_percent(value):
    return f"{value:.2f}%"


def add_months(start_date, months):
    """Cộng tháng, tự xử lý tháng có số ngày khác nhau."""

    month_index = start_date.month - 1 + months
    year = start_date.year + month_index // 12
    month = month_index % 12 + 1

    day = min(
        start_date.day,
        calendar.monthrange(year, month)[1]
    )

    return date(year, month, day)


def get_months(term):
    if term == "Không kỳ hạn":
        return 0

    try:
        return int(term.split()[0])
    except (ValueError, IndexError):
        raise ValueError("Kỳ hạn không hợp lệ.")


def get_maturity(start_date, term):
    months = get_months(term)

    if months == 0:
        return start_date + timedelta(days=30)

    return add_months(start_date, months)


def calculate_interest(principal, rate, start_date, end_date):
    """
    Công thức Actual/365:
    Lãi = Gốc x Lãi suất năm x Số ngày / 365
    """

    days = (end_date - start_date).days

    if days <= 0:
        return 0

    return principal * rate / 100 * days / 365


def build_schedule(
    principal,
    rate,
    start_date,
    maturity_date,
    payment_method,
    tax_rate
):
    """Tạo bảng lịch trả lãi."""

    schedule = []

    if payment_method == "Đầu kỳ":
        interest = calculate_interest(
            principal, rate, start_date, maturity_date
        )

        schedule.append({
            "Kỳ": 1,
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
            "Kỳ": index,
            "Ngày trả lãi": fmt_date(payment_date),
            "Số ngày": (payment_date - previous_date).days,
            "Lãi trước thuế": interest,
            "Thuế": tax,
            "Lãi thực nhận": interest - tax
        })

        previous_date = payment_date

    return schedule


def to_dataframe(data):
    return pd.DataFrame(data)


def make_excel(sheets):
    """Tạo Excel nếu môi trường đã cài openpyxl."""

    try:
        output = io.BytesIO()

        with pd.ExcelWriter(
            output,
            engine="openpyxl"
        ) as writer:

            for name, df in sheets.items():
                df.to_excel(
                    writer,
                    sheet_name=name[:31],
                    index=False
                )

        output.seek(0)
        return output.getvalue()

    except ImportError:
        return None

    except Exception as error:
        st.error(f"Lỗi tạo Excel: {error}")
        return None


def make_pdf(result):
    """Tạo phiếu PDF nếu đã cài reportlab."""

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

        def remove_accents(text):
            text = str(text)
            text = unicodedata.normalize("NFD", text)
            return "".join(
                char for char in text
                if unicodedata.category(char) != "Mn"
            )

        output = io.BytesIO()

        doc = SimpleDocTemplate(
            output,
            pagesize=A4,
            rightMargin=35,
            leftMargin=35,
            topMargin=40,
            bottomMargin=40
        )

        styles = getSampleStyleSheet()
        styles["Title"].alignment = TA_CENTER

        rows = [
            ["THONG TIN", "GIA TRI"],
            ["Ma giao dich", result["Mã giao dịch"]],
            ["Khach hang", result["Khách hàng"]],
            ["CCCD/Ma KH", result["CCCD/Mã KH"]],
            ["So dien thoai", result["Số điện thoại"]],
            ["So tien gui", money(result["Tiền gửi"])],
            ["Ky han", result["Kỳ hạn"]],
            ["Lai suat", fmt_percent(result["Lãi suất"])],
            ["Ngay gui", result["Ngày gửi"]],
            ["Ngay dao han", result["Ngày đáo hạn"]],
            ["So ngay gui", str(result["Số ngày"])],
            ["Phuong thuc tra lai", result["Phương thức trả lãi"]],
            ["Tien lai", money(result["Tiền lãi"])],
            ["Tien thue", money(result["Thuế"])],
            ["Lai thuc nhan", money(result["Lãi thực nhận"])],
            ["Tong dong tien nhan", money(result["Tổng dòng tiền nhận"])]
        ]

        # Chuyển nội dung sang dạng không dấu để tương thích font PDF mặc định.
        rows = [
            [remove_accents(cell) for cell in row]
            for row in rows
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

        story = [
            Paragraph(
                "SMART DEPOSIT - PHIEU TINH TIEN GUI",
                styles["Title"]
            ),
            Spacer(1, 20),
            table,
            Spacer(1, 20),
            Paragraph(
                "Phieu tinh toan tham khao, khong thay the chung tu "
                "giao dich chinh thuc cua ngan hang.",
                styles["Normal"]
            )
        ]

        doc.build(story)

        output.seek(0)
        return output.getvalue()

    except ImportError:
        return None

    except Exception as error:
        st.error(f"Lỗi tạo PDF: {error}")
        return None


def download_excel_or_csv(df, filename, key):
    """Xuất Excel; nếu thiếu openpyxl thì cho tải CSV."""

    excel = make_excel({"Du lieu": df})

    if excel is not None:
        st.download_button(
            "📊 Tải Excel",
            data=excel,
            file_name=filename + ".xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            key=key
        )
    else:
        st.warning("Thiếu openpyxl. Đang cung cấp file CSV thay thế.")

        st.download_button(
            "📥 Tải CSV",
            data=df.to_csv(index=False).encode("utf-8-sig"),
            file_name=filename + ".csv",
            mime="text/csv",
            key=key + "_csv"
        )


# =========================================================
# 4. KHỞI TẠO DỮ LIỆU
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
# 5. SIDEBAR
# =========================================================

with st.sidebar:

    st.markdown("## 🏦 SMART DEPOSIT")

    st.caption("Hệ thống quản lý tiền gửi thông minh")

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

    st.markdown("### ⚙️ Thông tin hệ thống")

    st.info(
        "Lãi suất đang sử dụng là dữ liệu minh họa. "
        "Hãy cập nhật theo biểu lãi suất chính thức."
    )

    st.caption("Phiên bản 3.0")


# =========================================================
# 6. HEADER
# =========================================================

st.markdown("""
<div class="hero">
    <h1>🏦 SMART DEPOSIT</h1>
    <p>Hệ thống tính toán và quản lý tiền gửi tiết kiệm</p>
    <p>Minh bạch • Chính xác • Thuận tiện • Thân thiện</p>
</div>
""", unsafe_allow_html=True)


# =========================================================
# 7. TẠO CÁC TAB
# =========================================================

tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
    "📊 Tổng quan",
    "🧮 Tính tiền gửi",
    "📈 So sánh kỳ hạn",
    "💸 Rút trước hạn",
    "📋 Lịch sử",
    "⚙️ Quản lý lãi suất"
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
        if total_transactions else 0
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

            chart_data = df[
                ["Mã giao dịch", "Tiền gửi"]
            ].set_index("Mã giao dịch")

            # Sử dụng biểu đồ tích hợp của Streamlit.
            st.bar_chart(
                chart_data,
                use_container_width=True
            )

        else:
            st.info("Chưa có dữ liệu giao dịch.")

    with right:

        st.markdown("#### 💡 Gợi ý tài chính")

        st.markdown("""
        <div class="info-box">
        <b>1. Chia nhỏ khoản tiền gửi</b><br>
        Giúp khách hàng chủ động sử dụng vốn.
        </div>

        <div class="success-box">
        <b>2. Chọn kỳ hạn phù hợp</b><br>
        Cân nhắc giữa lợi nhuận và nhu cầu thanh khoản.
        </div>

        <div class="warning-box">
        <b>3. Chú ý rút trước hạn</b><br>
        Lãi suất áp dụng có thể thay đổi.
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
        st.caption("Chưa có giao dịch nào.")


# =========================================================
# TAB 2 - TÍNH TIỀN GỬI
# =========================================================

with tab2:

    st.markdown("### 🧮 Công cụ tính tiền gửi ngân hàng")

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

            terms = list(st.session_state.rates.keys())

            default_index = (
                terms.index("12 tháng")
                if "12 tháng" in terms else 0
            )

            term = st.selectbox(
                "Kỳ hạn gửi",
                terms,
                index=default_index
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

    # XỬ LÝ KẾT QUẢ
    if submitted:

        try:

            if not transaction_code.strip():
                raise ValueError("Vui lòng nhập mã giao dịch.")

            if deposit_date > date.today():
                raise ValueError("Ngày gửi không được ở tương lai.")

            if principal <= 0:
                raise ValueError("Số tiền gửi phải lớn hơn 0.")

            customer_name = customer_name.strip() or "Khách hàng"

            maturity = get_maturity(deposit_date, term)

            days = (maturity - deposit_date).days

            if days <= 0:
                raise ValueError("Ngày đáo hạn không hợp lệ.")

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

            if payment_method == "Cuối kỳ":
                maturity_payment = principal + net_interest
            else:
                maturity_payment = principal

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

            existing_codes = [
                item["Mã giao dịch"]
                for item in st.session_state.history
            ]

            if result["Mã giao dịch"] not in existing_codes:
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

            st.markdown("#### 📌 Thông tin giao dịch")

            detail = pd.DataFrame({
                "Thông tin": [
                    "Mã giao dịch",
                    "Khách hàng",
                    "CCCD/Mã KH",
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
                detail,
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

            excel_data = make_excel({
                "Thong tin tien gui": pd.DataFrame([result]),
                "Lich tra lai": schedule_df
            })

            if excel_data is not None:

                st.download_button(
                    "📊 Tải Excel",
                    data=excel_data,
                    file_name="tien_gui_ngan_hang.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True
                )

            else:

                st.warning(
                    "Chưa có openpyxl. Bạn có thể cài thư viện "
                    "hoặc tải CSV thay thế."
                )

                st.download_button(
                    "📥 Tải CSV",
                    data=pd.DataFrame([result]).to_csv(
                        index=False
                    ).encode("utf-8-sig"),
                    file_name="tien_gui_ngan_hang.csv",
                    mime="text/csv"
                )

            pdf_data = make_pdf(result)

            if pdf_data is not None:

                st.download_button(
                    "📄 Tải phiếu PDF",
                    data=pdf_data,
                    file_name="phieu_tien_gui.pdf",
                    mime="application/pdf",
                    use_container_width=True
                )

            else:
                st.caption(
                    "Để xuất PDF, cài thêm thư viện reportlab."
                )

            st.info(
                "Với hình thức trả lãi hàng tháng, hàng quý hoặc đầu kỳ, "
                "tiền lãi đã được trả riêng. Vì vậy, tiền nhận tại ngày "
                "đáo hạn chỉ bao gồm tiền gốc."
            )

        else:

            st.markdown("""
            <div class="info-box">
            <b>Chào mừng đến với Smart Deposit!</b><br><br>
            Nhập thông tin bên trái và nhấn nút tính toán để xem:
            <ul>
                <li>Tiền lãi dự kiến.</li>
                <li>Ngày đáo hạn.</li>
                <li>Tổng số tiền nhận.</li>
                <li>Lịch trả lãi chi tiết.</li>
                <li>Phiếu tính tiền gửi.</li>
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
        "Ngày gửi dự kiến",
        value=date.today(),
        key="compare_date"
    )

    compare_terms = st.multiselect(
        "Chọn kỳ hạn muốn so sánh",
        list(st.session_state.rates.keys()),
        default=[
            item for item in [
                "1 tháng", "3 tháng", "6 tháng",
                "12 tháng", "24 tháng"
            ]
            if item in st.session_state.rates
        ]
    )

    if compare_terms:

        comparison = []

        for selected_term in compare_terms:

            maturity = get_maturity(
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
            f"Kỳ hạn có lãi cao nhất trong các lựa chọn: "
            f"{best['Kỳ hạn']} - {money(best['Tiền lãi'])}"
        )

        st.dataframe(
            comparison_df,
            use_container_width=True,
            hide_index=True
        )

        st.markdown("#### Biểu đồ so sánh tiền lãi")

        chart_data = comparison_df[
            ["Kỳ hạn", "Tiền lãi"]
        ].set_index("Kỳ hạn")

        st.bar_chart(
            chart_data,
            use_container_width=True
        )

        excel_data = make_excel({
            "So sanh ky han": comparison_df
        })

        if excel_data:

            st.download_button(
                "📥 Xuất Excel",
                data=excel_data,
                file_name="so_sanh_ky_han.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )

        else:
            st.download_button(
                "📥 Xuất CSV",
                data=comparison_df.to_csv(
                    index=False
                ).encode("utf-8-sig"),
                file_name="so_sanh_ky_han.csv",
                mime="text/csv"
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

    early_maturity = add_months(
        start_early,
        original_term
    )

    if withdrawal_date <= start_early:

        st.error("Ngày rút phải sau ngày gửi.")

    elif withdrawal_date >= early_maturity:

        st.info(
            "Ngày rút đã đến hoặc sau ngày đáo hạn. "
            "Đây không phải trường hợp rút trước hạn."
        )

    else:

        elapsed_days = (
            withdrawal_date - start_early
        ).days

        original_interest = calculate_interest(
            early_principal,
            original_rate,
            start_early,
            withdrawal_date
        )

        early_interest = calculate_interest(
            early_principal,
            penalty_rate,
            start_early,
            withdrawal_date
        )

        lost_interest = max(
            0,
            original_interest - early_interest
        )

        net_early_interest = (
            early_interest * (1 - tax_early / 100)
        )

        received = early_principal + net_early_interest

        a, b, c = st.columns(3)

        a.metric(
            "Số ngày thực gửi",
            f"{elapsed_days} ngày"
        )

        b.metric(
            "Lãi theo lãi suất ban đầu",
            money(original_interest)
        )

        c.metric(
            "Lãi khi rút trước hạn",
            money(early_interest)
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
            "Mô phỏng rút toàn bộ tiền trước hạn. "
            "Lãi suất thực tế phụ thuộc quy định ngân hàng "
            "và điều khoản hợp đồng tiền gửi."
        )


# =========================================================
# TAB 5 - LỊCH SỬ GIAO DỊCH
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
            "Tổng tiền lãi",
            money(filtered_df["Tiền lãi"].sum())
        )

        excel_data = make_excel({
            "Lich su giao dich": filtered_df
        })

        if excel_data:

            st.download_button(
                "📥 Tải lịch sử Excel",
                data=excel_data,
                file_name="lich_su_giao_dich.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )

        else:

            st.download_button(
                "📥 Tải lịch sử CSV",
                data=filtered_df.to_csv(
                    index=False
                ).encode("utf-8-sig"),
                file_name="lich_su_giao_dich.csv",
                mime="text/csv"
            )

        if role == "Quản trị viên":

            st.divider()

            confirm_delete = st.checkbox(
                "Tôi xác nhận muốn xóa toàn bộ lịch sử."
            )

            if st.button(
                "🗑️ Xóa lịch sử",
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

    st.markdown("### ⚙️ Quản lý biểu lãi suất ngân hàng")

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
        Cập nhật lãi suất theo từng kỳ hạn.
        Các thay đổi sẽ được áp dụng trong công cụ tính toán
        và so sánh kỳ hạn.
        </div>
        """, unsafe_allow_html=True)

        st.markdown("#### Biểu lãi suất hiện tại")

        rates_df = pd.DataFrame([
            {
                "Kỳ hạn": key,
                "Lãi suất (%/năm)": value
            }
            for key, value in st.session_state.rates.items()
        ])

        st.dataframe(
            rates_df,
            use_container_width=True,
            hide_index=True
        )

        st.divider()

        st.markdown("#### Cập nhật lãi suất")

        rate_terms = list(st.session_state.rates.keys())

        selected_rate_term = st.selectbox(
            "Chọn kỳ hạn cần cập nhật",
            rate_terms,
            key="selected_rate_term"
        )

        new_rate = st.number_input(
            "Lãi suất mới (%/năm)",
            min_value=0.0,
            max_value=30.0,
            value=float(
                st.session_state.rates[selected_rate_term]
            ),
            step=0.05,
            format="%.2f",
            key="new_rate_value"
        )

        if st.button(
            "💾 CẬP NHẬT LÃI SUẤT",
            type="primary"
        ):

            if math.isfinite(new_rate) and 0 <= new_rate <= 30:

                st.session_state.rates[selected_rate_term] = float(
                    new_rate
                )

                st.success("Cập nhật lãi suất thành công!")

                st.rerun()

            else:
                st.error("Lãi suất không hợp lệ.")

        st.divider()

        st.markdown("#### Thêm kỳ hạn mới")

        new_term_name = st.text_input(
            "Tên kỳ hạn",
            placeholder="Ví dụ: 48 tháng"
        )

        new_term_rate = st.number_input(
            "Lãi suất kỳ hạn mới (%/năm)",
            min_value=0.0,
            max_value=30.0,
            value=5.5,
            step=0.05,
            key="add_term_rate"
        )

        if st.button("➕ THÊM KỲ HẠN"):

            try:

                name = new_term_name.strip()

                if not name:
                    raise ValueError("Vui lòng nhập tên kỳ hạn.")

                if name in st.session_state.rates:
                    raise ValueError("Kỳ hạn đã tồn tại.")

                if name != "Không kỳ hạn":
                    months = get_months(name)

                    if months <= 0:
                        raise ValueError("Kỳ hạn không hợp lệ.")

                st.session_state.rates[name] = float(
                    new_term_rate
                )

                st.success("Đã thêm kỳ hạn thành công!")

                st.rerun()

            except Exception as error:

                st.error(str(error))

        st.divider()

        st.markdown("#### Xuất biểu lãi suất")

        current_rates = pd.DataFrame([
            {
                "Kỳ hạn": key,
                "Lãi suất (%/năm)": value
            }
            for key, value in st.session_state.rates.items()
        ])

        excel_data = make_excel({
            "Bieu lai suat": current_rates
        })

        if excel_data:

            st.download_button(
                "📥 Tải biểu lãi suất Excel",
                data=excel_data,
                file_name="bieu_lai_suat.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )

        else:

            st.download_button(
                "📥 Tải biểu lãi suất CSV",
                data=current_rates.to_csv(
                    index=False
                ).encode("utf-8-sig"),
                file_name="bieu_lai_suat.csv",
                mime="text/csv"
            )


# =========================================================
# 8. FOOTER
# =========================================================

st.divider()

st.markdown("""
<div style="text-align:center;color:#64748b;padding:15px">
    <b>🏦 SMART DEPOSIT</b><br>
    Hệ thống tính toán tiền gửi ngân hàng thông minh<br>
    <small>
    Phiên bản 3.0 | 2026<br>
    Công cụ mô phỏng, không thay thế hệ thống giao dịch
    chính thức của ngân hàng.
    </small>
</div>
""", unsafe_allow_html=True)

