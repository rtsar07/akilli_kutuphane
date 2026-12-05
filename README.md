# Akıllı Kütüphane — MVC Web Uygulaması

SQLite veritabanı ve **MVC (Model-View-Controller)** mimarisi kullanılarak Python standart kütüphanesi ile geliştirilmiş, harici bağımlılık gerektirmeyen akıllı kütüphane yönetim ve ödünç takip web uygulamasıdır.

## Temel Özellikler

- **Üye & Yönetici (Admin) Sistemi**
  - Üye kayıt olma (`/register`) ve kullanıcı adı veya e-posta ile giriş (`/login`).
  - Rol tabanlı yetkilendirme (`admin` ve `user`), `PBKDF2-HMAC-SHA256` + salt parola güvenliği, SQLite tabanlı oturumlar ve CSRF koruması.
- **Akıllı Kütüphane Kataloğu**
  - Kitap adı, yazar, ISBN, raf kodu ve açıklama üzerinden akıllı arama; kategori, müsaitlik (`Sadece Müsaitler`) ve popülerlik/yıl/alfabetik sıralama.
  - Kullanıcının geçmiş ödünç tercihlerine veya benzer kategoriye göre **Akıllı Kitap Önerileri**.
- **Admin Onaylı Ödünç Alma ve İade Süreci**
  - Üye ödünç talebi gönderdiğinde (`pending_borrow`) stok hemen düşmez; **Admin onayladığında** stok atomik işlemle güncellenir ve son teslim tarihi atanır.
  - Üye iade talebi gönderdiğinde (`pending_return`) stok hemen artmaz; **Admin iadeyi onayladığında** kitap teslim alınır (`returned`) ve stok geri eklenir.
  - Admin hem ödünç hem iade taleplerini not ekleyerek onaylayabilir veya reddedebilir/geri çevirebilir.
- **Gecikme Takibi & Bildirimler**
  - Son teslim tarihi geçen kitaplar hem üye hem admin ekranında otomatik vurgulanır.
  - Onay, ret ve teslim durumu değişiklikleri kullanıcıya bildirim olarak düşer.
- **Yönetici Paneli (`/admin`)**
  - Canlı istatistik kartları (KPI), kategori dağılımı, kitap ekleme/düzenleme/silme (ödünçteki kitap silme korumalı), onay kuyruğu ve üye listesi.

## Kurulum ve Çalıştırma

Python 3.13+ (veya 3.10+) dışında harici bir paket kurulumuna gerek yoktur.

```powershell
python app.py
```

Sunucu başlatıldığında `library.db` otomatik oluşturulur ve örnek Türkçe kitaplar ile test hesapları yüklenir. Tarayıcıdan şu adresi açın:

- **URL:** `http://127.0.0.1:8000`

### Hazır Test Hesapları

| Rol | Kullanıcı Adı | Şifre |
| --- | --- | --- |
| Admin (Yönetici) | `admin` | `admin123` |
| Üye (Ayşe) | `ayse` | `123456` |
| Üye (Mehmet) | `mehmet` | `123456` |

## Klasör Yapısı (MVC)

```text
akilli kutuphane/
├── app.py                     # Ana sunucu giriş noktası ve URL-Controller yönlendirmeleri
├── config.py                  # Uygulama ayarları (port, oturum süresi, varsayılan ödünç günü)
├── core/
│   ├── database.py            # SQLite şema oluşturma, parola hashleme, örnek veri (seed)
│   ├── router.py              # HTTP metot ve yol parametrelerini çözen MVC yönlendirici
│   └── template.py            # XSS korumalı HTML şablon motoru
├── models/
│   ├── user_model.py          # Kullanıcı kimlik doğrulama, kayıt, oturum ve üye istatistikleri
│   ├── book_model.py          # Kitap CRUD, akıllı arama ve öneri algoritması
│   ├── loan_model.py          # Ödünç/iade talepleri, admin onay/ret işlemleri ve dashboard metrikleri
│   └── notification_model.py  # Üye bildirimleri
├── controllers/
│   ├── base_controller.py     # İstek bağlamı, oturum/rol koruması, CSRF, flash mesajları
│   ├── auth_controller.py     # Giriş, kayıt ve çıkış işlemleri
│   ├── book_controller.py     # Katalog ve kitap detay sayfaları
│   ├── loan_controller.py     # Üye ödünç/iade talepleri ve bildirim okuma
│   └── admin_controller.py    # Admin dashboard, kitap yönetimi ve onay kuyruğu
├── views/
│   ├── layouts/base.html      # Ortak üst menü, bildirim rozetleri ve sayfa düzeni
│   ├── auth/                  # Giriş ve kayıt sayfaları
│   ├── books/                 # Katalog ve kitap detay sayfaları
│   ├── loans/                 # Kitaplarım & Taleplerim sayfası
│   └── admin/                 # Yönetici paneli, kitap formu, onay kuyruğu ve üyeler
├── static/
│   ├── css/style.css          # Arayüz stilleri
│   └── js/app.js              # Hızlı demo hesap doldurma ve silme onayı yardımcıları
└── tests/
    └── test_mvc_flow.py       # Uçtan uca MVC entegrasyon testleri
```

## Veritabanı Şeması (`library.db`)

- `users`: Üye ve admin kullanıcı bilgileri (`role`: `admin` | `user`).
- `sessions`: Kalıcı oturumlar ve CSRF anahtarları.
- `books`: Kitap kataloğu, raf kodu, toplam ve müsait kopya sayıları.
- `loan_requests`: Ödünç ve iade süreci durumları (`pending_borrow`, `borrowed`, `pending_return`, `returned`, `rejected`).
- `notifications`: Üye bilgilendirme kayıtları.

## Testleri Çalıştırma

```powershell
python -m unittest discover -s tests -v
```
