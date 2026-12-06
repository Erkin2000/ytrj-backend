# Jamg'arma Platform (YTRJ-EP): arizalar API (e-yoshlar.uz uchun)

## 1. Umumiy

- Tashkilot va tizim nomi: Yoshlar tadbirkorligini rivojlantirish davlat maqsadli jamg'armasi,
  "Jamg'arma Platform" (YTRJ-EP): moliyalashtirish arizalari platformasi.
- Texnik aloqa (ism, telefon, Telegram): Jamg'arma backend jamoasi. Aloqa uchun jamoaning umumiy Telegram
  guruhi taklif qilinadi: integratsiya bo'yicha savollar va `X-Request-ID` lar shu yerda ko'rib chiqiladi.
  Guruh havolasi va mas'ul shaxs kalit bilan birga alohida kanal orqali beriladi.
- Base URL:
  - test: `https://test-api.yoshlarfondi.uz` (taklif etilgan manzil). Test muhitda faqat soxta ma'lumot
    bo'ladi, `YIA_APPLICATIONS_PUSH_URL` sizning test portalingizga qaratiladi;
  - production: `https://api.yoshlarfondi.uz`.

Arizalar haqida qisqacha: fuqaro (YIA SSO orqali kirgan) Jamg'arma **mahsulotlaridan** biri bo'yicha ariza
yaratadi va anketani to'ldiradi. Ariza yuborilgach KATM skoringi, Jamg'arma, Kengash va bank bosqichlaridan o'tadi.
Sizga **barcha** arizalar beriladi, qoralamalar (`draft`) ham kiradi.

## 2. Auth (biz sizga qanday kiramiz)

- Usul: API key. Tizimda tashqi tizimlar uchun boshqa auth mexanizmi yo'q, shuning uchun 4.1-banddagi variant
  qurildi.
- So'rovdagi sarlavha misoli: `Authorization: Bearer yfk_…` (kalit 32 bayt tasodifiy qiymat, `yfk_` prefiksi bilan).
  Kalit URL parametrida qabul qilinmaydi.
- Kalit qanday beriladi va almashtiriladi:
  - kalitni `python -m src.yia.cli create-key --name "…"` buyrug'i yaratadi. Bazada faqat SHA-256 hash saqlanadi,
    kalitning o'zi bir marta ko'rsatiladi va sizga alohida xavfsiz kanal orqali beriladi;
  - almashtirish: yangi kalit beriladi, eskisiga muddat qo'yiladi
    (`python -m src.yia.cli expire-key <id> --hours 48`). Muddat tugaguncha ikkala kalit ham ishlaydi;
  - darhol bekor qilish: `expire-key <id>` (`--hours` siz).
- IP ro'yxati: endpointlar faqat `YIA_LIST_ALLOWED_IPS` sozlamasidagi IP yoki CIDR'lardan ochiladi. Ro'yxat bo'sh
  bo'lsa, hamma uchun yopiq. IP sizning TCP ulanishingizdan olinadi: `X-Forwarded-For` header'i hisobga
  olinmaydi. Hozircha bizning tarmoq shlyuzimiz (`89.249.63.115`) mijoz IP'sini o'z ichki manzili bilan
  almashtiradi, shuning uchun vaqtincha shlyuz manzili ochilgan va kirish asosan API kalit bilan himoyalangan.
  Shlyuz haqiqiy IP'ni o'tkazadigan qilib sozlangach, ro'yxatga faqat sizning chiquvchi IP'ingiz qo'yiladi:
  uni bizga yuboring (test va production uchun alohida).
- Tekshiruv tartibi: avval IP (403), keyin kalit (401), keyin so'rovlar limiti (429).
- 401 va 403 javoblari misoli:

```http
HTTP/1.1 401 Unauthorized
Content-Type: application/json
X-Request-ID: 0b6f0a3e-6d0c-4a43-9f39-2f8a3b1c7d10

{"success": false, "request_id": "0b6f0a3e-6d0c-4a43-9f39-2f8a3b1c7d10",
 "error": {"code": "invalid_token", "message": "API key is invalid or expired."}}
```

```http
HTTP/1.1 403 Forbidden
Content-Type: application/json
X-Request-ID: 6e1d2c3b-0a9f-4e8d-b7c6-a5f4e3d2c1b0

{"success": false, "request_id": "6e1d2c3b-0a9f-4e8d-b7c6-a5f4e3d2c1b0",
 "error": {"code": "ip_not_allowed", "message": "Requests from this IP address are not allowed."}}
```

## 3. List endpoint

- Metod va to'liq yo'l: `GET {BASE}/api/v1/yia/applications`
- Parametrlar:

