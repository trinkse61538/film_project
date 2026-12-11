# FilmOS v1.6.7.2 – Calendar Data Expansion

Patch bổ sung dữ liệu, dành cho v1.6.7.1. Không đổi Telegram, Scheduler, giao diện hay lịch crawl. Có thể cài cùng patch Remove News; không sửa docs/app.js, giữ cache suffix đã có trong index.

## Thay đổi

- Moveek: đọc bytes UTF-8 trực tiếp thay vì phụ thuộc `requests.Response.text`; ghi log chẩn đoán heading, anchors, movie_links, dated. Nếu trang vẫn không có link hợp lệ, không bịa dữ liệu, không dùng proxy/bypass robots. Lịch phim Việt theo năm có tên/ngày trong cùng link được ghi nhận như lịch dự kiến từ nguồn, không tự xác nhận hồ sơ phim chính thức. Nếu cùng URL có ngày khác giữa list/detail, giữ ở trạng thái review.
- Cinematone: đọc lịch công khai `/movies/comingup/`, lọc badge Phim Việt và xác minh lại ngày, quốc gia trên trang chi tiết.
- CineLink: đọc `/lich-chieu-phim`, lọc thẻ phim sắp chiếu và đối chiếu ngày khởi chiếu trên trang chi tiết. Cần `CINELINK_DISCOVERY_ALLOWED=true` và quyền truy cập/sử dụng phù hợp. Nếu không có bằng chứng quốc gia rõ ràng, chỉ công khai khi khớp phim Việt đã biết và đạo diễn hoặc nguồn lịch Việt đã xác nhận cùng tên/ngày. Các trường hợp khác là candidate nội bộ.
- Kế hoạch phim dự kiến được lưu vào `UPCOMING_PROJECTS` với ID `up1672:calendar:...`. Không thay đổi schema Sheets, không tạo bản ghi doanh thu hoặc sửa ngày trong `FILMS` từ những nguồn lịch mới. Lịch một nguồn được ghi rõ nguồn trong stage. Phim chưa có hồ sơ chính thức vẫn có thể xuất hiện như dự án dự kiến nếu đủ bằng chứng nguồn. Phim đã có lịch xác minh không bị ghi đè. Nếu ngày mâu thuẫn thì tạo `REVIEW_QUEUE`; lịch dự kiến chưa chắc chắn không được tự đưa vào dashboard. Quyết định rejected/review giữ nguyên. Một claim không được kiểm tra lại trong 14 ngày sẽ không còn dùng cho phần dự kiến bổ sung; dự án gốc vẫn giữ.
- Mở rộng nguồn theo `release_watch` và `upcoming_discovery`, giữ lịch 11:17, 15:17, 23:17 VN hiện tại. Mỗi nguồn lịch mới tối đa 22 request (bao gồm robots/redirect), 12 detail/lượt; mỗi detail có cooldown 24 giờ, nguồn lỗi cooldown 8–24 giờ. Không chạy extra cron. Moveek dùng luồng discovery hiện hữu.
- Không thu thập tin báo/casting mới trong patch này. Không khẳng định 50 phim đã được tìm thấy.

## Cài đặt

```bash
cd ~/Downloads
unzip -o filmos_patch_v1.6.7.2.zip
cd ~/Desktop/film_project
source .venv/bin/activate
cd ~/Downloads/filmos_patch_v1.6.7.2
bash install.sh
cd ~/Desktop/film_project
python3 -m unittest discover -s tests && git diff --check
```

Installer kiểm tra đúng anchors, compile Python và chạy bài test mới trong thư mục tạm trước khi ghi file, tạo backup kế bên repo. Nếu không có .venv, dùng Python đã cài requirements.txt. Không xóa dữ liệu Sheets.

```bash
git add calendar_expansion.py multi_revenue.py film_discovery.py release_watch.py upcoming_intelligence.py export_json.py docs/index.html .github/workflows/film.yml tests/test_calendar_1672.py UPGRADE_v1.6.7.2.md
git commit -m "FilmOS v1.6.7.2 - Calendar data expansion"
git push origin main
```

