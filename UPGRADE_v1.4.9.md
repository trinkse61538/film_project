# FilmOS v1.4.9 – Lifetime Revenue & Scheduler Fix

## Phạm vi
- BOV mới được ưu tiên cho ứng viên phim VN gần ngày chiếu (-14 đến +90 ngày), xác nhận tiêu đề H1, năm, quốc gia VN, đạo diễn và slug duy nhất. Lấy `Tổng doanh thu`/`Tổng doanh số`/nhãn tích lũy rõ ràng trên trang chi tiết. Không lấy số trên bảng xếp hạng ngày. Không suy diễn vé × giá vé.
- BOV cũ dự phòng nếu được phép; chỉ ghi khi có nhãn tổng rõ ràng và danh tính xác nhận. Không dùng BOV cũ thay thế phim đã có snapshot BOV mới được xác nhận. CLI backfill BOV cũ cũng yêu cầu nhãn tổng rõ. Bản ghi cũ vẫn tồn tại và được gắn nhãn `BOV cũ · cần xác minh kỳ` trong JSON/dashboard; không tự xóa hoặc xác nhận chúng là lifetime. Dashboard vẫn hiển thị số liệu cũ với nhãn kiểm tra. Không cộng chênh lệch giữa hai nguồn hay kỳ chưa xác minh.
- Snapshot mới là số tích lũy quan sát tại thời điểm crawl, không phải doanh thu riêng trong ngày hoặc xác nhận cuối kỳ. Giảm so với mốc đã xác minh cùng nguồn sẽ được giữ lại để kiểm tra, không thay ngay. Hai slot theo giờ VN, cùng phim/nguồn/slot/số tiền không tạo thêm dòng.
- Dashboard: giờ xuất dashboard khác giờ ghi nhận doanh thu; panel độ mới (15 giờ), trạng thái từng nguồn, số snapshot, danh sách ứng viên cần kiểm tra, nhãn nguồn/cấp xác minh. Phim gần ngày chiếu là ứng viên, không phải lịch chiếu xác nhận.
- Không thay schema Google Sheets (24 tab), không thay worker Zalo hay DeepSeek. Bot hiện tại vẫn đọc doanh thu gần nhất; chưa hiển thị nhãn xác minh mới. Không xóa dữ liệu cũ.

## Cài đặt
Tải ZIP vào ~/Downloads, giải nén và chạy `bash install.sh` trong thư mục `filmos_patch_v1.4.9`. Installer so checksum tất cả file trước khi ghi; dừng nếu xung đột, tạo backup tại Downloads. Không tự push.

```bash
cd ~/Desktop/film_project
python3 -m unittest discover -s tests
node tests/test_history_groups.js
git status
git add bov_live.py revenue.py export_json.py docs/app.js docs/index.html docs/table-tools.js .github/workflows/film.yml tests/test_bov_live_149.py tests/test_history_groups.js UPGRADE_v1.4.9.md
git commit -m "FilmOS v1.4.9 - Lifetime revenue and scheduler"
git push origin main
```

## Nguồn BOV
- `BOV_NEW_ALLOWED=true` chỉ khi đã xác nhận quyền thu thập, lưu trữ và công bố số liệu BOV mới; mặc định tắt. `BOV_ALLOWED` cũ giữ nguyên theo quyền hiện có. `PUBLIC_DATA_ALLOWED=true` cần thiết để xuất dashboard; không phải giấy phép của BOV.
- Adapter mới đọc HTML công khai bằng Requests, không đăng nhập, không gọi API ẩn, không vượt paywall. Nếu robots.txt không hợp lệ/không cho phép, dừng; 401/403/429/451 dừng và cooldown 12 giờ. Nếu chỉ thấy SPA đang tải, sau 3 trang thiếu H1 ngừng quét nguồn và log `render_required`. Chưa hỗ trợ browser rendering / API chính thức. Không tăng request để vượt hạn chế.
- Khi thử đọc BOV mới trong lúc phát triển, trang chi tiết chỉ hiện `Đang tải...`, robots.txt trả nội dung web thay vì chính sách có thể kiểm chứng. Vì thế không bảo đảm BOV mới có thể chạy trên GitHub. Nếu không đọc được, cần nguồn xuất/API được cấp quyền hoặc xác nhận từ BOV; không giả lập số liệu thành dữ liệu thật.

## Chạy thử sau khi push
1. Chờ workflow push hoàn tất. Vào Actions > FilmOS – Crawl and Dashboard > Run workflow > `bov_live_probe`. Đây là phép thử ghi dữ liệu nếu hợp lệ, chỉ cho Film ID `tmdb:1830881` (Phi Vụ Bông Tuyết Vàng), khi còn trong nhóm gần ngày chiếu. Không cần chọn khoảng năm.
2. Xem `Sync Google Sheets` và `CRAWL_LOG`: `BOV_LIVE_NEW_149`, `BOV_LIVE_LEGACY_149`. `verified`, `snapshots`, `eligible`, `attempted`, `source_unavailable`, `no_movie_heading`, `render_required`, `no_explicit_lifetime_total`, `identity_unmatched`, `decrease_review`. `success` có thể không tạo dòng nếu cùng slot và cùng số tiền. Kiểm tra snapshot thật, không chỉ status hay giờ xuất dashboard.
3. Nếu nguồn có snapshot hợp lệ, chạy `revenue_live` một lượt (ưu tiên tối đa 48 trang chi tiết theo tuổi lần thử, giới hạn tổng dùng chung; có thể cần nhiều slot nếu nhiều phim). Không phải chạy revenue_gap để cập nhật live. Nếu nguồn mới lỗi robots/SPA, không chạy liên tục; xem log và liên hệ BOV để có nguồn dữ liệu được phép.
4. Kiểm tra Lịch sử doanh thu / Data Monitor. 141.014.000đ trong screenshot chỉ là số tại mốc 10/12/2026, không phải kết quả live được đảm bảo. Không nhập cứng số tiền đó.

## Lịch tự động (VN)
- 07:17 & 19:17 `revenue_live` (BOV lifetime riêng, không chờ TMDB/DTP).
- 08:37 đồng bộ metadata + historical recovery (DTP v1.4.8, BOV lịch sử strict, đa nguồn).
- 11:17, 15:17, 23:17 `film_discovery`.
- Cùng workflow và concurrency group để tránh hai lượt ghi Sheets/Pages cùng lúc. Chạy thủ công `sync` hoặc push vẫn thử live trước metadata. Cron không đúng giờ tuyệt đối; GitHub có thể chậm/bỏ lượt. Giữ `revenue_gap` và các mode cũ.

## Kiểm thử và giới hạn
183 Python tests đạt (16 mới), 6 bộ JS đạt, có 2 assertion bổ sung về biến động lịch sử. Fixture Phi Vụ Bông Tuyết Vàng dựng từ ảnh: tổng 141.014.000đ và số ngày 6.516.000đ, parser chọn đúng tổng. Không phải raw HTML live. Không thay repo hoặc Sheets trực tiếp. Lịch sử BOV chưa được audit từng phim; nhãn kiểm tra là cảnh báo chứ không kết luận dữ liệu sai. Không có bảng daily riêng trong phiên bản này vì không thu thập daily; chưa hỗ trợ render JS BOV mới. Không đảm bảo 169 phim sẽ tăng ngay; mục tiêu là độ chính xác và độ mới.