| Nomi | Turi | Majburiy | Standart | Qoidasi |
|---|---|---|---|---|
| `limit` | integer | yo'q | 100 | 1..500. Chegaradan tashqari yoki son bo'lmasa 400 `invalid_request` |
| `updated_from` | ISO 8601 sana-vaqt | yo'q | yo'q (eng boshidan) | `updated_at >= updated_from`. Vaqt mintaqasisiz qiymat Toshkent vaqti (+05:00) deb olinadi. `+` belgisini `%2B` ko'rinishida yuboring (kodlanmagan `+` bo'sh joyga aylanadi, buni ham to'g'ri o'qiymiz). Noto'g'ri format bo'lsa 400 |
| `cursor` | string | yo'q | yo'q | Oldingi javobdagi `next_cursor`. Berilsa `updated_from` hisobga olinmaydi. Buzilgan kursor uchun 400 `invalid_cursor` |

- `curl` misoli:

```bash
curl -sS -H "Authorization: Bearer $YIA_KEY" \
  "https://api.yoshlarfondi.uz/api/v1/yia/applications?limit=100&updated_from=2026-12-01T00:00:00%2B05:00"
```

- Javob misoli (soxta ma'lumot; birinchi ariza `attachments` bilan, ikkinchisi o'chirilgan). `details` va
  `applicant.details.profile` qisqartirilgan: to'liq kalitlar ro'yxati 4-bo'limda.

```json
{
  "items": [
    {
      "id": "1201",
      "number": "JG-2026-001201",
      "type": {"code": "product_5", "name": "Yoshlar tadbirkorligi uchun imtiyozli kredit"},
      "status": {"code": "fund_review", "name": "Jamgʻarma koʻrib chiqmoqda"},
      "created_at": "2026-12-04T10:15:30.000000+05:00",
      "updated_at": "2026-12-04T11:00:00.123456+05:00",
      "is_deleted": false,
      "text": null,
      "applicant": {
        "pinfl": "12345678901234",
        "last_name": null,
        "first_name": null,
        "patronymic": null,
        "full_name": "TESTOV TEST TESTOVICH",
        "birth_date": "2001-05-17",
        "gender": "male",
        "passport": "AA1234567",
        "phone": "+998901234567",
        "email": "test@example.com",
        "address": {
          "region_soato": null,
          "region_name": "Toshkent shahri",
          "district_soato": null,
          "district_name": null,
          "makhalla_name": null,
          "text": null
        },
        "details": {
          "inn": "123456789",
          "profile": {
            "id": 68, "username": "12345678901234", "sso_sub": "00000000-0000-0000-0000-000000000000",
            "full_name": "TESTOV TEST TESTOVICH", "pinfl": "12345678901234", "phone": "+998901234567",
            "passport_number": "AA1234567", "inn": "123456789", "email": "test@example.com",
            "gender": "MALE", "date_of_birth": "2001-05-17", "status": "ACTIVE", "role_id": 10,
            "bank_id": null, "organization": null, "region": "Toshkent shahri",
            "is_direction_admin": false, "created_at": "2026-11-30T09:00:00.000000+05:00"
          }
        }
      },
      "attachments": [
        {
          "id": "field-41",
          "name": "biznes-reja.pdf",
          "mime_type": "application/pdf",
          "size": 182044,
          "url": "https://api.yoshlarfondi.uz/api/v1/yia/applications/1201/files/field-41"
        }
      ],
      "details": {
        "applicant_id": 68,
        "product_id": 5,
        "subject_type": "SELF_EMPLOYED",
        "bank_id": 1,
        "submitted_at": "2026-12-04T10:20:00.000000+05:00",
        "scoring_retry_required": false,
        "rejection_reason": null,
        "product": {
          "id": 5, "status": "PUBLISHED",
          "name": {"uz": "Yoshlar tadbirkorligi uchun imtiyozli kredit", "ru": "…", "en": "…"},
          "category": {"id": 2, "name": {"uz": "Kreditlar", "ru": "…", "en": "…"}}
        },
        "bank": {"id": 1, "code": "microcreditbank", "name": "Microcreditbank", "official_name": "…",
                 "allowed_subject_types": ["YATT", "SELF_EMPLOYED"], "is_active": true, "sort_order": 1,
                 "created_at": "…", "updated_at": "…"},
        "form": [
          {
            "stage_id": 90, "number": 1, "visible": true,
            "name": {"uz": "Loyiha", "ru": "Проект", "en": "Project"},
            "fields": [
              {"field_id": 370, "field_type": "NUMBER", "is_required": true, "visible": true,
               "name": {"uz": "Summa", "ru": "Сумма", "en": "Amount"},
               "value": "150000000", "selected_options": [], "attachment_ids": [],
               "updated_at": "2026-12-04T10:18:00.000000+05:00"},
              {"field_id": 371, "field_type": "FILE", "is_required": true, "visible": true,
               "name": {"uz": "Biznes-reja", "ru": "Бизнес-план", "en": "Business plan"},
               "value": null, "selected_options": [], "attachment_ids": ["field-41"], "updated_at": null}
            ]
          }
        ],
        "status_history": [
          {"id": 9, "application_id": 1201, "from_status": null, "to_status": "DRAFT", "event": "created",
           "comment": "…", "actor_id": 68, "actor_role": "APPLICANT", "actor": {"id": 68, "full_name": "…"},
           "created_at": "2026-12-04T10:15:30.000000+05:00"}
        ],
        "scoring_attempts": [
          {"id": 1, "application_id": 1201, "provider": "KATM", "result": "PASSED", "eligibility_passed": true,
           "details": {"…": "…"}, "error_message": null, "recorded_by_id": null, "recorded_by": null,
           "created_at": "2026-12-04T10:20:01.000000+05:00"}
        ],
        "council_assignments": [], "bulletins": [], "founders": [],
        "demand_document": null, "resource_allocation": null,
        "bank_accepted_by": null, "bank_decided_by": null, "sent_to_council_by": null
      }
    },
    {
      "id": "1187",
      "number": "JG-2026-001187",
      "type": {"code": "product_7", "name": "Grant olish uchun ariza"},
      "status": {"code": "draft", "name": "Qoralama"},
      "created_at": "2026-12-03T16:00:00.000000+05:00",
      "updated_at": "2026-12-04T11:05:12.000001+05:00",
      "is_deleted": true,
      "text": null,
      "applicant": {"pinfl": "98765432109876", "full_name": "NAMUNOV NAMUNA", "…": "…"},
      "attachments": [],
      "details": {"…": "o'chirilgan paytdagi oxirgi holat"}
    }
  ],
  "next_cursor": "eyJ1IjoiMjAyNi0xMi0wNFQwNjowNToxMi4wMDAwMDErMDA6MDAiLCJpIjoxMTg3fQ"
}
```

