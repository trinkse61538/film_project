# FilmOS 1.5.0 — Smart Revenue Lifecycle

Yêu cầu: v1.4.11 đúng checksum. Giữ nguyên các quyền nguồn, favicon, lịch 07:17 / 19:17 và database. Không cần deploy Worker. Không đổi schema các tab cũ; tự tạo tab REVENUE_LIFECYCLE khi init_sheet chạy. Không tự xóa dữ liệu.

## Cài đặt
1. Giải nén ZIP trong Downloads, cd filmos_patch_v1.5.0, bash install.sh.
2. cd ~/Desktop/film_project; source .venv/bin/activate (nếu đã có .venv); python3 -m pip install -r requirements.txt; python3 -m unittest discover -s tests; node tests/test_lifecycle_ui_150.js.
3. Sau khi test OK, git add đúng các file trong manifest, git commit và git push origin main. Không commit .env, service-account.json hoặc .venv.
4. Sau khi GitHub Actions thành công, chạy lifecycle_sync (không cần khoảng năm), rồi smart_backfill 2013–2026 nếu muốn tìm doanh thu còn thiếu. revenue_live giữ lịch 2 lần/ngày. Không cần chạy tất cả mode cũ.

## Quy tắc
- Ngày chiếu VN từ -14 đến -1: ứng viên mở bán; 0–60: ứng viên đang chiếu; 61–90: cooling một lần/ngày khi có snapshot BOV đã xác minh. Các nhóm này không phải xác nhận thực tế từ rạp. Chưa đến -14: chỉ metadata theo lịch discovery hiện có.
- Live smart bỏ qua phim có snapshot BOV đã xác minh trong cùng slot (AM trước 19h, PM từ 19h); cooling bỏ qua nếu đã có snapshot được xác minh cùng ngày. Không bỏ qua phim chỉ vì có doanh thu cũ chưa rõ kỳ. Cooldown nguồn giữ nguyên. Probe cũ vẫn có thể kiểm tra thủ công.
- Smart backfill ưu tiên phim lịch sử thiếu doanh thu và BOV cũ chưa xác minh, đồng thời vẫn tìm URL chưa rõ danh tính. Bỏ qua URL đang cooldown. Lượt sync lịch sử tự động có thể kiểm tra bổ sung ứng viên live chưa có tổng đã xác minh trong slot, nếu nguồn cũ cho phép. Các mode audit/backfill thủ công cũ vẫn được giữ.
- REVENUE_LIFECYCLE: film_id, title, release_date_vn, snapshot_id, decision, final_evidence_url, notes. lifecycle_sync/08:37 tạo pending cho phim đã quá 90 ngày có mốc có nguồn, chưa tự coi là final. Để xác nhận cuối kỳ: kiểm tra nguồn thực sự là mốc cuối kỳ; nhập URL bằng chứng HTTPS, xác nhận snapshot_id và release_date_vn đúng dữ liệu hiện tại; đổi decision thành approved_final. BOV cũ chưa xác minh không được khóa. Đổi decision thành watch để theo dõi phim tái chiếu; pending để bỏ khóa/đợi duyệt. Khi ngày chiếu hay snapshot mới thay đổi, khóa tự mất hiệu lực; chỉnh lại snapshot_id và xác minh mới nếu muốn duyệt lại. Không ghi đè quyết định người dùng khi stage lại.
- Khóa chỉ thuộc chính sách lập lịch BOV smart, không cấm nhập bằng chứng mới, audit thủ công hoặc sửa dữ liệu có nguồn. Không cần duyệt hết các pending: dữ liệu lịch sử có nguồn đã được deferred khỏi Smart Backfill ngay cả khi chưa xác nhận cuối kỳ.
- Tab Vòng đời doanh thu có số nhóm, độ phủ theo năm, danh sách phim dài thiếu doanh thu, tổng/trung bình/trung vị mẫu và phân bố nguồn. Dữ liệu HTTPS total/VN gần nhất mỗi phim Việt; có thể khác KPI tổng do tiêu chí. Không đại diện tổng thị trường. Không xuất ghi chú duyệt riêng.
- Heartbeat LIFECYCLE_LIVE_150 ghi kết quả lượt schedule, không dùng lần xuất dashboard để coi là crawl thành công. Cảnh báo quá hạn sau 90 phút chỉ cập nhật khi có lần export; không phải dịch vụ giám sát realtime. Lượt trễ trên 6h không gán bừa vào slot.

## Giới hạn
Không bổ sung nhà cung cấp dữ liệu, không đổi parser BOV, không bảo đảm số phim tăng ngay. Press Hunter, URL mapping, Moveek, chatbot giữ nguyên. Không có thị phần toàn thị trường hoặc phân tích hiệu suất đạo diễn trong bản này. Các test mock không thay thế việc chạy GitHub runner thật. Không có auto-approval.
