# FilmOS v1.4.7 — URL Identity & Revenue Verification

Nâng cấp từ v1.4.6. Không thêm API trả phí, secrets, Sheets tabs hoặc thay đổi Worker, Zalo, lịch chạy. Giữ nguyên các quyền nguồn đã cấu hình.

## Thay đổi
- Ưu tiên link DTP/BOV bằng tên phim chuẩn hóa không dấu, tên gốc, alias đã định danh theo năm, hậu tố năm chính xác. Không bỏ số phần phim. URL chỉ định hướng, không chứng minh số liệu.
- DTP: đọc tiêu đề trang có phần trang trí (năm, tiền, tên website), H1 tên phim trực tiếp; khi H1 thiếu thông tin, dùng OG/title hoặc Movie JSON-LD có URL xác nhận. Không ghi doanh thu khi URL canonical mâu thuẫn, tiêu đề khác phim, hoặc chỉ có URL. Giữ kiểm tra tên/năm/ngày chiếu/đạo diễn, phạm vi VN, số tiền và mốc công bố hiện hành. Tên trùng khác ID cần duyệt. Không tự gộp phim.
- `gap147-dtp:` là state mới cho phép xét lại một lần parser miss cũ (`heading_slug_unconfirmed`, `no_profile_heading`, `no_dated_milestone`, `heading_conflict`, `missing_release_year`). Giữ state cũ, cooldown của lỗi HTTP 403/429/404/401/451/robots và cooldown toàn nguồn. Tôn trọng giới hạn request hiện có. Không ép mở lại các URL bị từ chối.
- BOV slug index thêm alias/năm, giúp lịch kiểm tra tìm đúng ứng viên; giữ nguyên xác minh nội dung trang và dữ liệu đã lưu.
- `DTP_HTML_147` ghi path, lý do, kích thước HTML, hash, H1, title, OG title, canonical path và số JSON-LD từ response thực runner nhận được khi parser không đọc được. Không ghi raw HTML đầy đủ hay token. Đây là chẩn đoán nguồn, không tự bỏ qua điều kiện xác minh.
- `REVENUE_CONFLICT_147` đếm số phim có chênh lệch với nguồn khác cùng ngày và khác ngày riêng biệt; không tự thay thế doanh thu. `DTP_DETAIL_147` và `REVENUE_RECOVERY_147` báo cáo trạng thái mới. Các nguồn cũ có thể giữ nhãn 144/143.
- Tặng kèm PRESS_REVIEW_147.tsv: 13 ứng viên có nguồn, Film ID và mốc công bố, trạng thái pending. Đọc PRESS_REVIEW_README.md; không tự nhập, không tự động tìm kiếm toàn web, không crawl công cụ tìm kiếm. Không thêm parser báo chí diện rộng. 

## Cài đặt
```bash
cd ~/Downloads
unzip -o filmos_patch_v1.4.7.zip
cd filmos_patch_v1.4.7
bash install.sh
cd ~/Desktop/film_project
python3 -m unittest discover -s tests
git status
git add revenue_gap.py revenue_recovery.py revenue.py export_json.py docs/index.html tests/test_url_matching_147.py UPGRADE_v1.4.7.md
git commit -m "FilmOS v1.4.7 - URL Identity and Revenue Verification"
git push origin main
```
Installer kiểm tra checksum của tất cả file trước khi ghi, sao lưu Downloads. Nếu conflict thì dừng, không reset/ép overwrite. Sau workflow tự động, chạy `revenue_gap` 2018–2023 rồi 2024–2026. Nếu muốn tiếp tục các phim cũ, chọn 2013–2017. Chỉ chạy lại khi còn eligible; kiểm tra CRAWL_LOG, GitHub step Sync Google Sheets. `parser_retry_eligible` là số URL cũ đủ điều kiện xét lại, `matched` là số trang khớp, `dated` là số trang đọc được mốc, `new_films` là số phim mới, `latest` là tổng phim. Nếu dated=0, lấy các dòng DTP_HTML_147 của Bố Già / Tiệc Trăng Máu / Tháng Năm Rực Rỡ để xác định layout runner. Không coi unit-test log là crawl thật.

## Kiểm thử và giới hạn
156 Python tests (141 cũ + 15 mới) và 6 bộ JS đã qua trong môi trường cục bộ với fixture/mock. Không có truy cập live Google Sheets bằng script hoặc deploy. Raw HTML thực runner chưa kiểm chứng; nguồn có thể trả markup khác, lỗi hoặc không cho phép crawl. Chưa khẳng định 67 URL sẽ nhập doanh thu, không bảo đảm đạt 200 phim. Các quyền nguồn vẫn phải được xác nhận trước khi bật. Không thay đổi schema hay nguồn đã bị chặn. 
