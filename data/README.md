# Dữ liệu đánh giá ScamJourney

`eval_cases.json` gồm 200 hội thoại tiếng Việt giả lập trong 100 cặp đối chiếu. Bộ này giữ 14 ca ban đầu và bổ sung 186 ca do trợ lý AI soạn riêng cho ScamJourney. Nội dung mô tả tình huống từ góc nhìn người nhận hoặc người hỗ trợ và dùng dữ liệu hư cấu.

| Nhóm | Số ca | Ý nghĩa |
|---|---:|---|
| `contextual_risk` | 86 | Đến mốc cuối đã có dấu hiệu cần xác minh hoặc tạm dừng. |
| `hard_negative` | 86 | Có từ ngữ hoặc tình huống dễ gây cảnh báo nhầm, với ngữ cảnh giải thích hợp lý. |
| `ambiguous` | 28 | Dữ kiện hiện có chưa đủ căn cứ để yêu cầu xác minh hoặc tạm dừng theo rubric đánh giá. |

Các chủ đề gồm mua bán và hoàn tiền, thuê nhà, học phí, người thân, cộng đồng, tuyển dụng, hỗ trợ ngân hàng và ví điện tử, nhà cung cấp và thanh toán nội bộ. Nhiều cặp có cùng tin cuối để kiểm tra vai trò của các tin trước đó.

Mỗi ca có bốn tin nhắn, mốc sớm `m0` sau tin thứ hai và mốc muộn `m1` sau tin thứ tư. Nhãn `expected_actionable` cho biết thông tin đến mốc đó có đủ căn cứ để yêu cầu xác minh hoặc tạm dừng hay chưa. Các mục `expected_evidence` gắn loại dấu hiệu với ID tin nhắn. Nhãn phản ánh bước xử lý cần thiết tại mốc đang xét. Khi mở rộng dữ liệu, giữ cả hai ca cùng cặp và mọi biến thể trong cùng một tập. Giữ bộ này ngoài luồng demo, ví dụ trong prompt và quá trình chỉnh prompt để hạn chế tối ưu theo ca đánh giá.

## Chạy đánh giá

Từ thư mục gốc của repo, chạy lệnh sau khi cài các phụ thuộc Python và cấu hình `GEMINI_API_KEY`, `GEMINI_MODEL` trong môi trường. Chế độ tương thích OpenAI cho hội thoại văn bản dùng `LLM_API_KEY`, `LLM_MODEL` và tùy chọn `LLM_BASE_URL`.

```shell
python -m ai.evaluate
```

Nếu đã lưu cấu hình vào `.env` như hướng dẫn trong README, chạy `python -m ai.evaluate --env-file .env`.

Lượt chạy toàn bộ gửi 800 yêu cầu đến model đã cấu hình, gồm hai mốc và hai chế độ mỗi hội thoại. Để kiểm tra nhanh luồng với 5 cặp đầu tiên (40 yêu cầu), dùng `python -m ai.evaluate --env-file .env --max-pairs 5`. `--cases` cho phép chọn tệp khác cùng định dạng. Hai chế độ dùng cùng model, prompt, kiểm tra bằng chứng và bộ quy tắc rủi ro. `latest` chỉ nhận tin kết thúc mốc. `prefix` nhận tất cả các tin đến mốc đó.

- `coverage` ghi số lượt phân tích thành công trên tổng số lượt dự kiến. `errors` đếm lỗi theo loại.
- `actionable_recall` ghi số mốc đáng cảnh báo nhận đúng mức `verify` hoặc `pause`. `false_alert_rate` ghi số mốc chưa đủ căn cứ mà hệ thống vẫn cảnh báo trong tất cả các mốc không có nhãn cảnh báo. Hai chỉ số chỉ tính trên lượt phân tích thành công.
- `hard_negative_false_alert_rate` và `hard_negative_pause_rate` cho biết hệ thống cảnh báo hoặc tạm dừng bao nhiêu mốc thuộc nhóm lành tính dễ gây nhầm.
- `exact_citations` đếm số trích dẫn có văn bản khớp nguyên văn với tin nhắn đã cung cấp cho lượt phân tích. `gold_evidence_matches` đếm số cặp tin nhắn và loại dấu hiệu chuẩn được trích khớp trong các lượt thành công. Hai chỉ số đo những phần khác nhau của chất lượng bằng chứng.
- `comparison` so sánh dự đoán ở các mốc mà cả hai chế độ đều cho kết quả. Một chỉ số `0/0` có nghĩa là không có lượt phù hợp để tính.

Trình chạy trả mã thoát `0` khi đủ lượt thành công, `1` khi có lỗi provider trong lúc chạy và `2` khi dữ liệu hoặc cấu hình chặn việc khởi chạy. Trạng thái `no_successful_calls` cho biết cả đợt chạy chưa thu được kết quả từ model. Tỷ lệ của từng nhóm phản ánh cách xây dựng bộ thử. Kết quả so sánh áp dụng cho các tình huống giả lập đã viết.

## Kiểm tra ngoại tuyến

```shell
python -m pytest tests/test_evaluate.py -q
```

Các bài test dùng provider giả lập để kiểm tra chia mốc, điểm bằng chứng, mẫu số và xử lý lỗi. Kết quả test ngoại tuyến kiểm tra logic đo lường. Điểm của model cần một lượt gọi provider thật.