- Kursor ichida nima bor, qaysi indeks ishlatiladi: base64url (paddingsiz) JSON
  `{"u": "<updated_at, UTC, mikrosekundgacha>", "i": <ariza id>}`. Muddati tugamaydi. Indekslar:
  `ix_applications_updated_at_id (updated_at, id)` va `ix_yia_application_tombstones_updated_at_id
  (updated_at, application_id)`. So'rov: `WHERE (updated_at, id) > (:u, :i) ORDER BY updated_at, id LIMIT …`.
  O'chirilgan arizalar alohida jadvalda (`yia_application_tombstones`) turadi va bir xil tartibda qo'shib
  beriladi. **`id` son sifatida tartiblanadi** (`"9"` < `"10"`): JSON'da `id` qator, bazada esa butun son.
- Limitlar: eng katta `limit` = 500. Bitta kalit uchun daqiqasiga 120 ta so'rov (`YIA_LIST_RATE_LIMIT_PER_MINUTE`,
  har bir server jarayonida alohida hisoblanadi). Oshib ketsa 429 va `Retry-After` qaytadi.
- Xato javoblari formati: `{"success": false, "request_id": "…", "error": {"code": "…", "message": "…"}}`,
  `X-Request-ID` sarlavhasi bilan. Muvaffaqiyatli javoblarda ham `X-Request-ID` bor.

