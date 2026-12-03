# Gotcha!

Gotcha! giúp người dùng kiểm tra hội thoại tiếng Việt trước khi chuyển tiền. AI phân tích diễn biến của cuộc trò chuyện, chỉ ra tin nhắn liên quan và gợi ý cách xác minh.

**Dùng trực tuyến, không cần tài khoản.** [Mở Gotcha!](https://gotcha-techday-2026.vercel.app/) · [Hướng dẫn TechDay (PDF)](docs/Gotcha-huong-dan-TechDay.pdf)

## Dùng thử

- **Gotcha Web.** Chọn một mẫu hoặc dán hội thoại được phép sử dụng. Ẩn thông tin cá nhân, đánh dấu đồng ý và chọn **Phân tích hội thoại**. Mở bằng chứng trong dòng thời gian để xem tin nhắn nguồn.
- **Đối chiếu ý định thanh toán.** Chọn mẫu **500.000đ → 5.000.000đ**, xác nhận ý định rồi kiểm tra giao dịch. FastAPI dùng quy tắc đối chiếu mục đích, số tiền và người nhận.
- **Integration Sandbox.** Dùng hội thoại giả lập để thử hai trạng thái đồng ý. Nút **@Gotcha · Phân tích riêng tư** chỉ mở sau khi cả hai bên đồng ý. Phiên sandbox và ý định thanh toán được lưu trong bộ nhớ của tiến trình với thời hạn 15 phút.

Bản này nhận văn bản. Chức năng tải tệp đang tắt và ứng dụng không kết nối tài khoản MoMo hay chuyển tiền thật. Trước khi gửi văn bản đến nhà cung cấp AI, hãy che thông tin định danh, số tài khoản và mã xác thực. Dùng kết quả để chọn bước xác minh qua kênh chính thức.

## Chạy trên máy

Dùng Python 3.11 trở lên. Chạy các lệnh từ thư mục gốc của repo. FastAPI phục vụ cả giao diện và API trên cùng cổng.

**Windows PowerShell**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

**macOS hoặc Linux**

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
```

Mở `.env`, điền `GEMINI_API_KEY` của bạn và đặt `GEMINI_MODEL` thành model có hỗ trợ đầu ra JSON Schema mà dự án Gemini của bạn được phép dùng. Cấu hình trên Vercel tại thời điểm nộp dùng `gemini-3.5-flash-lite`. Giữ khóa trên máy chủ hoặc trong `.env` đã được Git bỏ qua.

```powershell
# Windows PowerShell
.\.venv\Scripts\python.exe -m uvicorn ai.api:app --env-file .env --host 127.0.0.1 --port 8000
```

```sh
# macOS hoặc Linux
.venv/bin/python -m uvicorn ai.api:app --env-file .env --host 127.0.0.1 --port 8000
```

[Mở trang local](http://127.0.0.1:8000/) · [OpenAPI local](http://127.0.0.1:8000/docs)

Có thể chỉ định một nhà cung cấp tương thích OpenAI. Khi đó, để trống cả `GEMINI_API_KEY` và `GEMINI_MODEL`, điền `LLM_API_KEY`, `LLM_MODEL` và tùy chọn `LLM_BASE_URL`. Endpoint phải hỗ trợ đầu ra JSON Schema nghiêm ngặt.

## Công nghệ và thư viện mã nguồn mở

Giao diện dùng HTML, CSS và JavaScript thuần. Backend dùng Python và triển khai dưới dạng FastAPI trên Vercel. Mã gọi Gemini từ máy chủ bằng `urllib` trong thư viện chuẩn Python.

| Thành phần | Vai trò | Giấy phép |
| --- | --- | --- |
| FastAPI | Định tuyến API và phục vụ giao diện | MIT |
| Pydantic | Xác thực dữ liệu và định nghĩa schema AI | MIT |
| Uvicorn | Chạy ứng dụng ASGI trên máy | BSD-3-Clause |
| python-dotenv | Nạp cấu hình từ `.env` | BSD-3-Clause |
| pytest | Chạy bộ kiểm thử | MIT |
| HTTPX | Kiểm thử API qua FastAPI TestClient | BSD-3-Clause |

## Tài sản, dữ liệu và công cụ AI

| Tài sản hoặc công cụ | Nguồn và cách sử dụng |
| --- | --- |
| Giao diện và hội thoại mẫu | Mã HTML/CSS/JavaScript và sáu hội thoại giả lập đi kèm sản phẩm. [Thư mục frontend](frontend/) |
| Ảnh minh họa | `hero.webp` tạo bằng OpenAI ImageGen và chuyển sang WebP. [Ảnh và ghi chú nguồn](frontend/README.md) |
| Danh mục kịch bản tham khảo | Các mục do nhóm biên soạn và gắn nguồn từ FTC và MoMo. Hệ thống truy xuất danh mục để bổ sung hướng dẫn xác minh. [Danh mục và URL nguồn](ai/scam_patterns.json) |
| Bộ đánh giá | 200 hội thoại tiếng Việt giả lập trong 100 cặp, gồm 14 ca ban đầu và 186 ca bổ sung với trợ lý AI. Bộ này được giữ riêng cho đánh giá. [Dữ liệu và cách đo](data/README.md) |
| Google Gemini Developer API | Phân tích hội thoại trong sản phẩm và trả về kết quả có cấu trúc. Backend đối chiếu trích dẫn với tin nhắn nguồn rồi áp dụng quy tắc rủi ro. [Mô-đun AI](ai/) |
| OpenAI Codex | Hỗ trợ phát triển, kiểm thử và chuẩn bị tài liệu bàn giao. |

## Kiểm thử và triển khai

Chạy kiểm thử ngoại tuyến bằng Python trong `.venv`. Trên macOS hoặc Linux, thay `.\.venv\Scripts\python.exe` bằng `.venv/bin/python`. Lệnh kiểm tra JavaScript cần Node.js.

```powershell
.\.venv\Scripts\python.exe -m pip install pytest httpx
.\.venv\Scripts\python.exe -m pytest -q
node --check frontend/app.js
```

Trình kiểm tra production dùng dữ liệu giả lập và gửi một yêu cầu phân tích thật đến model đã cấu hình.

```sh
python scripts/smoke_deploy.py https://gotcha-techday-2026.vercel.app
```

Vercel dùng ASGI entry point ở `app.py`, phụ thuộc trong `requirements.txt` và tài nguyên đóng gói theo `vercel.json`. Đặt `GEMINI_API_KEY` và `GEMINI_MODEL` trong môi trường Production khi triển khai. Repo cũng có hướng dẫn Docker và Render. [Cấu hình Vercel](vercel.json) · [Docker và Render](backend/README.md) · [Hợp đồng API](docs/api-contract.md)

## Đóng góp

`main` giữ bản ổn định. `develop` là nhánh tích hợp. Tạo nhánh `feat/*` hoặc `fix/*` từ `develop` và mở pull request về `develop`. [Quy trình đóng góp](CONTRIBUTING.md)
