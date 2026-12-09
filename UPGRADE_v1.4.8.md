# FilmOS v1.4.8 — UTF-8 Revenue Recovery Hotfix

Nâng cấp trực tiếp từ v1.4.7. Không cần thay GitHub Variables, API keys, lịch chạy, Google Sheets schema hoặc Cloudflare Worker.

## Nguyên nhân
GitHub Actions run #84 báo `DTP_HTML_147 ... heading_slug_unconfirmed`, với H1 `CÃ´ng Tá»­ Báº¡c LiÃªu`. `requests.Response.text` đang giải mã byte UTF-8 theo encoding sai. Hotfix chỉ thay đổi cách giải mã HTML DoanhThuPhim, đọc byte gốc bằng UTF-8 strict (hỗ trợ BOM), cảnh báo dữ liệu double-encoded/không hợp lệ thay vì đoán tên phim. Các nguồn khác vẫn dùng logic cũ. Không bỏ qua robots.txt, không thay giới hạn request, không tự ghép theo URL đơn độc.

## Queue
Tạo state namespace `gap148-dtp:`. Cho phép URL lỗi parser v1.4.6/v1.4.7 có một lần xét lại theo parser mới; giữ cooldown lỗi truy cập 401/403/404/429/451/robots ở mọi namespace cũ. Không xóa lịch sử queue. Nếu trang thất bại tiếp, cooldown áp dụng như trước. Các phim đã có doanh thu vẫn được bỏ qua khi đủ điều kiện xác định danh tính.

## Cài đặt
Từ Downloads:
```bash
unzip -o filmos_patch_v1.4.8.zip
cd filmos_patch_v1.4.8
bash install.sh
```
Từ repo ~/Desktop/film_project:
```bash
python3 -m unittest discover -s tests
git status
git add multi_revenue.py revenue_gap.py revenue_recovery.py export_json.py docs/index.html tests/test_utf8_hotfix_148.py UPGRADE_v1.4.8.md
git commit -m "FilmOS v1.4.8 - Fix DTP UTF-8 decoding"
git push origin main
```
Nếu có conflict, dừng và kiểm tra source; không force/rollback. Sau khi workflow push hoàn tất, chạy `revenue_gap` 2018–2023. Kiểm tra bước Sync Google Sheets (không phải unit tests) và `CRAWL_LOG`. Nếu `dated>0` và còn `eligible` chưa xử lý, tiếp tục 2024–2026, rồi 2013–2017 nếu cần. Nếu `dated=0`, gửi các dòng `DTP_ENCODING_148`, `DTP_HTML_148`, `DTP_DETAIL_148`, không chạy liên tục.

- `DTP_ENCODING_148`: encoding mà Requests chọn, decoder thực tế và kích thước byte. Không ghi token hoặc raw response.
- `DTP_DETAIL_148`: attempted, dated, matched, parser_retry_eligible và lý do lỗi.
- `REVENUE_RECOVERY_148`: new_films, latest.
- `DTP_HTML_148`: metadata chẩn đoán đã giới hạn từ v1.4.7. Không lưu toàn bộ HTML.

## Kiểm thử
167 Python tests (156 cũ + 11 mới), 6 bộ JavaScript. Fixture phản hồi HTTP sử dụng byte UTF-8 với encoding ISO-8859-1 tái hiện lỗi trong log runner. Tích hợp Google Sheets in-memory. Chưa chạy trực tiếp với network/Google Sheets thật. Không đảm bảo tăng số phim nếu parser mốc doanh thu hoặc điều kiện xác minh vẫn chưa đáp ứng.

## Dữ liệu báo chí
Hai file PRESS_REVIEW_147.tsv và PRESS_REVIEW_README.md được kèm lại ở ngoài payload, là dữ liệu chờ duyệt từ v1.4.7, không được installer ghi vào Sheets. Trước khi duyệt cần kiểm tra nguồn, quyền sử dụng, Film ID và phim chưa có doanh thu; không nhập lặp.