| HTTP | `error.code` | Qachon |
|---|---|---|
| 400 | `invalid_request` | `limit` yoki `updated_from` noto'g'ri |
| 400 | `invalid_cursor` | Kursor buzilgan |
| 401 | `invalid_token` | Kalit yo'q, noto'g'ri yoki muddati o'tgan |
| 403 | `ip_not_allowed` | IP ruxsat etilmagan |
| 404 | `not_found` | Fayl topilmadi (faqat fayl endpointida) |
| 429 | `rate_limited` | So'rovlar limiti oshdi, `Retry-After` (soniya) bilan |
| 500 | `internal_error` | Ichki xato. **Tana formati boshqacha**: `{"success": false, "message": "Internal server error", "code": "internal_error", "errors": null}` (7-bo'lim) |

- Ilova faylni yuklab olish: `GET {BASE}/api/v1/yia/applications/{ariza_id}/files/{attachment_id}`. Auth, IP va
  limit list bilan bir xil. Javob faylning o'zi, `Content-Type` va `Content-Disposition` bilan. Fayl topilmasa
  yoki boshqa arizaga tegishli bo'lsa 404. `attachments[].url` aynan shu manzil.

```bash
curl -sS -H "Authorization: Bearer $YIA_KEY" -o biznes-reja.pdf \
  "https://api.yoshlarfondi.uz/api/v1/yia/applications/1201/files/field-41"
```

## 4. Maydonlar lug'ati

Barcha sana-vaqtlar `YYYY-MM-DDTHH:MM:SS.ffffff+05:00` ko'rinishida (doim mikrosekund bilan), sanalar
`YYYY-MM-DD`. Pul summalari aniqlik yo'qolmasligi uchun **qator** (`"150000000.50"`). Enum qiymatlari
bazada qanday bo'lsa shunday (katta harflar bilan, masalan `SELF_EMPLOYED`).

### 4.1. Standart maydonlar

| Maydon | Tur | `null` | Ma'nosi | Misol |
|---|---|---|---|---|
| `id` | string | yo'q | `applications.id` (o'zgarmaydi, qayta ishlatilmaydi) | `"1201"` |
| `number` | string | yo'q | Ariza raqami | `"JG-2026-001201"` |
| `type.code` | string | yo'q | `product_<mahsulot id>`. Mahsulotsiz eski arizalar uchun `legacy_form` | `"product_5"` |
| `type.name` | string | yo'q | Mahsulot nomi (uz, bo'lmasa ru) | |
| `status.code` | string | yo'q | Holat (5-bo'lim) | `"fund_review"` |
| `status.name` | string | yo'q | Holat nomi (uz) | |
| `created_at` | datetime | yo'q | Ariza yaratilgan vaqt | |
| `updated_at` | datetime | yo'q | Oxirgi o'zgarish (4.3) | |
| `is_deleted` | boolean | yo'q | O'chirilgan ariza | `false` |
| `text` | string | ha | `project_description`: faqat eski (mahsulotsiz) anketada. Mahsulot arizalarida matn anketa maydonlarida (`details.form`) | `null` |
| `applicant.pinfl` | string | ha* | JShShIR, 14 raqam | |
| `applicant.last_name`, `first_name`, `patronymic` | — | doim `null` | Alohida saqlanmaydi | |
| `applicant.full_name` | string | ha | F.I.Sh. (YIA SSO'dan kelgandek) | |
| `applicant.birth_date` | date | ha | | |
| `applicant.gender` | string | ha | `male` / `female` | |
| `applicant.passport` | string | ha | Seriya va raqam | `"AA1234567"` |
| `applicant.phone` | string | ha | `+998XXXXXXXXX` | |
| `applicant.email` | string | ha | | |
| `applicant.address` | object | ha | Faqat `region_name` to'ldiriladi (YIA SSO profilidagi viloyat nomi). Viloyat yo'q bo'lsa butun `address` `null` | |
| `applicant.address.region_soato`, `district_soato`, `district_name`, `makhalla_name`, `text` | — | doim `null` | Saqlanmaydi | |
| `attachments[]` | array | yo'q | Ariza fayllari (pastda) | |

\* `pinfl` tizimda majburiy emas (`users.pinfl` nullable), lekin YIA SSO orqali kirgan har bir arizachida bor
(4.4).

`attachments[].id` `<tur>-<id>` ko'rinishida:

| Tur | Manba jadval | Nima |
|---|---|---|
| `field-N` | `application_field_files` | Anketaning PHOTO / FILE maydoniga yuklangan fayl (`details.form[].fields[].attachment_ids` bilan bog'lanadi) |
| `document-N` | `application_documents` | Eski anketa hujjati (PDF/DOCX) |
| `photo-N` | `application_photos` | Eski anketa fotosurati |
| `demand-N` | `demand_documents` | "Talab tasdiqlandi" hujjati (fayl yaratilgan bo'lsa). `size` = `null` |
| `bulletin-N` | `bulletins` | Arizaga oid Kengash byulleteni fayli |

### 4.2. `details` kalitlari

`applications` jadvalining standart maydonlarga tushmagan **barcha** ustunlari o'z nomlari bilan:

| Kalit | Tur | `null` | Ma'nosi |
|---|---|---|---|
| `applicant_id` | integer | yo'q | Arizachi foydalanuvchisi id (`users.id`) |
| `product_id` | integer | ha | Mahsulot id (eski arizalarda `null`) |
| `subject_type` | string | ha | `YATT` (YaTT), `MCHJ` (MChJ), `SELF_EMPLOYED` (o'zini o'zi band qilgan), `COOPERATIVE` |
| `legal_name` | string | ha | Yuridik nom |
| `bank_id` | integer | ha | Tanlangan bank |
| `company_inn`, `director_full_name`, `director_passport`, `director_phone`, `director_date_of_birth` | string / date | ha | Eski anketa: korxona va rahbar |
| `project_requested_amount`, `project_total_cost` | string (summa) | ha | Eski anketa: so'ralgan summa, loyiha qiymati |
| `project_loan_term_months`, `project_jobs_count` | integer | ha | Eski anketa: muddat (oy), ish o'rinlari |
| `location_lat`, `location_lng` | string (son) | ha | Eski anketa: faoliyat joyi koordinatalari |
| `location_region`, `location_district`, `location_makhalla`, `location_address` | string | ha | Eski anketa: faoliyat joyi (yashash manzili emas) |
| `location_confirmed` | boolean | yo'q | Eski anketa: joy tasdiqlangan |
| `submitted_at` | datetime | ha | Yuborilgan vaqt |
| `scoring_retry_required` | boolean | yo'q | KATM texnik xatosi: skoring qayta kutilmoqda |
| `scoring_error_message` | string | ha | Skoring texnik xatosi matni |
| `sent_to_bank_at`, `bank_accepted_at`, `bank_decided_at` | datetime | ha | Bank bosqichi vaqtlari |
| `bank_accepted_by_id`, `bank_decided_by_id` | integer | ha | Bank xodimlari (`users.id`) |
| `bank_decision` | string | ha | `APPROVED` / `REJECTED` |
| `bank_decision_reason` | string | ha | Bank qarori sababi |
| `sent_to_council_at`, `council_decided_at` | datetime | ha | Kengash bosqichi |
| `sent_to_council_by_id` | integer | ha | Kengashga yuborgan xodim |
| `council_reject_reason` | string | ha | Kengash rad etish sababi |
| `fund_decided_by_id`, `fund_decided_at`, `fund_reject_reason` | integer / datetime / string | ha | Jamg'arma qarori |
| `completed_at` | datetime | ha | Yakunlangan vaqt |

Qo'shimcha (bog'liq jadvallardan) kalitlar:

| Kalit | Tur | `null` | Ma'nosi |
|---|---|---|---|
| `rejection_reason` | string | ha | Rad etilgan holatlar uchun sabab (Jamg'arma / bank / Kengash sababi yoki skoring xabari) |
| `product` | object | ha | `{id, status, name: {uz, ru, en}, category: {id, name: {uz, ru, en}}}` |
| `bank` | object | ha | `banks` jadvalining barcha ustunlari: `id, code, name, official_name, allowed_subject_types[], is_active, sort_order, created_at, updated_at` |
| `form[]` | array | yo'q | Anketa javoblari bosqichlar bo'yicha: `{stage_id, number, name{uz,ru,en}, visible, fields[]}`. Javobsiz maydonlar kiritilmaydi |
| `form[].fields[]` | array | yo'q | `{field_id, field_type, name{uz,ru,en}, is_required, visible, value, selected_options[{id, name{…}}], attachment_ids[], updated_at}`. `value` normallashtirilgan qator: NUMBER `"150000000"`, DATE `"2026-01-31"`, PHONE `"+998…"`, SELECT/RADIO variant id, CHECKBOX vergul bilan id'lar (`"31,32"`). `visible=false`: javob shart bo'yicha yashiringan maydonda qolgan |
| `founders[]` | array | yo'q | `application_founders`: `id, application_id, full_name, passport_number, date_of_birth, created_at` |
| `status_history[]` | array | yo'q | `application_status_history`: `id, application_id, from_status, to_status, event, comment, actor_id, actor_role, created_at` + `actor{id, full_name}` |
| `scoring_attempts[]` | array | yo'q | `application_scoring_attempts`: `id, application_id, provider, result (PASSED/FAILED/TECHNICAL_ERROR), eligibility_passed, details (JSON, skoring tafsiloti), error_message, recorded_by_id, created_at` + `recorded_by{id, full_name}` |
| `council_assignments[]` | array | yo'q | `application_council_assignments`: `id, application_id, council_member_id, assigned_by_id, assigned_at, decision (APPROVED/REJECTED), reason, decided_at` + `council_member{…}`, `assigned_by{…}` |
| `demand_document` | object | ha | `demand_documents`: `id, application_id, number, status (CREATED/GENERATED/REVOKED), issued_at` + `attachment_id` |
| `resource_allocation` | object | ha | `resource_allocations`: `id, application_id, amount, currency, reference_number, details, allocated_by_id, allocated_at` + `allocated_by{…}` |
| `bulletins[]` | array | yo'q | Arizaga oid Kengash byulletenlari (`bulletins`): `id, number, public_id, name, description, application_id, status, send_at, published_at, deadline_at, completed_at, file_name, file_content_type, file_size, file_sha256, created_by_id, published_by_id, cancelled_at, cancelled_by_id, cancel_reason, created_at, updated_at` + `attachment_id` + `signatures[]` |
| `bulletins[].signatures[]` | array | yo'q | `bulletin_signatures` (Kengash a'zolari ovozlari, E-IMZO bilan): `id, bulletin_id, council_member_id, member_full_name, assigned_at, viewed_at, file_viewed_at, decision (AGREE/AGAINST), comment, signed_at, cert_pinfl, cert_full_name, cert_serial_number, cert_valid_from, cert_valid_to, cert_tin, eimzo_request_id, document_hash` |
| `bank_accepted_by`, `bank_decided_by`, `sent_to_council_by` | object | ha | `{id, full_name}`: tegishli `*_by_id` xodim |

### 4.3. `applicant.details` kalitlari

| Kalit | Tur | `null` | Ma'nosi |
|---|---|---|---|
| `inn` | string | ha | STIR (arizadagi nusxa, bo'lmasa profil) |
| `profile` | object | ha | Arizachining **joriy** profili (`users`): `id, username, sso_sub (YIA SSO sub), full_name, pinfl, phone, passport_number, inn, email, gender, date_of_birth, status, role_id, bank_id, organization, region, is_direction_admin, created_at` |

### 4.4. Jadvallar va ustunlar

- Ariza va arizachiga oid jadvallar: `applications`, `application_field_values`, `application_field_files`,
  `application_documents`, `application_photos`, `application_founders`, `application_status_history`,
  `application_scoring_attempts`, `application_council_assignments`, `demand_documents`, `resource_allocations`,
  `bulletins`, `bulletin_signatures`, `users`, hamda ma'lumotnomalar `products`/`product_*` (nomlar, anketa
  tuzilishi) va `banks`. Har bir ustun qaysi kalitga tushishi 4.1–4.3 da ko'rsatilgan.
- Yuborilmaydigan ustunlar:
  - `users.hashed_password`: parol hash'i, maxfiy qiymat;
  - `users.last_login_at`, `users.updated_at`: arizachi ma'lumoti emas, har kirishda o'zgaradi (aks holda har
    kirish fuqaroning barcha arizalarini "o'zgargan" qilib qo'yardi);
  - `storage_path` (fayl jadvallari), `demand_documents.file_path`, `bulletins.file_path`: serverdagi disk yo'li.
    Ularning o'rniga `attachments[].url` beriladi;
  - `application_field_values` ustunlari (`id, application_id, field_id, value, updated_at`) alohida emas,
    `details.form` ichida beriladi.
- Arizachi ma'lumoti ariza paytidagi nusxami yoki joriy profilmi: **ariza yaratilgan paytdagi nusxa**
  (`applications.applicant_*`). Eski arizalarda nusxada qiymat bo'lmasa, joriy profildagi qiymat olinadi.
  `address.region_name` va `applicant.details.profile` doim joriy profildan.
- `updated_at` qaysi o'zgarishlarda yangilanadi: bazadagi triggerlar orqali, quyidagilarning har qanday
  o'zgarishida: arizaning o'zi (holat ham), anketa javoblari, fayllar, eski anketa hujjatlari, rasmlari va
  muassislari, holat tarixi, skoring, Kengash topshiriqlari, talabnoma, mablag' ajratish, arizaga oid byulletenlar
  va ularning imzolari, arizachi profili (4.4 dagi istisnolardan tashqari). Qiymat `clock_timestamp()`,
  mikrosekund aniqligida.
  **Yangilanmaydi:** mahsulot, bank, anketa maydoni yoki variant **nomi** o'zgarganda (bu ma'lumotnomalar ko'p
  arizalarga umumiy). Ular yangi nom bilan arizaning keyingi o'zgarishida keladi.
- JShShIR'siz arizachilar bormi: YIA SSO orqali kirgan fuqarolarda JShShIR doim bor. Texnik jihatdan
  `users.pinfl` bo'sh bo'lishi mumkin (masalan, parol bilan kiradigan ichki foydalanuvchi ariza yaratgan bo'lsa),
  shunda `applicant.pinfl` `null` keladi. Amalda bunday holat kutilmaydi.
- Arizalar jismonan o'chiriladimi: **ha**, ikki holatda: fuqaro o'z qoralamasini o'chirganda va Super Admin
  arizani butunlay o'chirganda (purge). Ikkala holatda ham o'chirishdan oldin, shu tranzaksiyaning o'zida,
  arizaning oxirgi to'liq holati `yia_application_tombstones` jadvaliga yoziladi. List va push uni
  `is_deleted: true`, `updated_at` = o'chirilgan vaqt va `attachments: []` bilan qaytaradi (fayllar ariza bilan
  birga o'chiriladi). `details` ichidagi `attachment_ids` / `attachment_id` eski id'larni ko'rsatishi mumkin, ular
  endi 404 qaytaradi.

## 5. Ma'lumotnomalar

- Ariza turlari: tur — bu Jamg'arma **mahsuloti**. Mahsulotlarni Jamg'arma operatori admin panelda yaratadi, ro'yxat
  o'zgarib turadi.

| `type.code` | `name` | Izoh |
|---|---|---|
| `product_<id>` | Mahsulot nomi (uz) | Har bir mahsulot uchun alohida. To'liq ma'lumot `details.product` da (ru/uz/en nomlar, kategoriya) |
| `legacy_form` | Moliyalashtirish uchun ariza (eski anketa) | Mahsulotlar paydo bo'lishidan oldingi arizalar |

- Holatlar (`status.code` = bazadagi qiymat kichik harflarda):

| `status.code` | `name` | Yakuniymi | Qaysi holatlarga o'tadi |
|---|---|---|---|
| `draft` | Qoralama | yo'q | `submitted` (yoki fuqaro o'chiradi: `is_deleted`) |
| `submitted` | Yuborilgan | yo'q | `scoring_in_progress` |
| `scoring_in_progress` | Skoring tekshiruvida | yo'q | `scoring_failed`, `eligibility_failed`, `fund_review` |
| `scoring_failed` | Skoringdan oʻtmagan | ha | — |
| `eligibility_failed` | Jamgʻarma talablariga mos emas | ha | — |
| `fund_review` | Jamgʻarma koʻrib chiqmoqda | yo'q | `fund_rejected`, `council_review` |
| `fund_rejected` | Jamgʻarma rad etgan | ha | — |
| `council_review` | Kengash koʻrib chiqmoqda | yo'q | `council_approved`, `council_rejected`, `fund_review` (byulleten bekor qilinsa) |
| `council_approved` | Kengash maʼqullagan | yo'q | `sent_to_bank`, `completed` (mahsulotda bank bo'lmasa) |
| `council_rejected` | Kengash rad etgan | ha | — |
| `sent_to_bank` | Bankka yuborilgan | yo'q | `bank_review` |
| `bank_review` | Bank koʻrib chiqmoqda | yo'q | `bank_approved`, `bank_rejected` |
| `bank_approved` | Bank maʼqullagan | yo'q | `completed` |
| `bank_rejected` | Bank rad etgan | ha | — |
| `completed` | Yakunlangan | ha | — |
| `ready_for_bank`, `demand_document_created`, `resource_allocation` | … (eski jarayon) | — | 2026-11-05 gacha bo'lgan eski jarayon holatlari. Yangi arizalarda uchramaydi, eski arizalarda qolgan bo'lishi mumkin |

- `details` ichidagi boshqa kod-qiymatlar:
  - `subject_type`: `YATT`, `MCHJ`, `SELF_EMPLOYED`, `COOPERATIVE`;
  - `bank_decision`, `council_assignments[].decision`: `APPROVED`, `REJECTED`;
  - `status_history[].from_status` / `to_status`: holat kodlari **katta harflarda** (`FUND_REVIEW`);
  - `status_history[].event`: `created`, `submitted`, `scoring_started`, `scoring_passed`, `scoring_failed`,
    `scoring_technical_error`, `scoring_retry`, `eligibility_failed`, `fund_rejected`, `sent_to_council`,
    `council_vote`, `council_approved`, `council_rejected`, `returned_from_council`, `sent_to_bank`,
    `bank_accepted`, `bank_approved`, `bank_rejected`, `completed`;
  - `status_history[].actor_role`: foydalanuvchi roli kodi (`APPLICANT`, `FUND_OPERATOR`, …) yoki `SYSTEM`;
  - `scoring_attempts[].result`: `PASSED`, `FAILED`, `TECHNICAL_ERROR`;
  - `demand_document.status`: `CREATED`, `GENERATED`, `REVOKED`;
  - `bulletins[].status`: `PENDING`, `PUBLISHED`, `PARTIALLY_SIGNED`, `COMPLETED`, `EXPIRED`, `CANCELLED`;
  - `bulletins[].signatures[].decision`: `AGREE`, `AGAINST`;
  - `form[].fields[].field_type`: `STRING`, `NUMBER`, `DATE`, `PHONE`, `EMAIL`, `PHOTO`, `FILE`, `SELECT`,
    `RADIO`, `CHECKBOX`;
  - `product.status`: `DRAFT`, `PUBLISHED`, `ARCHIVED`;
  - `applicant.details.profile.gender`: `MALE`, `FEMALE`; `profile.status`: `ACTIVE`, `BLOCKED`.

## 6. Push (siz bizga yuborasiz)

- Qaysi hodisalarda yuboriladi: ariza yaratilganda va 4.4 dagi har qanday o'zgarishda (holat, anketa, fayl,
  arizachi profili, o'chirish). Kodda alohida chaqiruv yo'q: bazadagi triggerlar (`yia_applications_enqueue`,
  `yia_touch_application`, `yia_tombstones_enqueue`; migratsiya
  `src/alembic/versions/2026_12_04_yia_applications_integration.py`) arizani o'zgarish tranzaksiyasining
  o'zida navbatga qo'yadi. Shuning uchun push faqat commit'dan keyin ketadi va hech bir o'zgarish (admin panel,
  to'g'ridan-to'g'ri SQL ham) tushib qolmaydi. Har safar arizaning to'liq joriy holati yuboriladi: list bilan bir
  xil serializer (`src/yia/serializer.py`).
- Mexanizm: `yia_application_push_queue` jadvali (har bir ariza uchun bitta qator) + ilova ichidagi fon vazifa
  (`src/yia/push.py`, FastAPI lifespan, har `YIA_PUSH_INTERVAL_SECONDS` = 10 s). Qator qisqa ijaraga olinadi
  (`FOR UPDATE SKIP LOCKED`), shuning uchun bir nechta server jarayoni bitta arizani parallel yubormaydi.
  Fuqaroning so'rovi push'ni kutmaydi, push xatosi arizani saqlashga ta'sir qilmaydi. Token
  (`client_credentials`) E-IMZO integratsiyasi bilan umumiy koddan olinadi, 1 soat keshlanadi.
  401 kelsa yangi token olinadi va bir marta darhol qayta yuboriladi.
- Timeout va qayta urinish jadvali: ulanish 5 s, javob 15 s. Qayta urinishlar 5xx, timeout, tarmoq xatosi va
  takroriy 401 da: 1 daqiqa, 5 daqiqa, 15 daqiqa, 1 soat, keyin har soat, birinchi xatodan 24 soatgacha. Keyin
  qator "yuborilmadi" (`failed_at`) deb belgilanadi. 429 da `Retry-After` kutiladi. 400 va 403 da qayta urinilmaydi:
  darhol "yuborilmadi", logga `request_id` va `error.code`/`details` yoziladi. Arizaning keyingi o'zgarishi
  "yuborilmadi" belgisini olib tashlaydi va yuborish qaytadan boshlanadi. Logga faqat ariza `id`, HTTP status,
  `request_id` va xato kodi yoziladi, so'rov tanasi yozilmaydi.
- Push qaysi server IP'sidan keladi: API serverining o'zidan. `api.yoshlarfondi.uz` hozir `89.249.63.115` ga
  ishora qiladi: shu IP'ni ruxsat etilganlar ro'yxatiga qo'shishingizni tavsiya qilamiz. Agar server tashqi
  so'rovlarni boshqa IP (NAT, proksi) orqali chiqarsa, yakuniy chiquvchi IP'ni test paytida birga tasdiqlaymiz.
  Test muhit IP'si alohida beriladi.
- Qo'lda qayta yuborish: ha.
  - bitta yoki bir nechta ariza: `python -m src.yia.cli enqueue 1201 1187`;
  - davr bo'yicha: `python -m src.yia.cli enqueue --updated-from 2026-12-01T00:00:00+05:00` (o'chirilganlar ham);
  - barcha "yuborilmadi"lar: `python -m src.yia.cli enqueue --failed`;
  - navbat holati: `python -m src.yia.cli queue`.
