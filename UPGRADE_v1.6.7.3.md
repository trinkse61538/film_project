# FilmOS v1.6.7.3 – Discovery & Identity Resolution

Patch cho v1.6.7.2 (commit eaf937b342d761417d732a6531ccc28cb1aed509). Giữ nguyên Telegram, Scheduler, lịch crawl, giao diện và menu Tin tức đã bỏ (không sửa app.js). Không chỉnh Sheets production trong installer.

## Nội dung

1. Moveek: URL thực tế trên danh sách năm có `?ref=country-1`, `?ref=country-2`... Parser cũ loại toàn bộ query, chỉ còn các link sidebar không có ngày. Chỉ loại tham số attribution đã quan sát `ref=country-N` trên đúng host/path phim; không chấp nhận query khác hay URL ngoài host. Đọc ngày đứng trước/sau tiêu đề, hoặc trong thẻ phim nhỏ có đúng một URL phim và một ngày. Dùng link canonical để không trùng ID. Các ngày khác nhau trên cùng URL vẫn không được tự công bố. Giữ nguồn lịch dự kiến, không tự đổi ngày trong FILMS.
2. Cinematone: thêm nhãn `Dự kiến phát hành tại Việt Nam` và ngày `dd Tháng mm, yyyy` tách dòng hoặc cùng dòng; không sử dụng ngày phát hành toàn cầu thay cho VN. Vẫn cần quốc gia VN, tên phim khớp và ngày rõ ràng. Cho phép kiểm tra lại một lần các detail bị lỗi parser `unverified_detail` của 1.6.7.2 ngay khi triển khai, không bỏ cooldown nguồn hoặc lỗi HTTP. Sau đó dùng cooldown cũ.
3. Identity: so sánh candidate cũ với bằng chứng lịch đã xác minh, còn mới trong 14 ngày, nguồn khác đã bật, đúng tên và ngày; hoặc khớp phim VN/đạo diễn có bằng chứng. Giữ nguyên trạng thái review/rejected, ngày xung đột, director khác, phim nước ngoài, phim đã phát hành/hủy. Không fuzzy merge, không sửa doanh thu. Không làm mới timestamp của quan sát cũ chỉ vì đã đối chiếu. Nếu đủ bằng chứng, nâng `candidate` thành `public_verified` tự động; chỉ một dự án hiển thị cho mỗi danh tính.
4. VTV Project Watch tùy chọn: trang công khai `https://vtv.vn/van-hoa-giai-tri/dien-anh.htm`, một bài tổng hợp 01/12/2026 được kiểm tra làm seed trong giai đoạn hiện tại. Chỉ lấy bài có từ khóa điện ảnh và sản xuất; tối đa 6 bài/lượt, 12 request bao gồm robots/redirect; cooldown nguồn 24h, bài thành công 7 ngày. Sử dụng Fetcher hiện tại, tôn trọng robots và quyền dữ liệu. Chỉ tạo ứng viên nội bộ khi đoạn văn có dấu hiệu công bố/khai máy/hậu kỳ và đúng một tiêu đề in nghiêng. Bỏ đoạn có nhiều tên hoặc phim truyền hình. Không suy ra ngày chiếu hoặc tự công bố các ứng viên chỉ từ văn xuôi. Lưu vào UPCOMING_PROJECTS (ID `up1673:press:...`, status `candidate`), không mở lại tab Tin tức. Các dự án này cần nguồn xác minh bổ sung hoặc xem xét riêng; không bắt buộc approve mỗi ngày. Crawler lịch vẫn tự xử lý phim đủ điều kiện.

## Cài đặt

```bash
cd ~/Downloads
unzip -o filmos_patch_v1.6.7.3.zip
cd filmos_patch_v1.6.7.3
bash install.sh
cd ~/Desktop/film_project
python3 -m unittest discover -s tests && git diff --check
```

Dùng Python đã cài requirements.txt (nếu có .venv, activate trước khi chạy install.sh). Installer kiểm tra anchors, compile Python, chạy 3 bộ test calendar/upcoming/resolution trước khi ghi file và tạo backup kế bên repo. Không ghi đè file mới khác nội dung. Nếu có lỗi dừng trước khi ghi hoặc khôi phục từ backup.

