# Mimari inceleme ve ilk 5 iyileştirme (2026-12-21)

Kapsam: `main` dalı, son commit `a401aff`. Yalnızca okuma ve yerel test; kod değiştirilmedi.

## 1. Mimari özet

| Katman | Klasör | Teknoloji | Rol |
| --- | --- | --- | --- |
| Alan mantığı | `pipeline/` (19 modül) | Python 3.12, DuckDB, SQLite, Parquet | Sentetik oyun olayları, görevler (Purchase Replay, Traffic Storm, Packets, Recovery, Revenue, Incident), operasyon ve güvenilirlik senaryoları |
| Yerel sunucu | `web/server.py` + `web/*.html/js` | stdlib `http.server`, 127.0.0.1 | Statik dosya + JSON API; opsiyonel bayraklarla Docker Python runner, `gh` ile uzak egzersiz, mülakat anahtarı, misafir LAN dinleyicisi |
| Statik site | `site/` (~57 dosya) | Vanilla JS/HTML/CSS, 11 sayfada ES module | Whiteboard, simülatör, Academy, Architecture Studio, Resilience/Streaming/Lakehouse lab sayfaları |
| Tarayıcı SQL | `browser_sql/` | esbuild + DuckDB-Wasm 1.30.0 | Advanced SQL editörü için paket |
| Site derleme | `scripts/build_site.py` | Python | `_site/` üretir; kanıt JSON'larını doğrular, doğrulanmamışsa derlemeyi durdurur |
| Mühendislik lab'ları | `analytics_dbt/`, `orchestration/`, `scala/`, `streaming/`, `lakehouse/`, `infra/` | dbt+DuckDB, Airflow 3.4.1, sbt/Java 17, Kafka/Spark, Delta, Terraform 1.11.4 | Her biri kendi `check.sh` / smoke betiğiyle bağımsız çalışır |
| Kanıt | `docs/evidence/` | JSON + MD | Hosted runner ölçümleri; Pages bunları yeniden oynatır, hesaplama başlatmaz |
| CI/CD | `.github/workflows/` | GitHub Actions | `ci.yml`: 5 paralel iş (test, airflow, scala, delta, terraform) → `pages.yml` ile yayın + SHA doğrulaması. Ayrıca manuel `streaming`, `resilience`, `remote-exercises` |

Güçlü yönler (doğrulandı):
- Actions SHA ile sabitlenmiş, `persist-credentials: false`, en az yetki (`contents: read`).
- Yayın beş kapıya bağlı; yayın sonrası `revision.txt` ile SHA kontrolü var.
- Docker runner sıkı kısıtlı: `--network=none`, `--read-only`, `--cap-drop=ALL`, bellek/PID/CPU sınırı.
- Sunucu varsayılan olarak loopback'e bağlanıyor; riskli özellikler bayrakla açılıyor.

## 2. Yerel doğrulama

| Kontrol | Sonuç |
| --- | --- |
| `node --test` (sizing, board review, flow model) | 20/20 geçti |
| `python -m unittest discover -s tests` (npm build olmadan) | 112 test, 4 hata, 3 atlandı |
| 4 hatanın nedeni | `site/vendor/duckdb.js` yok; testler `npm run build` çıktısına örtük bağımlı |

Tarayıcı smoke testleri, Airflow, Scala, Delta ve Terraform işleri bu oturumda çalıştırılmadı.

## 3. İlk 5 iyileştirme

### 1. Tek varlık manifesti (P1)
Sorun: Aynı `site/` dosyaları iki elle yazılmış listede tutuluyor: `web/server.py` içindeki `ASSETS` ve `scripts/build_site.py` içindeki `FILES`. URL şeması da farklı (yerelde `/architecture`, Pages'te `/architecture.html`), README bu yüzden çift link taşıyor.
Öneri: `site/manifest.json` (veya Python modülü) tek kaynak olsun; sunucu ve derleyici buradan okusun. Her iki ortamda `.html` yolları aynı çalışsın. Manifestte olmayan `site/` dosyası için test ekle.
Gerekçe: Yeni sayfa eklerken bir listeyi unutmak sessiz 404 üretir.

### 2. `web/server.py` bölünmesi (P1)
Sorun: ~27 KB, tek `Handler` sınıfında `if/elif` yönlendirme; statik dosya, JSON API, kimlik doğrulama, Docker ve `gh` çağrıları aynı dosyada.
Öneri: Yol → işleyici tablosu; `web/routes/` altında `static`, `missions`, `labs`, `presenter` modülleri. Güvenlik açısından hassas uçlar (script runner, remote exercises, interview) ayrı modülde ve ortak bir yetki dekoratörüyle.
Gerekçe: İnceleme ve test kolaylaşır; yetki kontrolünün atlanma riski azalır.

### 3. Statik kalite araçları ve bağımlılık güncelleme (P1)
Sorun: `pyproject.toml`, ruff, mypy, ESLint, `LICENSE`, Dependabot/Renovate yok. Actions SHA ile sabit; bu iyi ama güncelleme otomasyonu olmadan eskir. `scala` ve `terraform` işlerinde `checkout` satırında sürüm yorumu yok.
Öneri: `pyproject.toml` + ruff (lint+format), JS için ESLint (flat config), `.github/dependabot.yml` (github-actions, pip, npm). CI'a ayrı, hızlı bir `lint` işi.
Gerekçe: 10.8k satır Python/JS için şu an tek güvence test; stil ve ölü kod hataları erken yakalanmıyor.

### 4. Test hermetikliği (P2)
Sorun: `unittest discover` npm build çıktısı olmadan 4 hata veriyor. CI'da sıralama sayesinde geçiyor, yerelde yeni katılan biri için kırmızı başlıyor.
Öneri: Bu testlerde `site/vendor/duckdb.js` yoksa `skipUnless` ya da sahte (stub) vendor dosyası; README'de tek komutlu `make test` / `scripts/check.sh`.
Gerekçe: "Yerelde yeşil = CI'da yeşil" sözleşmesi.

### 5. Tarayıcı güvenlik başlıkları ve herkese açık doküman temizliği (P2)
Sorun: 14 `site/*.html` sayfasının hiçbirinde Content-Security-Policy yok; yerel sunucu `X-Content-Type-Options`, `Referrer-Policy` göndermiyor. `docs/BUILD-PLAN.md` herkese kapalı chatgpt.com sayfalarına bağlanıyor. `streaming.yml` artık kullanılmayan `codex/streaming-validation` dalını dinliyor (varsayım: dal aktif değil).
Öneri: Pages başlık ayarına izin vermediği için `<meta http-equiv="Content-Security-Policy">` ekle (WASM için `'wasm-unsafe-eval'`); sunucuya ortak başlıklar. BUILD-PLAN linklerini repo içi belgeyle değiştir. Eski dal tetikleyicisini kaldır.
Gerekçe: Portföy, kod okuyan işe alımcıya güvenlik farkındalığını da gösterir.

## Kaynaklar
- GitHub Pages özel HTTP başlığı desteklemiyor (topluluk tartışması): https://github.com/orgs/community/discussions/54257
- CSP `script-src` ve `'wasm-unsafe-eval'`: https://developer.mozilla.org/docs/Web/HTTP/Headers/Content-Security-Policy/script-src
- Dependabot yapılandırması: https://docs.github.com/en/code-security/dependabot/working-with-dependabot/dependabot-options-reference
- Actions'ı SHA ile sabitleme: https://docs.github.com/en/actions/security-for-github-actions/security-guides/security-hardening-for-github-actions
- Ruff: https://docs.astral.sh/ruff/