- Hajm: aniq sonlar production ochilishidan oldin beriladi. Birinchi to'liq yuklash bir necha ming arizadan
  oshmasligi kutiladi, ya'ni `limit=500` bilan bir necha o'nlab so'rov. Bir ariza hayoti davomida o'nlab
  push bo'lishi mumkin: anketaning har bir bosqichi saqlanganda, fayl yuklanganda, holat o'zgarganda va
  hokazo. Shuning uchun push'lar soni yangi arizalar sonidan taxminan 10–30 baravar ko'p bo'ladi. Bizning
  tomonda push oqimi cheklangan: har 10 soniyada 20 tagacha ariza, ya'ni daqiqasiga eng ko'pi bilan ~120
  so'rov (`YIA_PUSH_BATCH_SIZE`, `YIA_PUSH_INTERVAL_SECONDS`). Bu sizning limitingizga mos kelishi
  kerak.
- Yoqish/o'chirish sozlamasi: `YIA_APPLICATIONS_PUSH_ENABLED` (standart `false`). O'chiq turganda navbat
  tozalanib turadi, shuning uchun yoqilgandan keyin faqat yangi o'zgarishlar yuboriladi, eski arizalar push
  qilinmaydi. Boshqa sozlamalar: `YIA_API_URL`, `YIA_CLIENT_ID`, `YIA_CLIENT_SECRET` (bo'sh bo'lsa mavjud
  `EIMZO_*` qiymatlari olinadi), `YIA_APPLICATIONS_PUSH_URL` (standart `/api/v1/partner-applications/push`,
  to'liq URL ham bo'lishi mumkin).

