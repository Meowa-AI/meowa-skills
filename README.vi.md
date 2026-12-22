# Meowa Game Assets Skill

[English](README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · **Tiếng Việt**

Bộ **công cụ sản xuất tài nguyên game toàn diện** tạo ra asset chuẩn dùng được cho mọi game engine, kèm hỗ trợ chuyên sâu cho **Godot** (bản đồ/tileset, xuất VFX và quy trình tích hợp). Bao phủ từ **thiết kế & lập kế hoạch game**, **Pixel art & Hình HD**, **thiết kế nhân vật**, **hoạt ảnh khung hình, Spine 2D & Live2D**, **UI**, **bản đồ/tileset/texture**, **VFX**, **SFX, nhạc nền & lồng tiếng** đến **các tiện ích xử lý asset** — nổi bật nhất ở **Pixel art, thiết kế nhân vật và hoạt ảnh khung hình**.

- **Công cụ & hướng dẫn miễn phí tích hợp sẵn (không cần tài khoản, không cần API Key):** Tích hợp Xưởng hiệu ứng procedural (`vfx/`, hỗ trợ xuất Godot 4), 405 SFX game tổng hợp bằng mã (`sfx/`), tách thành phần bất quy tắc, đổi màu pixel với 90 bảng màu dựng sẵn, tạo normal map cục bộ, xem trước bản đồ ngoại tuyến (`scripts/`), **bộ công cụ phân lớp kết hợp & vật lý mềm Live2D** độc lập (`tutorials/live2d/`, gồm bản xem trước tương tác ngoại tuyến, xuất PSD phân lớp và xuất ZIP di động), cùng bộ **hướng dẫn quy trình sản xuất game bằng tiếng Anh** (`tutorials/`: hướng dẫn game Pixel art, thiết kế nhân vật, hoạt ảnh khung hình & hậu kỳ, chuyển HD sang pixel, tách lớp, hoàn thiện bản đồ và tích hợp engine).
- **AIGC đám mây & thiết kế game (`/api/v2` CLI `meowa.py`):** Đăng ký tại [meowa.ai](https://meowa.ai) — **tài khoản mới được tặng credit dùng thử miễn phí** — và tạo API Key tại [Meowa API Keys](https://meowa.ai/#/api-keys). Không cần đăng ký nếu bạn chỉ dùng các công cụ và hướng dẫn miễn phí đi kèm.

## Cấu trúc thư mục

```text
skills/game-assets/
├── SKILL.md                       # Điểm vào chính: tổng quan tính năng, sơ đồ thư mục, kiểm tra trước khi chạy & định tuyến
├── meowa.py                       # CLI /api/v2 thống nhất (gồm lệnh `check` kiểm tra không tốn credit)
├── api/                           # Các trình xử lý /api/v2 theo nhóm & lớp tải xuống/client bảo mật
├── references/                    # Tài liệu API & công cụ độc lập (bắt đầu từ capability-routing.md & model-guide.md)
├── tutorials/                     # Quy trình sản xuất đầu-cuối & bộ công cụ bằng tiếng Anh (bắt đầu từ tutorials/README.md)
├── scripts/                       # Công cụ Python ngoại tuyến miễn phí (không cần tài khoản): split-components, palette-remap, normal-map, map-preview, reskin-strips
├── vfx/                           # Xưởng hiệu ứng ngoại tuyến miễn phí (Node.js 18+, không cần npm install, xuất Godot 4)
├── sfx/                           # Xưởng âm thanh ngoại tuyến miễn phí (405 SFX tổng hợp, Node.js 18+, không cần npm install)
├── assets/                        # Dữ liệu tĩnh đi kèm (90 bảng màu game, demo bố cục bản đồ)
├── agents/openai.yaml             # Metadata giao diện cho Agent
├── web_parameter_contract.json    # Hợp đồng đồng bộ tham số giữa Web <-> V2 <-> CLI
└── release.json                   # Bảng kiểm toàn vẹn SHA-256 toàn cây thư mục (artifact_policy_version: 2)
```

### Ngân sách ngữ cảnh & Bảo trì

Agent tuân thủ quy tắc ngân sách ngữ cảnh cho tệp ngoài `.md` trong [SKILL.md](skills/game-assets/SKILL.md) (chạy script/runtime đi kèm qua CLI và mở demo HTML bằng trình duyệt; chỉ đọc tệp schema nhỏ được dẫn link hoặc mã nguồn script khi cần gỡ lỗi). Toàn bộ nội dung trong `skills/game-assets/` được duy trì bằng tiếng Anh; khi thêm quy trình mới, dịch tài liệu hoặc phát hành bản cập nhật, xem [CONTRIBUTING.md](CONTRIBUTING.md) và [GLOSSARY.md](GLOSSARY.md).

## Cài đặt & Cập nhật

```bash
git clone https://github.com/Meowa-AI/meowa-skills.git
cd meowa-skills

mkdir -p "${CODEX_HOME:-$HOME/.codex}/skills/game-assets"
cp -R skills/game-assets/. "${CODEX_HOME:-$HOME/.codex}/skills/game-assets/"
```

**Thư viện phụ thuộc (chỉ cài phần bạn dùng):**

- **CLI AIGC đám mây (`meowa.py`):** Python 3 + `python3 -m pip install requests Pillow`
- **Tiện ích Python miễn phí (`scripts/`):** `split-components.py`, `palette-remap.py` và `map-preview.py` chỉ dùng **thư viện chuẩn Python 3** (không cần cài thêm); `normal-map.py` cần `numpy`, `scipy` và `Pillow`
- **Xưởng VFX & SFX ngoại tuyến miễn phí (`vfx/`, `sfx/`):** Chỉ cần tùy chọn **Node.js 18+** (engine JS đã đóng gói sẵn, **không cần `npm install`**)

Khi cập nhật bản cài đặt sẵn có, hãy thay thế sạch toàn bộ thư mục `skills/game-assets/` (không chép lẻ một tệp hay chép đè lên thư mục cũ để tránh sót tệp đã đổi tên; lưu `.env` bên ngoài thư mục skill):

```bash
git pull --ff-only
DEST="${CODEX_HOME:-$HOME/.codex}/skills/game-assets"
rm -rf "$DEST" && cp -R skills/game-assets "$DEST"
python3 "$DEST/meowa.py" check
```

## Xác thực & Kiểm tra trước khi chạy

Với quy trình AIGC đám mây, hãy đăng ký tại [meowa.ai](https://meowa.ai) (**tặng credit dùng thử miễn phí**) và tạo API Key tại [Meowa API Keys](https://meowa.ai/#/api-keys):

```bash
export MEOWA_API_KEY="ma_live_xxxxxxxxxxxxxxxxxxxx"
# (cũng chấp nhận MEOWART_API_KEY)
```

Hoặc lưu `MEOWA_API_KEY="ma_live_..."` trong tệp `.env` đã được Git bỏ qua. Không bao giờ dán khóa vào khung chat hoặc truyền trực tiếp qua dòng lệnh. (Bỏ qua bước này nếu bạn chỉ dùng các công cụ cục bộ miễn phí trong `scripts/`, `vfx/` và `sfx/`.)

Chạy lệnh kiểm tra trước khi chạy (không tốn credit) để xác minh thư viện phụ thuộc, tính toàn vẹn gói, kết nối API, phiên bản skill và tính hợp lệ của API Key:

```bash
# Kiểm tra cấu hình AIGC đám mây
python3 skills/game-assets/meowa.py check

# Kiểm tra chỉ dùng công cụ cục bộ miễn phí (không cần tài khoản / không cần mạng)
python3 skills/game-assets/meowa.py check --offline
```

## Bắt đầu nhanh

```bash
# Công cụ ngoại tuyến miễn phí (không cần API Key)
node skills/game-assets/sfx/cli.mjs render pf_coin --out ./outputs/coin.wav
node skills/game-assets/vfx/cli.cjs render ice/frost-nova --out ./outputs/frost --godot

# AIGC đám mây qua /api/v2
python3 skills/game-assets/meowa.py check
python3 skills/game-assets/meowa.py pricing
python3 skills/game-assets/meowa.py pixel templates

python3 skills/game-assets/meowa.py pixel template-generate \
  --template <preset_id> \
  --prompt "A readable pixel-art forest potion icon" \
  --aspect-ratio 1:1 \
  --output-dir ./outputs/forest-potion
```

Mỗi tác vụ hoàn tất chỉ lưu các tệp đầu ra cuối cùng đã xác thực và tệp kê khai `final_outputs.json` đã làm sạch dưới `--output-dir`. Trình chạy từ chối tải xuống không qua HTTPS, xóa thông tin xác thực khi chuyển hướng khác nguồn, kiểm tra `Content-Type` trước khi ghi dữ liệu và không bao giờ lưu phản hồi thô hay URL có chữ ký.

[Tạo mẫu đổi skin cho nhân vật Pixel art](skills/game-assets/tutorials/frame-animation/custom-reskin-templates.md). Bạn có thể giao các khung hình chưa phân nhóm hoặc đặt tên cho Agent. Agent sẽ xếp từng động tác theo hướng thành một dải ngang, đặt tên và chọn góc nhìn cùng số hướng cho mẫu. Dùng `reskin-strips.py` và Pillow để xử lý trên máy. Chạy `python3 skills/game-assets/meowa.py pixel reskin-templates --custom` để xem các mẫu đã phát hành mà bạn có quyền dùng.

[Tạo mẫu từ hoạt ảnh khung hình Meowa đã duyệt](skills/game-assets/tutorials/frame-animation/animation-to-template.md). Bạn chọn phiên bản cho từng động tác và hướng. Agent sẽ tách hoạt ảnh nhiều hướng và chỉ dùng các phiên bản bạn đã chọn để tạo mẫu đổi skin cho nhân vật khác.

## Kiểm thử xác minh ngoại tuyến

```bash
python3 -m pytest -q tests/
```

Xem [SKILL.md](skills/game-assets/SKILL.md) để biết chi tiết kiểm tra trước khi chạy, vai trò thư mục, định tuyến và quy tắc vận hành. Phát hành theo [Giấy phép MIT](LICENSE).