```bash
git add discovery_resolution.py calendar_expansion.py release_watch.py .github/workflows/film.yml export_json.py docs/index.html tests/test_resolution_1673.py UPGRADE_v1.6.7.3.md
git commit -m "FilmOS v1.6.7.3 - Discovery and identity resolution"
git push origin main
```

Giữ MOVEEK_ALLOWED, CINEMATONE_ALLOWED, CINELINK_DISCOVERY_ALLOWED hiện tại nếu được phép dùng nguồn. Nếu có quyền dùng VTV cho discovery, tạo variable `VTV_PROJECT_DISCOVERY_ALLOWED=true` trong Actions Variables. Mặc định tắt. Không cần Secrets, không redeploy Worker. Patch không thay đổi workflow Telegram hay menu.

Chạy mode `upcoming_discovery`, branch main, schedule_slot để trống. Dùng log sau bước Sync Google Sheets, không nhầm log unit test đầu workflow:

- `MOVEEK_DIAG1673 year=...; heading=...; movie_links=...; country_ref=...; dated=...`: đếm link hợp lệ và ref theo năm. `dated` mới là số claim có ngày đọc được.
- `CALENDAR1672 CINEMATONE ...`: so sánh errors/detail với 9/9 lỗi trước. `CALENDAR_STAGE1672 ...` ghi bằng chứng mới.
- `IDENTITY1673 candidates=...; promoted=...`: số ứng viên lịch còn mới và số nâng trạng thái (không phải số phim mới duy nhất).
- `PRESS1673 articles=...; extracted=...; new_candidates=...; errors=...`: ứng viên VTV nội bộ nếu bật flag. Không hiển thị trên website nếu còn candidate.
- `UPCOMING1671 visible=...; dated=...; undated=...`: số dự án cuối. Không đặt mục tiêu bằng cách nhân đôi phim.

Các bước trên được gọi tự động trong release_watch/upcoming_discovery hiện tại. Nếu nguồn báo source_stop/robots disallow thì giữ nguyên, không bypass. Lịch crawl tương lai vẫn 730 ngày. Sau một lượt có thể còn ứng viên do giới hạn request/cooldown hoặc xung đột. Không đảm bảo đạt 50 dự án ngay lập tức.

## Nguồn tham chiếu

- https://moveek.com/phim-viet-nam-2027/ (link công khai `?ref=country-N` được quan sát trong danh sách liên kết; tên/ngày tách nhau).
- https://cinematone.info/movies/Tren-con-duong-moi.htm (nhãn `Dự kiến phát hành tại Việt Nam`, ngày `01 Tháng 01, 2027`, link quốc gia `vietnam.htm`).
- https://vtv.vn/van-hoa-giai-tri/dien-anh.htm (chuyên mục điện ảnh).
- https://vtv.vn/loat-phim-2027-san-sang-hen-ngay-gap-khan-gia-100261111153441491.htm (bài tổng hợp dự án, 01/12/2026).

85 test độc lập đã qua: 30 mới + 55 cũ, dùng fixture mô phỏng; calendar_expansion.py gốc có Git blob hash khớp commit đang chạy (02649f950ce28f923ca3aacfe311087945483111). Chưa chạy toàn bộ repository, chưa thử HTML thô của runner sau patch và chưa ghi dữ liệu production. HTML xem qua công cụ trích xuất đã được đơn giản hóa; có thể vẫn cần điều chỉnh selector. Nguồn VTV chỉ là candidate intake, chưa phải engine xác minh dự án báo chí tổng quát.

## Rollback

Tắt `VTV_PROJECT_DISCOVERY_ALLOWED` để dừng discovery VTV. `git revert` commit hoặc phục hồi backup installer để rollback code. Không xóa candidate hay doanh thu. Các row up1673:press là candidate nên bản cũ không tự công khai; nếu đã duyệt thủ công, giữ quyết định người dùng và xem xét riêng. Bằng chứng lịch mới vẫn dùng prefix up1672 để không nhân đôi dữ liệu cũ.