## 7. Farqlar va ochiq savollar

- Talabdan nimasi bajarilmadi yoki boshqacha qilindi va nega:
  1. `applicant.last_name`, `first_name`, `patronymic` doim `null`: F.I.Sh. faqat bitta qatorda saqlanadi.
  2. SOATO kodlari, tuman, mahalla va manzil matni yo'q: tizimda arizachining yashash manzili saqlanmaydi, faqat
     YIA SSO'dan kelgan viloyat nomi bor. Eski anketadagi `details.location_*` maydonlari bu faoliyat joyi,
     yashash manzili emas.
  3. `text` faqat eski anketada to'ldiriladi. Mahsulot arizalarining mazmuni `details.form` da.
  4. `type` — Jamg'arma mahsuloti. Kodi `product_<id>`, chunki mahsulotlarda alohida matnli kod yo'q. Id
     o'zgarmaydi.
  5. `id` bo'yicha tartib son bo'yicha, qator bo'yicha emas.
  6. 500 xatoning tanasi boshqa formatda: umumiy ilova xato handleri ishlaydi (3-bo'lim jadvali).
  7. Mahsulot, bank va anketa maydonlari nomlari o'zgarganda `updated_at` yangilanmaydi (4.4).
  8. List kalitlari va IP ro'yxati: kalitlar bazada (hash), IP ro'yxati esa server sozlamasida.
- Bizga savollar:
  1. List'ni qaysi IP manzil(lar)ingizdan chaqirasiz (test va production)?
  2. Push endpointining yakuniy manzili va `partner_applications.write` ruxsati qachon qo'shiladi?
  3. Joriy yuklash keyin `updated_from` bilan davriy tekshirishda bir necha daqiqalik qoplama
     (`updated_from = oxirgi updated_at − 5 daqiqa`) ishlatishingizni tavsiya qilamiz: `updated_at` tranzaksiya
     ichida qo'yiladi, commit esa biroz keyin bo'ladi. Shunday qilsangiz, list o'qilayotgan paytda commit
     bo'layotgan o'zgarish tushib qolmaydi. Bu sizga ma'qulmi?
