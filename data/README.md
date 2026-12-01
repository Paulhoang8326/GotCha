# Dữ liệu đánh giá ScamJourney

`eval_cases.json` có 14 tình huống tiếng Việt giả lập, chia thành 7 cặp. Sáu tình huống có dấu hiệu cần xử lý, sáu tình huống lành tính chứa từ ngữ dễ gây nhầm và hai tình huống có dữ kiện mơ hồ. Dữ liệu dùng mô tả ngắn từ góc nhìn người nhận, có vài cặp dùng chung tin cuối để kiểm tra vai trò của ngữ cảnh. Các tình huống được viết riêng cho bộ đánh giá và không lấy từ hội thoại thật.

Mỗi ca có bốn tin nhắn, mốc sớm `m0` sau tin thứ hai và mốc muộn `m1` sau tin thứ tư. Nhãn `expected_actionable` cho biết thông tin đến mốc đó có đủ căn cứ để yêu cầu xác minh hoặc tạm dừng hay chưa. Các mục `expected_evidence` gắn loại dấu hiệu với ID tin nhắn. Nhãn phản ánh bước xử lý cần thiết tại mốc đang xét. Khi mở rộng dữ liệu, giữ cả hai ca cùng cặp và mọi biến thể trong cùng một tập. Giữ bộ này ngoài luồng demo, ví dụ trong prompt và quá trình chỉnh prompt để hạn chế tối ưu theo ca đánh giá.

## Chạy đánh giá

Từ thư mục gốc của repo, chạy lệnh sau khi cài các phụ thuộc Python và cấu hình `LLM_API_KEY`, `LLM_MODEL` trong môi trường. `LLM_BASE_URL` là tùy chọn nếu dùng máy chủ tương thích OpenAI khác.

```shell
python -m ai.evaluate
```

Nếu đã lưu cấu hình vào `.env` như hướng dẫn trong README, chạy `python -m ai.evaluate --env-file .env`.

Lệnh mặc định gửi 56 yêu cầu đến model đã cấu hình và in báo cáo JSON. `--cases` cho phép chọn tệp khác cùng định dạng. Hai chế độ dùng cùng provider, prompt, kiểm tra bằng chứng và bộ quy tắc rủi ro. `latest` chỉ nhận tin kết thúc mốc. `prefix` nhận tất cả các tin đến mốc đó.

- `coverage` ghi số lượt phân tích thành công trên tổng số lượt dự kiến. `errors` đếm lỗi theo loại.
- `actionable_recall` ghi số mốc đáng cảnh báo nhận đúng mức `verify` hoặc `pause`. `false_alert_rate` ghi số mốc chưa đủ căn cứ mà hệ thống vẫn cảnh báo trong tất cả các mốc không có nhãn cảnh báo. Hai chỉ số chỉ tính trên lượt phân tích thành công.
- `hard_negative_false_alert_rate` và `hard_negative_pause_rate` cho biết hệ thống cảnh báo hoặc tạm dừng bao nhiêu mốc thuộc nhóm lành tính dễ gây nhầm.
- `exact_citations` đếm số trích dẫn có văn bản khớp nguyên văn với tin nhắn đã cung cấp cho lượt phân tích. `gold_evidence_matches` đếm số cặp tin nhắn và loại dấu hiệu chuẩn được trích khớp trong các lượt thành công. Hai chỉ số đo những phần khác nhau của chất lượng bằng chứng.
- `comparison` so sánh dự đoán ở các mốc mà cả hai chế độ đều cho kết quả. Một chỉ số `0/0` có nghĩa là không có lượt phù hợp để tính.

Trình chạy trả mã thoát `0` khi đủ lượt thành công, `1` khi có lỗi provider trong lúc chạy và `2` khi dữ liệu hoặc cấu hình chặn việc khởi chạy. Trạng thái `no_successful_calls` cho biết cả đợt chạy chưa thu được kết quả từ model. Bộ dữ liệu nhỏ này phục vụ so sánh hai chế độ trong phạm vi các tình huống đã viết.

## Kiểm tra ngoại tuyến

```shell
python -m pytest tests/test_evaluate.py -q
```

Các bài test dùng provider giả lập để kiểm tra chia mốc, điểm bằng chứng, mẫu số và xử lý lỗi. Kết quả test ngoại tuyến kiểm tra logic đo lường. Điểm của model cần một lượt gọi provider thật.