GitHub Settings > Secrets and variables > Actions > Variables: giữ `MOVEEK_ALLOWED`, `CINEMATONE_ALLOWED` hiện tại; chỉ tạo `CINELINK_DISCOVERY_ALLOWED=true` nếu có quyền sử dụng nguồn. Tắt bằng false nếu không đủ quyền. Không cần secret mới hay redeploy Worker. Không cần cài bot mới. Nếu patch remove-news đã sửa index/app mà chưa commit, giữ thay đổi và commit riêng hoặc cùng theo ý muốn.

Chạy Actions > Run workflow > `upcoming_discovery`, `schedule_slot` trống. Không cần set start/end year. Một lần chạy có thể không đủ do cooldown và budget. Nếu workflow push trước đang chạy, tránh chạy trùng. Xem log sau bước Sync Google Sheets (không nhầm với log unit test đầu workflow):

- `CALENDAR_ENCODING_1672`: bytes và encoding đã dùng, không in nội dung HTML.
- `MOVEEK_DIAG1672 year=...; heading=...; anchors=...; movie_links=...; dated=...`.
- `CALENDAR1672 CINEMATONE ...`, `CALENDAR1672 CINELINK ...`: số links, details, errors, trạng thái source cooldown.
- `CALENDAR_STAGE1672 observations=...; writes=...; verified=...; candidates=...; conflicts=...` (verified/candidates là số dòng thay đổi trong lượt, không phải tổng DB).
- `UPCOMING1671 visible=...; dated=...; undated=...`: số hiển thị cuối cùng; không đổi nhãn log cũ để tiện theo dõi.

Đọc website https://film.khaitringuyen.com/ → Dự án sắp chiếu, kiểm tra tên/ngày/nguồn. Nếu Moveek còn `heading=0` hoặc `movie_links=0`, báo lại log: không khẳng định đã sửa nguyên nhân production khi chưa có HTML phản hồi runner. Nếu `source_stop` hoặc robots disallow, giữ nguyên, không bypass. Không tự tăng hạn mức nếu nguồn đang chặn.

## Nguồn đã tham chiếu để viết parser

- https://moveek.com/phim-viet-nam-2027/ : 28 dự án theo năm, link chứa dd/mm + title.
- https://cinematone.info/movies/comingup/ : lịch nhiều năm, badge Phim Việt.
- https://cinelink.vn/lich-chieu-phim : thẻ lịch phim, ngày dạng dd.mm.yyyy.
- https://cinelink.vn/lich-chieu-phim/detail/cong-tru-nhan-chia : h1, Khởi chiếu, Ngày khởi chiếu, Đạo diễn.

Trang công khai có thể thay đổi cấu trúc. Các fixture kiểm thử tự tạo dựa trên dạng nội dung quan sát được, không phải HTML runner thực tế. 31 test mới + 24 test v1.6.7.1 đã chạy qua trên fixture dùng module projection từ patch trước và helper norm/names tương đương source GitHub. Các anchors được kiểm tra trên commit 6876262fdfc8c32bceb5361ed7598f3976605dea; chưa chạy full checkout production hoặc kiểm tra quyền nguồn thực tế. Trước push cần chạy full test tại repo.

## Rollback

Tắt `CINELINK_DISCOVERY_ALLOWED` để ngừng nguồn CineLink và ẩn lịch bổ sung từ nguồn đó. Nếu cần rollback code, dùng bản backup installer hoặc `git revert` commit patch. Không xóa các hàng có ID up1672 thủ công khi chưa sao lưu: v1.6.7.1 không hiểu prefix mới, vì vậy nếu rollback về v1.6.7.1 cần đặt `verification_status=archived` cho các hàng up1672:calendar trước khi export. Không xóa hàng đã duyệt thủ công.
