# FilmOS v1.4.6 — Revenue Gap Hunter

Nâng cấp từ đúng v1.4.5. Không cần sửa Google Sheets schema, Worker/Zalo, secrets, lịch tự động hoặc cài thư viện mới. Không sử dụng DeepSeek hay API trả phí trong crawler.

## Vấn đề được sửa

- Nhật ký v1.4.5: `DTP_DETAIL_145 rankings=0; links=135; dated=0`. Trước đây các link thiếu năm/đạo diễn ở trang danh mục bị loại trước khi tải trang chi tiết.
- `revenue_gap.py` đọc thứ hạng bị dính năm (`#72021`), nhận link `/phim/...` hợp lệ và ưu tiên đối chiếu tên/slug với phim Việt chưa có doanh thu. Slug chỉ là tín hiệu ưu tiên, không phải bằng chứng để tự ghi doanh thu.
- Metadata tên, năm, ngày khởi chiếu, đạo diễn được lấy từ trang chi tiết. Mốc doanh thu phải có ngày công bố rõ, tổng tích lũy, phạm vi VN; số liệu toàn cầu, số theo ngày/tuần, mốc tương lai, số kiểu “hơn/gần” hoặc chưa rõ phạm vi không được tự công bố. Nếu chỉ có ngữ cảnh tổng kết phòng vé, cần đối chiếu chính xác với bảng xếp hạng thị trường Việt Nam của cùng nguồn hoặc bằng chứng phạm vi VN trong mốc chi tiết.
- 36 URL seed đã xuất hiện trong thư mục công khai ngày 09/12/2026 được bổ sung làm gợi ý tìm kiếm, không chứa doanh thu hardcode. Đặc biệt hướng tới Bố Già, Cua Lại Vợ Bầu, Tiệc Trăng Máu, Lật Mặt 48H, Tháng Năm Rực Rỡ và các phim 2024–2026 chưa có số liệu.
- Bằng chứng có ngày và phạm vi rõ nhưng thiếu hồ sơ có thể tiếp tục xử lý bằng Revenue Recovery/TMDB hiện có ngay cùng lượt chạy, nếu nguồn được bật. Không tự ghép fuzzy hoặc bỏ qua xung đột.
- Các phim đã có doanh thu được ưu tiên bỏ qua ở nguồn bổ sung, không ghi đè snapshot. Giữ nguyên bảng lịch sử. Giữ các quyết định `approved`, `rejected` và bản ghi `verified` khi crawl lại danh mục.
- `REVENUE_DISCOVERY_STATE` lưu trạng thái URL, năm đã quan sát và lịch thử lại. Chỉ thử lại parser miss cũ; giữ backoff 403/429/404 và robots. Lỗi 403/429 hoặc robots dừng nguồn; cooldown 1 ngày. Không dùng proxy hoặc bypass.
- Log theo từng trang: `DTP_DETAIL_146 page /phim/... <reason>`. Log tổng `DTP_DETAIL_146` và `REVENUE_RECOVERY_146`. `MULTI_REVENUE_144` và các adapter cũ vẫn có thể dùng nhãn phiên bản cũ; không phải downgrade.

## Cài đặt trên Mac

```bash
cd ~/Downloads
unzip -o filmos_patch_v1.4.6.zip
cd filmos_patch_v1.4.6
bash install.sh
```

Nếu báo Conflict, dừng; không dùng `git reset --hard` hoặc ép ghi đè. Installer kiểm tra toàn bộ checksum trước khi ghi và sao lưu vào Downloads. Sau đó:

```bash
cd ~/Desktop/film_project
python3 -m unittest discover -s tests
git status
git add revenue_gap.py revenue_recovery.py multi_revenue.py export_json.py docs/index.html .github/workflows/film.yml tests/test_revenue_gap.py UPGRADE_v1.4.6.md
git commit -m "FilmOS v1.4.6 - Revenue Gap Hunter"
git push origin main
```

## Chạy thử

Đợi workflow từ commit hoàn tất. `DOANHTHUPHIM_ALLOWED=true` chỉ khi đã có quyền thu thập và công bố; giữ các nguồn hiện tại đã được cho phép. Không thêm biến mới. Trong GitHub Actions, chọn mode mới `revenue_gap`, start_year `2018`, end_year `2023`. Tối đa 25 trang chi tiết mỗi lượt (có giới hạn request và robots); sync tự động vẫn giới hạn 8 lượt chi tiết. Không chạy nhiều workflow đồng thời. Chạy tiếp `revenue_gap` 2024–2026, sau đó chỉ chạy lại khi log còn URL đủ điều kiện chưa xử lý. `revenue_recovery` cũ cũng dùng engine mới với giới hạn mặc định 20.

## Đọc kết quả

`CRAWL_LOG` / Sync Google Sheets:

- `links`: đường dẫn ứng viên (gồm seed), không phải số phim có doanh thu.
- `rankings`: bản ghi thứ hạng đọc được.
- `eligible`, `attempted`: số URL đủ điều kiện lập lịch / số trang thử tải. Khi eligible > attempted, còn có thể tiếp tục batch khác. Một URL ngoài khoảng năm hoặc đã có doanh thu có thể bị bỏ qua.
- `dated`: số trang trích được mốc có ngày (có thể vẫn cần xác minh).
- `matched`: đã đối chiếu được phim và phạm vi; `identity_unmatched`, `scope_unconfirmed`, `qualified_amount_review` là ứng viên cần xử lý; `no_dated_milestone` là parser không thấy mốc đủ điều kiện.
- `cooldown`: URL chưa tới lịch thử lại. `DTP_STOP_146`: nguồn bị chặn hoặc hết ngân sách request; không tắt bảo vệ.
- `new_films`, `latest` trong `REVENUE_RECOVERY_146`: số phim mới có doanh thu thật và tổng số phim có doanh thu. So sánh với mốc 149 do người dùng báo cáo.

Trong `REVENUE_EVIDENCE`, dòng `review` chưa được đưa vào dashboard. Có thể xác minh thủ công từ bài gốc và dùng `SOURCE_IMPORT` hiện có (chỉ dữ liệu đủ bằng chứng, đúng Film ID, ngày, scope VN, period total, URL). Không sửa hàng loạt thành approved. Xem hướng dẫn SOURCE_IMPORT hiện có trong README.

## Kiểm thử và giới hạn

- 141 Python tests (124 cũ + 17 mới); 6 bộ JS cũ. Fixture thu gọn theo cấu trúc HTML trích xuất của DoanhThuPhim ngày 09/12/2026; có các trường hợp Bố Già, Tiệc Trăng Máu và danh mục rank/năm dính nhau.
- Kiểm thử giả lập đọc/ghi Sheet, kiểm tra idempotence, không ghi đè doanh thu đã có, không tự nhập số liệu toàn cầu hoặc thiếu phạm vi; kiểm tra nguồn bị chặn và cooldown.
- Đã quan sát HTML trích xuất của danh mục và 5 trang chi tiết, không phải raw HTTP body trên GitHub runner. Chưa chạy live trên GitHub/Sheets; không bảo đảm số phim tăng đến 200 ngay. Các adapter Moveek/BOV/Mojo/press không được mở rộng thêm ở bản này; tập trung sửa DTP và pipeline recovery.
