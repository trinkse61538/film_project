# FilmOS v1.4.10 – Revenue Completion Engine

Nâng cấp từ v1.4.9. Không đổi schema 24 tab, Worker, Zalo, DNS hoặc cấu hình domain. Bao gồm favicon đã phát hành trước đó. Giữ lịch 07:17, 08:37, 11:17, 15:17, 19:17, 23:17 giờ Việt Nam.

## Cài đặt
`bash install.sh` từ ZIP đã giải nén, sau đó vào `~/Desktop/film_project` chạy `python3 -m unittest discover -s tests`, `git status`, commit các file trong manifest và push. Installer kiểm tra checksum trước khi ghi, sao lưu file cũ. Chấp nhận index.html v1.4.9 có hoặc chưa có favicon. Không sửa bí mật hoặc dữ liệu trên Google Sheets khi cài.

## Workflow mới
- `revenue_completion`, 2013–2026: nhóm evidence theo tên/alias + năm; bỏ qua phim đã có doanh thu, số liệu không có ngày, khác phạm vi, kỳ không phải total, trường hợp cần duyệt phạm vi/giá trị. Thử đối chiếu tất cả ngày chiếu VN loại 2/3 trong TMDB, không tự đổi ngày phát hành trong hồ sơ cũ. Tối đa 12 nhóm TMDB/lượt thủ công, 8 nhóm/lượt sync; cooldown 7 ngày khi không khớp. Chỉ thêm hồ sơ mới khi có kết quả TMDB duy nhất đủ căn cứ và không đụng danh tính hiện tại. Sử dụng cơ chế publish_candidates hiện có, không thay thế phim đã có doanh thu. Log `REVENUE_COMPLETION_1410`.
- `revenue_discovery`, 2013–2017: mở khoảng năm Cinematone từ 2013 cho lượt discovery thủ công; các URL năm cũ là ứng viên thử nghiệm, không khẳng định có dữ liệu. Giữ robots/cooldown và giới hạn truy cập.
- `revenue_gap`, 2013–2017 hoặc 2018–2026: giữ crawler UTF-8, không reset 61 URL cooldown đang có. Không cần chạy lặp khi eligible=0.
- Mode `revenue_live` và `bov_live_probe` không đổi. BOV mới có tùy chọn render bằng Playwright chỉ sau HTTP 200 của trang phim đã qua kiểm tra robots và trả về màn hình Đang tải. `BOV_BROWSER_ALLOWED=true` và `BOV_NEW_ALLOWED=true` chỉ bật khi có quyền thu thập, lưu trữ, công bố; default tắt. Workflow cài Chromium nếu bật. Không render nếu robots thiếu/không hợp lệ, 401/403/429/451 hoặc nguồn đang cooldown. Không đăng nhập, không gọi API ẩn, không tự phá chặn. Chỉ cho browser GET cùng host theo robots; có thể không hoạt động nếu trang cần dịch vụ khác. Chưa kiểm tra BOV live; source_unavailable hiện tại sẽ không được giải quyết nếu policy vẫn không xác nhận được. Giữ prefix snapshot và log BOV 149 để tương thích Data Freshness.

## Bổ sung số liệu báo chí
Mode completion tự tạo dòng pending trong SOURCE_IMPORT từ `historical_press_1410.tsv` khi đúng Film ID, tên, năm, quốc gia VN và phim chưa có doanh thu. File gồm 12 ứng viên từ hai bài đã kiểm tra lại: Thanh Niên 09/04/2018 (thống kê CJ CGV), VnExpress 28/12/2020. Tại lần kiểm tra 10/12/2026, còn 9 phim chưa có doanh thu. Đây là số tại mốc công bố, không phải số cuối kỳ được bảo đảm. Kiểm tra nguồn, phạm vi, quyền sử dụng và số liệu hiện có rồi đổi approval thành approved nếu đồng ý. Chạy mode `import` để nhập. Chạy `revenue_completion` nếu cần đồng bộ lại BOX_OFFICE_LATEST; dashboard xuất từ lịch sử BOX_OFFICE. Không tự duyệt hoặc ghi doanh thu seed trực tiếp. Nếu phim đã có doanh thu trước lúc duyệt thì giữ pending hoặc reject thay vì nhập thêm.

## Giới hạn
Không triển khai crawler tìm kiếm tự do trên báo chí, sửa Moveek, reset cooldown, tự chốt vòng đời doanh thu hoặc scheduler watchdog trong bản này. Không đảm bảo tăng số phim từ 169 đến mốc nào; phụ thuộc dữ liệu có thể xác minh. Test offline/mock không thay thế kết quả GitHub runner. Không thay đổi bộ lọc công bố PUBLIC_DATA_ALLOWED.
