"""Узбекская версия OpenAPI-документации.

Русские строки в коде (summary, description, теги, описания полей, примеры)
остаются источником. Для узбекской схемы готовая OpenAPI-структура обходится
целиком, и каждая строка, совпадающая с ключом словаря ``UZ``, заменяется
переводом. Непереведённые строки остаются русскими — их находит
``untranslated(spec)``; при добавлении новой ручки допишите перевод в ``UZ``.
"""

from __future__ import annotations

import copy
import re
from typing import Any

DESCRIPTION_UZ = """
**Jamgʻarma** moliyalashtirish platformasining backend qismi (YTRJ-EP).

FastAPI asosidagi modulli monolit. Joriy modullar:

- **auth** — YIA Portal (SSO), parol va E-IMZO kaliti (Kengash aʼzolari) orqali kirish, rotatsiyali JWT access/refresh, sessiyalar;
- **rbac** — modullar boʻyicha rollar va ruxsatlar (Create / Read / Update / Delete / Approve), server tomonida tekshiruv;
- **account** — foydalanuvchilar, holatlar, scope (bank), oxirgi kirish va sessiyalar;
- **application** — arizalar: qoralama → KATM skoringi → Jamgʻarma → Kengash → bank → yakunlash;
- **bulletin** — Kengash byulletenlari: Kengash aʼzolariga yuborish, ERI (E-IMZO) bilan imzolash, QR orqali tekshirish.
- **faq** — sayt uchun savol-javoblar; marketing boʻlimi yuritadi (MARKETING roli).
- **news** — sayt yangiliklari, rasm bilan: darhol yoki tanlangan vaqtda eʼlon qilish; marketing yuritadi.
- **vacancy** — saytdagi boʻsh ish oʻrinlari: chop etilgandan keyin 5 kun, soʻng arxiv; marketing va kadrlar yuritadi.
- **website** — saytdagi tadbirlar, «Biz haqimizda», Kengash aʼzolari va rahbariyat; marketing yuritadi.
- **act** — ijrochilar shartnomalari va bajarilgan ishlar dalolatnomalari: ijrochi va rahbarning E-IMZO imzosi, QR orqali tekshirish.
- **hr** — kadrlar: boʻlimlar, lavozimlar, xodimlar (shtat va FHSH), portfolio, pasport (shifrlash, koʻrishlar jurnali), fayllar.

Barcha javoblar yagona formatda: `{"success": bool, "message": str, "data": ...}`.
Avtorizatsiya: `Authorization: Bearer <access_token>` sarlavhasi.

Hujjat tili chap yuqoridagi tanlovda almashtiriladi (Русский / Oʻzbek).
"""


UZ: dict[str, str] = {
    # ---------- теги ----------
    "Авторизация и аутентификация": "Avtorizatsiya va autentifikatsiya",
    "Пользователи": "Foydalanuvchilar",
    "RBAC: роли": "RBAC: rollar",
    "RBAC: права": "RBAC: ruxsatlar",
    "Каталог банков": "Banklar katalogi",
    "Заявки: кабинет заявителя": "Arizalar: ariza beruvchi kabineti",
    "Заявки: рабочее окно Фонда": "Arizalar: Jamgʻarma ish oynasi",
    "Заявки: рабочее окно банка": "Arizalar: bank ish oynasi",
    "Заявки: рабочее окно Совета": "Arizalar: Kengash ish oynasi",
    "YIA Portal SSO, E-IMZO (члены Совета), логин/пароль, refresh, профиль.": (
        "YIA Portal SSO, E-IMZO (Kengash aʼzolari), login/parol, refresh, profil."
    ),
    "Super Admin: профили, роли, scope, блокировка, сессии.": (
        "Super Admin: profillar, rollar, scope, bloklash, sessiyalar."
    ),
    "Каталог ролей и матрица разрешений.": "Rollar katalogi va ruxsatlar matritsasi.",
    "Каталог прав платформы.": "Platforma ruxsatlari katalogi.",
    "Банки-партнёры и правила выбора по типу субъекта.": (
        "Hamkor banklar va subyekt turi boʻyicha tanlash qoidalari."
    ),
    "Поиск, скоринг, отказ или направление в Совет.": (
        "Qidiruv, skoring, rad etish yoki Kengashga yoʻnaltirish."
    ),
    "Приём и результат по утверждённым Советом заявкам своего банка.": (
        "Kengash tasdiqlagan oʻz banki arizalarini qabul qilish va natija kiritish."
    ),
    "Просмотр направленных заявок; решение — подписью бюллетеня.": (
        "Yoʻnaltirilgan arizalarni koʻrish; qaror — byulletenni imzolash orqali."
    ),
    # ---------- общие ----------
    "Ошибка валидации.": "Validatsiya xatosi.",
    "Обязательное поле.": "Majburiy maydon.",
    # ---------- auth ----------
    "Вход по логину и паролю — Super Admin, Фонд и банк (не заявитель и не член Совета)": (
        "Login va parol bilan kirish — Super Admin, Jamgʻarma va bank (ariza beruvchi va Kengash aʼzosi emas)"
    ),
    "Обновление пары токенов (ротация refresh-токена)": (
        "Token juftligini yangilash (refresh-token rotatsiyasi)"
    ),
    "Выход (отзыв refresh-токена)": "Chiqish (refresh-tokenni bekor qilish)",
    "Завершить все сессии текущего пользователя": (
        "Joriy foydalanuvchining barcha sessiyalarini yakunlash"
    ),
    "Текущий пользователь: профиль, роль, права, scope": (
        "Joriy foydalanuvchi: profil, rol, ruxsatlar, scope"
    ),
    "`profile_complete` / `missing_fields` показывают, какие данные заявителю нужно "
    "дополнить через `PATCH /auth/me`, прежде чем создавать заявку.": (
        "`profile_complete` / `missing_fields` ariza beruvchi ariza yaratishdan oldin "
        "`PATCH /auth/me` orqali qaysi maʼlumotlarni toʻldirishi kerakligini koʻrsatadi."
    ),
    "Дополнить свой профиль: телефон, паспорт, ИНН, email, пол, дата рождения": (
        "Oʻz profilini toʻldirish: telefon, pasport, STIR, email, jins, tugʻilgan sana"
    ),
    "YIA Portal передаёт только Ф.И.О. и ПИНФЛ — эти поля обновляются при входе "
    "и здесь не принимаются (ответ 422). Передавать можно любое подмножество полей; "
    "`null` очищает поле. Пока профиль не заполнен полностью, создать заявку нельзя.": (
        "YIA Portal faqat F.I.Sh. va JShShIRni uzatadi — bu maydonlar kirishda yangilanadi "
        "va bu yerda qabul qilinmaydi (javob 422). Maydonlarning istalgan qismini yuborish "
        "mumkin; `null` maydonni tozalaydi. Profil toʻliq toʻldirilmaguncha ariza yaratib "
        "boʻlmaydi."
    ),
    "Серия и номер паспорта или ID-карты без пробелов.": (
        "Pasport yoki ID-karta seriyasi va raqami, probelsiz."
    ),
    "Дополнение собственного профиля. Ф.И.О. и ПИНФЛ приходят из YIA SSO\n"
    "и здесь не принимаются (лишние поля отклоняются с 422).": (
        "Oʻz profilini toʻldirish. F.I.Sh. va JShShIR YIA SSO dan keladi\n"
        "va bu yerda qabul qilinmaydi (ortiqcha maydonlar 422 bilan rad etiladi)."
    ),
    "Заявитель": "Ariza beruvchi",
    "Смена собственного пароля (закрывает прежние сессии)": (
        "Oʻz parolini oʻzgartirish (avvalgi sessiyalar yopiladi)"
    ),
    "YIA SSO: ссылка на страницу входа портала и подписанный state": (
        "YIA SSO: portal kirish sahifasiga havola va imzolangan state"
    ),
    "Фронтенд сохраняет `state` (sessionStorage) и перенаправляет браузер на `authorize_url`. "
    "Портал вернёт пользователя на `SSO_REDIRECT_URI` с `code` и `state`.": (
        "Frontend `state`ni saqlaydi (sessionStorage) va brauzerni `authorize_url`ga yoʻnaltiradi. "
        "Portal foydalanuvchini `SSO_REDIRECT_URI`ga `code` va `state` bilan qaytaradi."
    ),
    "YIA SSO (все роли): обмен code на токены": "YIA SSO (barcha rollar): code ni tokenlarga almashtirish",
    "YIA SSO (тест): вход с ручными данными — при SSO_MOCK=True": (
        "YIA SSO (test): qoʻlda kiritilgan maʼlumotlar bilan kirish — SSO_MOCK=True boʻlganda"
    ),
    "Как `POST /auth/sso/callback`, но профиль портала задаётся вручную. ПИНФЛ сотрудника, заведённого Super Admin, входит под его учётной записью.": "`POST /auth/sso/callback` kabi, lekin portal profili qoʻlda beriladi. Super Admin qoʻshgan xodimning JShShIRi bilan uning hisobiga kiriladi.",
    "Возврат с YIA Portal → редирект на фронтенд": (
        "YIA Portaldan qaytish → frontendga yoʻnaltirish"
    ),
    "Адрес, зарегистрированный на портале как `SSO_REDIRECT_URI` (и `SSO_REDIRECT_URI_ADMIN` для админки). Отвечает `302` на `SSO_FRONTEND_REDIRECT_URL` — или на `SSO_FRONTEND_REDIRECT_URL_ADMIN`, если вход начат с `site=admin` (сайт берётся из подписанного `state`), — передавая все query-параметры портала (`code`, `state`, `error`) без изменений. Код обменивает фронтенд через `POST /auth/sso/callback` (code живёт 60 секунд).": "Portalda `SSO_REDIRECT_URI` (admin panel uchun esa `SSO_REDIRECT_URI_ADMIN`) sifatida roʻyxatdan oʻtgan manzil. `SSO_FRONTEND_REDIRECT_URL` manziliga — kirish `site=admin` bilan boshlangan boʻlsa, `SSO_FRONTEND_REDIRECT_URL_ADMIN` manziliga (sayt imzolangan `state`dan olinadi) — `302` javobini qaytaradi va portalning barcha query-parametrlarini (`code`, `state`, `error`) oʻzgarishsiz uzatadi. `code`ni frontend `POST /auth/sso/callback` orqali almashtiradi (`code` 60 soniya amal qiladi).",
    "Редирект на SSO_FRONTEND_REDIRECT_URL с query портала": (
        "Portal query-parametrlari bilan SSO_FRONTEND_REDIRECT_URLga yoʻnaltirish"
    ),
    "Фронтенд передаёт сюда `code`, `state` и `error` из query-параметров redirect_uri. `code` одноразовый и живёт 60 секунд — вызывать сразу после редиректа. Заявитель создаётся при первом входе; сотрудник (Фонд, банк, Совет) должен быть заранее заведён Super Admin с его ПИНФЛ.": "Frontend bu yerga redirect_uri query-parametrlaridagi `code`, `state` va `error`ni uzatadi. `code` bir martalik va 60 soniya amal qiladi — redirektdan soʻng darhol chaqiring. Ariza beruvchi birinchi kirishda yaratiladi; xodim (Jamgʻarma, bank, Kengash) esa Super Admin tomonidan JShShIRi bilan oldindan qoʻshilgan boʻlishi kerak.",
    "Создание сотрудника (роль + ПИНФЛ для входа через YIA Portal и/или пароль)": (
        "Xodim yaratish (rol + YIA Portal orqali kirish uchun JShShIR va/yoki parol)"
    ),
    "Сотрудник Фонда, банка или Совета входит через YIA Portal: при входе он "
    "находится по `pinfl` и попадает в кабинет своей роли. `password` нужен только "
    "для входа по логину и паролю; хотя бы одно из полей обязательно. "
    "Смена `pinfl` снимает привязку к учётке портала и закрывает сессии.\n\n"
    "**Админ направления** создаёт сотрудников только своего направления: роль "
    "(и банк) подставляются его собственные, `permissions` — только из его прав. "
    "Без `permissions` выдаются все права, которые создающий может выдать для роли. "
    "`is_direction_admin` назначает только Super Admin.": "Jamgʻarma, bank yoki Kengash xodimi YIA Portal orqali kiradi: kirishda u `pinfl` boʻyicha topiladi va oʻz rolining kabinetiga yoʻnaltiriladi. `password` faqat login va parol bilan kirish uchun kerak; ulardan kamida bittasi majburiy. `pinfl` oʻzgartirilsa, portal hisobiga bogʻlanish bekor qilinadi va sessiyalar yopiladi.\n\n**Yoʻnalish administratori** faqat oʻz yoʻnalishi xodimlarini yaratadi: rol (va bank) avtomatik ravishda uning oʻzinikidan olinadi, `permissions` — faqat oʻz huquqlaridan. `permissions` berilmasa, yaratuvchi ushbu rol uchun bera oladigan barcha huquqlar beriladi. `is_direction_admin`ni faqat Super Admin belgilaydi.",
    "Права, которые текущий пользователь может выдать сотруднику роли": "Joriy foydalanuvchi ushbu rol xodimiga bera oladigan huquqlar",
    "Для формы создания/редактирования сотрудника. Админ направления получает права "
    "своей роли, которые есть у него самого (`role_id` можно не передавать). "
    "Super Admin передаёт `role_id` и получает все права этой роли.": "Xodimni yaratish/tahrirlash shakli uchun. Yoʻnalish administratori oʻz rolidagi, oʻzida mavjud boʻlgan huquqlar roʻyxatini oladi (`role_id` berilmasligi mumkin). Super Admin `role_id`ni beradi va ushbu rolning barcha huquqlarini oladi.",
    "Параметры, с которыми YIA Portal вернул пользователя на redirect_uri.": (
        "YIA Portal foydalanuvchini redirect_uri ga qaytargan parametrlar."
    ),
    "Стабильный идентификатор пользователя портала; по умолчанию mock-<pinfl>": (
        "Portal foydalanuvchisining barqaror identifikatori; sukut boʻyicha mock-<pinfl>"
    ),
    "Тестовый вход вместо YIA Portal (только при SSO_MOCK=True).": (
        "YIA Portal oʻrniga test kirish (faqat SSO_MOCK=True boʻlganda)."
    ),
    # ---------- users ----------
    "Просмотр, поиск и фильтрация пользователей": (
        "Foydalanuvchilarni koʻrish, qidirish va filtrlash"
    ),
    "Каримова Нигора": "Karimova Nigora",
    "Оператор Фонда": "Jamgʻarma operatori",
    "Профиль пользователя": "Foydalanuvchi profili",
    "Изменение пользователя": "Foydalanuvchini oʻzgartirish",
    "Удаление пользователя": "Foydalanuvchini oʻchirish",
    "Перевод в статус «активен» / «заблокирован»": "«Faol» / «bloklangan» holatiga oʻtkazish",
    "Назначение / отзыв роли и привязка scope (банк)": (
        "Rolni tayinlash / bekor qilish va scope (bank) biriktirish"
    ),
    "Сессии пользователя (refresh-токены, последний вход)": (
        "Foydalanuvchi sessiyalari (refresh-tokenlar, oxirgi kirish)"
    ),
    "Завершить все сессии пользователя": "Foydalanuvchining barcha sessiyalarini yakunlash",
    # ---------- rbac ----------
    "Каталог ролей": "Rollar katalogi",
    "Повседневные бизнес-процессы Фонда": "Jamgʻarmaning kundalik biznes-jarayonlari",
    "Создание роли": "Rol yaratish",
    "Роль по ID с матрицей прав": "ID boʻyicha rol va ruxsatlar matritsasi",
    "Изменение роли и её разрешений по модулям": (
        "Rol va uning modullar boʻyicha ruxsatlarini oʻzgartirish"
    ),
    "Удаление роли (не системной и без пользователей)": (
        "Rolni oʻchirish (tizimli boʻlmagan va foydalanuvchisiz)"
    ),
    "Каталог прав (плоский список)": "Ruxsatlar katalogi (yassi roʻyxat)",
    "Просмотр пользователей": "Foydalanuvchilarni koʻrish",
    "Матрица прав по модулям (Create / Read / Update / Delete / Approve)": (
        "Modullar boʻyicha ruxsatlar matritsasi (Create / Read / Update / Delete / Approve)"
    ),
    "Заявки": "Arizalar",
    "Просмотр заявок": "Arizalarni koʻrish",
    # ---------- banks ----------
    "Банки для окна выбора (фильтр по типу субъекта)": (
        "Tanlash oynasi uchun banklar (subyekt turi boʻyicha filtr)"
    ),
    "Тип субъекта: YATT, MCHJ, SELF_EMPLOYED, COOPERATIVE": "Subyekt turi: YATT, MCHJ, SELF_EMPLOYED, COOPERATIVE",
    "АКБ «Микрокредитбанк»": "ATB «Mikrokreditbank»",
    "Добавление банка в каталог": "Katalogga bank qoʻshish",
    "Банк по ID": "ID boʻyicha bank",
    "Изменение банка и правил выбора по типу субъекта": (
        "Bank va subyekt turi boʻyicha tanlash qoidalarini oʻzgartirish"
    ),
    "Деактивация банка (история заявок сохраняется)": (
        "Bankni faolsizlantirish (arizalar tarixi saqlanadi)"
    ),
    # ---------- applications: applicant ----------
    "Алиев Али Алиевич": "Aliyev Ali Aliyevich",
    "Заявка принята и зарегистрирована.": "Ariza qabul qilindi va roʻyxatga olindi.",
    "Банк рассматривает": "Bank koʻrib chiqmoqda",
    "Ответственный сотрудник банка проводит рассмотрение.": (
        "Bankning masʼul xodimi koʻrib chiqmoqda."
    ),
    "Выбор банка заявителем (отдельный шаг черновика).": (
        "Ariza beruvchi tomonidan bank tanlash (qoralamaning alohida qadami)."
    ),
    "Сводка перед отправкой: выбранные параметры и недостающие поля": (
        "Yuborishdan oldingi xulosa: tanlangan parametrlar va yetishmayotgan maydonlar"
    ),
    "Отправить заявку: проверка обязательных полей → SUBMITTED → скоринг": (
        "Arizani yuborish: majburiy maydonlar tekshiruvi → SUBMITTED → skoring"
    ),
    "Индикатор прогресса: этапы done / active / pending / rejected": (
        "Jarayon indikatori: bosqichlar done / active / pending / rejected"
    ),
    "Заявка подана": "Ariza topshirildi",
    "Хронологическая история заявки": "Arizaning xronologik tarixi",
    "Заявка создана": "Ariza yaratildi",
    "Тип предпринимательского субъекта.": "Tadbirkorlik subyekti turi.",
    # ---------- applications: fund ----------
    "Поиск заявок по статусу, банку, дате, типу субъекта, номеру/ФИО": (
        "Arizalarni holat, bank, sana, subyekt turi, raqam/F.I.Sh. boʻyicha qidirish"
    ),
    "Счётчики главного экрана Фонда": "Jamgʻarma bosh ekrani hisoblagichlari",
    "Карточка заявки (полные данные, этапы, документы)": (
        "Ariza kartochkasi (toʻliq maʼlumotlar, bosqichlar, hujjatlar)"
    ),
    "Полные результаты скоринга KATM: по какой проверке и почему": (
        "KATM skoringining toʻliq natijalari: qaysi tekshiruv boʻyicha va nima sababdan"
    ),
    "Повторная обработка после технической ошибки KATM": (
        "KATM texnik xatosidan keyin qayta ishlash"
    ),
    "Кому направить. Пусто — всем активным членам Совета.": (
        "Kimga yoʻnaltirish. Boʻsh — barcha faol Kengash aʼzolariga."
    ),
    # ---------- applications: bank ----------
    "Заявки банка: новые / на рассмотрении / завершённые": (
        "Bank arizalari: yangi / koʻrib chiqilmoqda / yakunlangan"
    ),
    "Раздел рабочего окна": "Ish oynasi boʻlimi",
    "Счётчики рабочего окна банка": "Bank ish oynasi hisoblagichlari",
    "Принять заявку в рассмотрение (SENT_TO_BANK → BANK_REVIEW)": (
        "Arizani koʻrib chiqishga qabul qilish (SENT_TO_BANK → BANK_REVIEW)"
    ),
    "Результат банка: одобрение или отказ с причиной (изменить нельзя)": (
        "Bank natijasi: maʼqullash yoki sabab bilan rad etish (oʻzgartirib boʻlmaydi)"
    ),
    "Обязательна при отказе.": "Rad etishda majburiy.",
    # ---------- applications: council ----------
    "Направленные мне заявки (нерассмотренные — pending_only=true)": (
        "Menga yoʻnaltirilgan arizalar (koʻrib chiqilmaganlar — pending_only=true)"
    ),
    "Счётчики рабочего окна Совета": "Kengash ish oynasi hisoblagichlari",
    "Решение члена Совета: «Согласен» / «Отклоняю» (причина обязательна)": (
        "Kengash aʼzosining qarori: «Roziman» / «Rad etaman» (sabab majburiy)"
    ),
    "Обязательна при «Отклоняю».": "«Rad etaman» da majburiy.",
    "Сайт, с которого начат вход: `yoshlarfondi` — основной (`SSO_CLIENT_ID`, `SSO_REDIRECT_URI`), `admin` — админка (`SSO_CLIENT_ID_ADMIN`, `SSO_REDIRECT_URI_ADMIN`). Сайт подписывается в `state`: `POST /auth/sso/callback` меняет `code` тем же клиентом портала, а `/redirect/from-backend` возвращает браузер на фронт этого сайта.": "Kirish boshlangan sayt: `yoshlarfondi` — asosiy sayt (`SSO_CLIENT_ID`, `SSO_REDIRECT_URI`), `admin` — admin panel (`SSO_CLIENT_ID_ADMIN`, `SSO_REDIRECT_URI_ADMIN`). Sayt `state` ichida imzolanadi: `POST /auth/sso/callback` `code`ni portalning oʻsha mijozi orqali almashtiradi, `/redirect/from-backend` esa brauzerni shu saytning frontendiga qaytaradi.",
    "Фронт, на который вернуть браузер: `yoshlarfondi` — `SSO_FRONTEND_REDIRECT_URL`, `admin` — `SSO_FRONTEND_REDIRECT_URL_ADMIN`. Без параметра сайт берётся из подписанного `state` (тот, что передан в `GET /auth/sso/authorize?site=`). Сам `site` на фронт не пересылается.": "Brauzer qaytariladigan frontend: `yoshlarfondi` — `SSO_FRONTEND_REDIRECT_URL`, `admin` — `SSO_FRONTEND_REDIRECT_URL_ADMIN`. Parametr berilmasa, sayt imzolangan `state`dan olinadi (`GET /auth/sso/authorize?site=` da berilgan sayt). `site`ning oʻzi frontendga uzatilmaydi.",
    "Направить заявку в Совет (FUND_REVIEW → COUNCIL_REVIEW)": "Arizani Kengashga yoʻnaltirish (FUND_REVIEW → COUNCIL_REVIEW)",
    "Отклонить заявку до Совета (FUND_REVIEW → FUND_REJECTED)": "Arizani Kengashgacha rad etish (FUND_REVIEW → FUND_REJECTED)",
    "Причина обязательна и показывается заявителю.": "Sabab majburiy va ariza beruvchiga koʻrsatiladi.",
    "Причина отказа Фонда (видна заявителю).": "Jamgʻarmaning rad etish sababi (ariza beruvchiga koʻrinadi).",
    # ---------- продукты ----------
    "Продукты: управление (Фонд)": "Mahsulotlar: boshqaruv (Jamgʻarma)",
    "Продукты: каталог заявителя": "Mahsulotlar: ariza beruvchi katalogi",
    "Продукты, их банки, сроки приёма, этапы и поля анкеты; публикация.": "Mahsulotlar, ularning banklari, qabul muddatlari, anketa bosqichlari va maydonlari; eʼlon qilish.",
    "Опубликованные продукты, по которым сейчас принимаются заявки.": "Hozir arizalar qabul qilinayotgan eʼlon qilingan mahsulotlar.",
    "Заявка по продукту: ответы на поля этапов, файлы, отправка, отслеживание.": "Mahsulot boʻyicha ariza: bosqich maydonlariga javoblar, fayllar, yuborish, kuzatish.",
    "Молодёжный бизнес": "Yoshlar biznesi",
    "Льготный кредит для молодых предпринимателей.": "Yosh tadbirkorlar uchun imtiyozli kredit.",
    "Продукт с банками, этапами и полями": "Banklar, bosqichlar va maydonlar bilan mahsulot",
    "Сведения о проекте": "Loyiha haqida maʼlumot",
    "Запрашиваемая сумма": "Soʻralayotgan summa",
    "Фото места деятельности": "Faoliyat joyi surati",
    "Передаются только изменяемые поля. `bank_ids` заменяет список банков целиком. Разрешено и при наличии заявок.": "Faqat oʻzgaradigan maydonlar yuboriladi. `bank_ids` banklar roʻyxatini toʻliq almashtiradi. Arizalar mavjud boʻlsa ham ruxsat etiladi.",
    "Удалить продукт без заявок": "Arizasiz mahsulotni oʻchirish",
    "Продукт с заявками удалить нельзя — снимите его с публикации (`archive`).": "Arizalari bor mahsulotni oʻchirib boʻlmaydi — uni eʼlondan oling (`archive`).",
    "Опубликовать продукт (DRAFT / ARCHIVED → PUBLISHED)": "Mahsulotni eʼlon qilish (DRAFT / ARCHIVED → PUBLISHED)",
    "Нужны хотя бы один активный банк, хотя бы один этап и хотя бы одно поле в каждом этапе. Заявители видят продукт в сроках приёма.": "Kamida bitta faol bank, kamida bitta bosqich va har bir bosqichda kamida bitta maydon kerak. Ariza beruvchilar mahsulotni qabul muddatlarida koʻradi.",
    "Снять продукт с публикации (PUBLISHED → ARCHIVED)": "Mahsulotni eʼlondan olish (PUBLISHED → ARCHIVED)",
    "Новые заявки не принимаются, черновики по продукту отправить нельзя.": "Yangi arizalar qabul qilinmaydi, mahsulot boʻyicha qoralamalarni yuborib boʻlmaydi.",
    "Скопировать продукт в новый черновик (с банками, этапами и полями)": "Mahsulotdan yangi qoralamaga nusxa olish (banklar, bosqichlar va maydonlar bilan)",
    "Добавить этап: номер и название на трёх языках": "Bosqich qoʻshish: raqam va uch tildagi nom",
    "Возвращает продукт целиком. Если по продукту уже есть заявки, этапы и поля менять нельзя (`product_locked`): скопируйте продукт (`POST /fund/products/{id}/copy`).": "Mahsulotni toʻliq qaytaradi. Agar mahsulot boʻyicha arizalar boʻlsa, bosqich va maydonlarni oʻzgartirib boʻlmaydi (`product_locked`): mahsulotdan nusxa oling (`POST /fund/products/{id}/copy`).",
    "Изменить номер или название этапа": "Bosqich raqami yoki nomini oʻzgartirish",
    "Удалить этап вместе с его полями": "Bosqichni maydonlari bilan birga oʻchirish",
    "Добавить поле в этап: тип, название на трёх языках, обязательность": "Bosqichga maydon qoʻshish: tur, uch tildagi nom, majburiylik",
    "Типы: STRING (текст), NUMBER (число), DATE (дата), PHONE (+998XXXXXXXXX), EMAIL, PHOTO (JPG/PNG/WEBP), FILE (PDF/DOCX). `max_files` — только для PHOTO и FILE. Возвращает продукт целиком. Если по продукту уже есть заявки, этапы и поля менять нельзя (`product_locked`): скопируйте продукт (`POST /fund/products/{id}/copy`).": "Turlar: STRING (matn), NUMBER (son), DATE (sana), PHONE (+998XXXXXXXXX), EMAIL, PHOTO (JPG/PNG/WEBP), FILE (PDF/DOCX). `max_files` — faqat PHOTO va FILE uchun. Mahsulotni toʻliq qaytaradi. Agar mahsulot boʻyicha arizalar boʻlsa, bosqich va maydonlarni oʻzgartirib boʻlmaydi (`product_locked`): mahsulotdan nusxa oling (`POST /fund/products/{id}/copy`).",
    "Изменить поле: тип, название, обязательность, лимит файлов, порядок": "Maydonni oʻzgartirish: tur, nom, majburiylik, fayllar limiti, tartib",
    "Удалить поле": "Maydonni oʻchirish",
    "Продукты, по которым сейчас принимаются заявки": "Hozir arizalar qabul qilinayotgan mahsulotlar",
    "Продукт с этапами и полями анкеты": "Anketa bosqichlari va maydonlari bilan mahsulot",
    "Мои заявки: номер, продукт, банк, статус": "Mening arizalarim: raqam, mahsulot, bank, holat",
    "Подать заявку по продукту: создаётся номер и черновик (DRAFT)": "Mahsulot boʻyicha ariza berish: raqam va qoralama (DRAFT) yaratiladi",
    "Продукт берётся из `GET /products`: опубликован, в сроках приёма и рассчитан на `subject_type`. Данные заявителя — из профиля (`/auth/me`). Банк — из `banks` продукта, сразу (`bank_id`) или позже (`PUT /applications/{id}/bank`). Дальше заявитель заполняет этапы продукта (`PUT /applications/{id}/stages/{stage_id}`).": "Mahsulot `GET /products` dan olinadi: eʼlon qilingan, qabul muddatida va `subject_type` uchun moʻljallangan. Ariza beruvchi maʼlumotlari — profildan (`/auth/me`). Bank — mahsulotning `banks` roʻyxatidan, darhol (`bank_id`) yoki keyinroq (`PUT /applications/{id}/bank`). Soʻng ariza beruvchi mahsulot bosqichlarini toʻldiradi (`PUT /applications/{id}/stages/{stage_id}`).",
    "Карточка заявки: заявитель, продукт, ответы анкеты, этапы рассмотрения": "Ariza kartochkasi: ariza beruvchi, mahsulot, anketa javoblari, koʻrib chiqish bosqichlari",
    "Редактирование черновика: продукт или тип субъекта": "Qoralamani tahrirlash: mahsulot yoki subyekt turi",
    "Смена продукта очищает ответы анкеты, файлы и выбранный банк. Если выбранный банк не работает с новым типом субъекта, он сбрасывается.": "Mahsulot almashtirilsa, anketa javoblari, fayllar va tanlangan bank tozalanadi. Agar tanlangan bank yangi subyekt turi bilan ishlamasa, u bekor qilinadi.",
    "Удаление черновика (вместе с файлами анкеты)": "Qoralamani oʻchirish (anketa fayllari bilan birga)",
    "Выбор банка из банков продукта": "Mahsulot banklaridan bank tanlash",
    "Банк берётся из `banks` продукта (`GET /products/{id}`): он должен быть активен и работать с типом субъекта заявки. После утверждения Советом заявка автоматически уходит в этот банк.": "Bank mahsulotning `banks` roʻyxatidan olinadi (`GET /products/{id}`): u faol boʻlishi va ariza subyekti turi bilan ishlashi kerak. Kengash tasdiqlagandan soʻng ariza avtomatik ravishda shu bankka yuboriladi.",
    "Сохранить ответы этапа продукта": "Mahsulot bosqichi javoblarini saqlash",
    "`values` — словарь «id поля → значение». Меняются только переданные поля; `null` или пустая строка очищает поле. Проверка по типу: NUMBER — число, DATE — ГГГГ-ММ-ДД, PHONE — +998XXXXXXXXX, EMAIL — адрес почты. Обязательность проверяется при отправке заявки. Файлы полей PHOTO / FILE загружаются через `POST .../fields/{field_id}/files`.": "`values` — «maydon id → qiymat» lugʻati. Faqat yuborilgan maydonlar oʻzgaradi; `null` yoki boʻsh satr maydonni tozalaydi. Tur boʻyicha tekshiruv: NUMBER — son, DATE — YYYY-OO-KK, PHONE — +998XXXXXXXXX, EMAIL — pochta manzili. Majburiylik ariza yuborilganda tekshiriladi. PHOTO / FILE maydonlari fayllari `POST .../fields/{field_id}/files` orqali yuklanadi.",
    "Загрузить файл в поле PHOTO или FILE": "PHOTO yoki FILE maydoniga fayl yuklash",
    "PHOTO — JPG/PNG/WEBP до 5 МБ, FILE — PDF/DOCX до 10 МБ. Не больше `max_files` файлов на поле.": "PHOTO — JPG/PNG/WEBP 5 MB gacha, FILE — PDF/DOCX 10 MB gacha. Har bir maydonga `max_files` tadan koʻp boʻlmagan fayl.",
    "Удалить файл поля из черновика": "Qoralamadan maydon faylini oʻchirish",
    "Скачать файл поля (только для тех, кто имеет доступ к заявке)": "Maydon faylini yuklab olish (faqat arizaga ruxsati borlar uchun)",
    "Недостающие поля — те же ключи, что в `submission-check`: `product_id`, `subject_type`, `bank_id`, `fields.<id поля>` (обязательные поля этапов), `applicant.phone` … После отправки запускается скоринг; при успехе заявка поступает в Фонд (`FUND_REVIEW`), при техошибке KATM остаётся в `SCORING_IN_PROGRESS` до повтора.": "Yetishmayotgan maydonlar — `submission-check` dagi kalitlar: `product_id`, `subject_type`, `bank_id`, `fields.<maydon id>` (bosqichlarning majburiy maydonlari), `applicant.phone` … Yuborilgandan soʻng skoring boshlanadi; muvaffaqiyatli boʻlsa ariza Jamgʻarmaga tushadi (`FUND_REVIEW`), KATM texnik xatosida takrorlashgacha `SCORING_IN_PROGRESS` holatida qoladi.",
    "Продукт из `GET /products`.": "`GET /products` dagi mahsulot.",
    "Банк из `banks` продукта; можно выбрать позже (`PUT /applications/{id}/bank`).": "Mahsulotning `banks` roʻyxatidagi bank; keyinroq tanlash mumkin (`PUT /applications/{id}/bank`).",
    "Смена продукта очищает ответы анкеты и выбранный банк.": "Mahsulot almashtirilsa, anketa javoblari va tanlangan bank tozalanadi.",
    "Только для PHOTO и FILE: сколько файлов можно загрузить.": "Faqat PHOTO va FILE uchun: nechta fayl yuklash mumkin.",
    "Порядок поля внутри этапа.": "Bosqich ichidagi maydon tartibi.",
    "Для каких типов субъекта доступен продукт.": "Mahsulot qaysi subyekt turlari uchun mavjud.",
    "Начало приёма заявок (включительно).": "Arizalarni qabul qilish boshlanishi (shu kun ham).",
    "Конец приёма заявок (включительно).": "Arizalarni qabul qilish tugashi (shu kun ham).",
    "Банки, через которые работает продукт (из каталога банков). Пусто — продукт без банка: заявку завершает утверждение Советом.": "Mahsulot ishlaydigan banklar (banklar katalogidan). Boʻsh — banksiz mahsulot: arizani Kengash tasdiqlashi yakunlaydi.",
    "Полный список банков продукта (заменяет текущий).": "Mahsulot banklarining toʻliq roʻyxati (joriysini almashtiradi).",
    "Номер этапа (порядок).": "Bosqich raqami (tartib).",
    'Значения полей этапа: ключ — id поля, значение — строка; `null` или "" очищает поле.\nМеняются только переданные поля. Файлы (PHOTO / FILE) загружаются отдельно.': 'Bosqich maydonlari qiymatlari: kalit — maydon id, qiymat — satr; `null` yoki "" maydonni tozalaydi. Faqat yuborilgan maydonlar oʻzgaradi. Fayllar (PHOTO / FILE) alohida yuklanadi.',
    "Сайт, с которого начат вход через YIA Portal: у каждого свой клиент портала\nи свой redirect_uri.": "YIA Portal orqali kirish boshlangan sayt: har birining oʻz portal mijozi va oʻz redirect_uri si bor.",
    "Сотрудник входит через YIA Portal (по ПИНФЛ) и/или по логину и паролю:\nнужен хотя бы один из способов.": "Xodim YIA Portal orqali (JShShIR boʻyicha) va/yoki login va parol bilan kiradi: kamida bitta usul kerak.",
    "Ровно три перевода — `ru`, `uz`, `en`, каждый язык один раз. При изменении передаются все три.": "Aynan uchta tarjima — `ru`, `uz`, `en`, har bir til bir marta. Oʻzgartirishda uchalasi ham yuboriladi.",
    "Ровно три перевода — `ru`, `uz`, `en`, каждый язык один раз. При изменении передаются все три. Описание — на всех трёх языках или ни на одном.": "Aynan uchta tarjima — `ru`, `uz`, `en`, har bir til bir marta. Oʻzgartirishda uchalasi ham yuboriladi. Tavsif — uchala tilda yoki birortasida ham emas.",
    "Справочник для конструктора продукта (Фонд) и формы заявки (заявитель): какие типы полей можно добавить в этап, как их заполнять и какие ограничения у файлов. Значения `type` передаются в `field_type` при создании поля.": "Mahsulot konstruktori (Jamgʻarma) va ariza shakli (ariza beruvchi) uchun maʼlumotnoma: bosqichga qanday turdagi maydonlarni qoʻshish mumkin, ularni qanday toʻldirish kerak va fayllarga qanday cheklovlar bor. `type` qiymatlari maydon yaratishda `field_type` ga beriladi.",
    "Типы полей анкеты: названия на ru/uz/en и правила заполнения": "Anketa maydonlari turlari: ru/uz/en dagi nomlar va toʻldirish qoidalari",
    "Телефон": "Telefon",
    "Фото": "Surat",
    "`category_id` обязателен: активная категория из `GET /fund/product-categories`.": "`category_id` majburiy: `GET /fund/product-categories` dagi faol kategoriya.",
    "Все категории продуктов (с числом продуктов)": "Barcha mahsulot kategoriyalari (mahsulotlar soni bilan)",
    "Все продукты (фильтр по статусу и категории, поиск по названию)": "Barcha mahsulotlar (holat va kategoriya boʻyicha filtr, nom boʻyicha qidiruv)",
    "Изменить категорию, названия, описания, типы субъекта, сроки приёма или банки": "Kategoriya, nomlar, tavsiflar, subyekt turlari, qabul muddatlari yoki banklarni oʻzgartirish",
    "Изменить переводы, активность или порядок категории": "Kategoriya tarjimalari, faolligi yoki tartibini oʻzgartirish",
    "Категории продуктов; продукт относится к одной категории.": "Mahsulot kategoriyalari; mahsulot bitta kategoriyaga tegishli.",
    "Категории, в которых сейчас есть продукты для подачи заявки": "Hozir ariza berish mumkin boʻlgan mahsulotlari bor kategoriyalar",
    "Категорию с продуктами удалить нельзя — деактивируйте её или перенесите продукты.": "Mahsulotlari bor kategoriyani oʻchirib boʻlmaydi — uni nofaol qiling yoki mahsulotlarni koʻchiring.",
    "Категория из `GET /fund/product-categories` (активная).": "`GET /fund/product-categories` dagi kategoriya (faol).",
    "Категория из `GET /products/categories`": "`GET /products/categories` dagi kategoriya",
    "Категория по ID": "ID boʻyicha kategoriya",
    "Кредиты для бизнеса": "Biznes uchun kreditlar",
    "Неактивную категорию нельзя выбрать для продукта, а её продукты перестают быть видны заявителям и не принимают заявки.": "Nofaol kategoriyani mahsulot uchun tanlab boʻlmaydi, uning mahsulotlari esa ariza beruvchilarga koʻrinmaydi va arizalar qabul qilmaydi.",
    "Неактивную категорию нельзя выбрать для продукта; её продукты не видны заявителям.": "Nofaol kategoriyani mahsulot uchun tanlab boʻlmaydi; uning mahsulotlari ariza beruvchilarga koʻrinmaydi.",
    "Опубликованные продукты активных категорий в сроках приёма. С `subject_type` — только продукты для этого типа субъекта, с `category_id` — только этой категории. В `banks` — только активные банки продукта.": "Qabul muddatidagi faol kategoriyalarning eʼlon qilingan mahsulotlari. `subject_type` bilan — faqat shu subyekt turi uchun, `category_id` bilan — faqat shu kategoriya mahsulotlari. `banks` da — mahsulotning faqat faol banklari.",
    "Перенос в другую активную категорию.": "Boshqa faol kategoriyaga koʻchirish.",
    "Порядок в списке категорий.": "Kategoriyalar roʻyxatidagi tartib.",
    "Продукты: категории (Фонд)": "Mahsulotlar: kategoriyalar (Jamgʻarma)",
    "Создать категорию: название (и описание) на ru / uz / en": "Kategoriya yaratish: ru / uz / en dagi nom (va tavsif)",
    "Создать продукт (черновик): категория, названия, описания, типы субъекта, сроки, банки": "Mahsulot yaratish (qoralama): kategoriya, nomlar, tavsiflar, subyekt turlari, muddatlar, banklar",
    "Только активные категории; `products_count` — сколько продуктов категории сейчас принимают заявки (с `subject_type` — для этого типа субъекта).": "Faqat faol kategoriyalar; `products_count` — kategoriyaning nechta mahsuloti hozir ariza qabul qilmoqda (`subject_type` bilan — shu subyekt turi uchun).",
    "Удалить категорию без продуктов": "Mahsulotsiz kategoriyani oʻchirish",
    "Без авторизации.": "Avtorizatsiyasiz.",
    "Без авторизации. ИП и ООО — все 9 банков; самозанятым — только Microcreditbank, Xalq banki и Agrobank.": "Avtorizatsiyasiz. YaTT va MChJ uchun — barcha 9 ta bank; oʻzini oʻzi band qilganlarga — faqat Microcreditbank, Xalq banki va Agrobank.",
    "Заявки: Super Admin": "Arizalar: Super Admin",
    "Полное удаление заявки со всеми данными и файлами.": "Arizani barcha maʼlumotlari va fayllari bilan toʻliq oʻchirish.",
    "Удалить заявку целиком, в любом статусе (только Super Admin)": "Arizani toʻliq oʻchirish, istalgan holatda (faqat Super Admin)",
    "Удаляет заявку и всё связанное: историю статусов, скоринг, решения Фонда, Совета и банка, ответы анкеты, файлы на диске, документ-требование. Действие необратимо, запись об удалении не сохраняется.": "Arizani va unga bogʻliq hamma narsani oʻchiradi: holatlar tarixi, skoring, Jamgʻarma, Kengash va bank qarorlari, anketa javoblari, diskdagi fayllar, talab hujjati. Amalni qaytarib boʻlmaydi, oʻchirish haqida yozuv saqlanmaydi.",
    # ---------- поля с вариантами и условный показ ----------
    "Направление деятельности": "Faoliyat yoʻnalishi",
    "Производство": "Ishlab chiqarish",
    "Услуги": "Xizmatlar",
    "Выпускаемая продукция": "Ishlab chiqariladigan mahsulot",
    "Трикотаж": "Trikotaj",
    "Несколько вариантов": "Bir nechta variant",
    "[<id варианта>, ...]": "[<variant id>, ...]",
    "Нужны хотя бы один этап, хотя бы одно поле в каждом этапе и не меньше двух вариантов у каждого поля SELECT / RADIO / CHECKBOX; если банки указаны — хотя бы один активный. Продукт без банков: заявитель банк не выбирает, утверждение Советом завершает заявку. Заявители видят продукт в сроках приёма.": "Kamida bitta bosqich, har bir bosqichda kamida bitta maydon va har bir SELECT / RADIO / CHECKBOX maydonida kamida ikkita variant kerak; banklar koʻrsatilgan boʻlsa — kamida bittasi faol boʻlishi kerak. Banksiz mahsulot: ariza beruvchi bank tanlamaydi, arizani Kengash tasdiqlashi yakunlaydi. Ariza beruvchilar mahsulotni qabul muddatlarida koʻradi.",
    "Скопировать продукт в новый черновик (с банками, этапами, полями, вариантами и условиями)": "Mahsulotdan yangi qoralamaga nusxa olish (banklar, bosqichlar, maydonlar, variantlar va shartlar bilan)",
    "Добавить этап: номер, название на трёх языках, условие показа": "Bosqich qoʻshish: raqam, uch tildagi nom, koʻrsatish sharti",
    "Возвращает продукт целиком. Если по продукту уже есть заявки, этапы и поля менять нельзя (`product_locked`): скопируйте продукт (`POST /fund/products/{id}/copy`). `visible_when` — условие показа: поле SELECT / RADIO / CHECKBOX, расположенное раньше в анкете, и его варианты; иначе 400 `field_condition`. `null` — показывать всегда.": "Mahsulotni toʻliq qaytaradi. Agar mahsulot boʻyicha arizalar boʻlsa, bosqich va maydonlarni oʻzgartirib boʻlmaydi (`product_locked`): mahsulotdan nusxa oling (`POST /fund/products/{id}/copy`). `visible_when` — koʻrsatish sharti: anketada oldinroq joylashgan SELECT / RADIO / CHECKBOX maydoni va uning variantlari; aks holda 400 `field_condition`. `null` — doim koʻrsatish.",
    "Изменить номер, название или условие показа этапа": "Bosqich raqami, nomi yoki koʻrsatish shartini oʻzgartirish",
    "Возвращает продукт целиком. Если по продукту уже есть заявки, этапы и поля менять нельзя (`product_locked`): скопируйте продукт (`POST /fund/products/{id}/copy`). Если поля этапа управляют показом других этапов или полей — 409 `field_in_use_by_condition`: сначала снимите эти условия.": "Mahsulotni toʻliq qaytaradi. Agar mahsulot boʻyicha arizalar boʻlsa, bosqich va maydonlarni oʻzgartirib boʻlmaydi (`product_locked`): mahsulotdan nusxa oling (`POST /fund/products/{id}/copy`). Agar bosqich maydonlari boshqa bosqich yoki maydonlarning koʻrsatilishini boshqarsa — 409 `field_in_use_by_condition`: avval bu shartlarni olib tashlang.",
    "Добавить поле в этап: тип, название на трёх языках, обязательность, варианты, условие": "Bosqichga maydon qoʻshish: tur, uch tildagi nom, majburiylik, variantlar, shart",
    "Типы: STRING (текст), NUMBER (число), DATE (дата), PHONE (+998XXXXXXXXX), EMAIL, PHOTO (JPG/PNG/WEBP), FILE (PDF/DOCX), SELECT / RADIO (один вариант из списка), CHECKBOX (несколько вариантов). `max_files` — только для PHOTO и FILE. `options` (2–50 вариантов с названиями на трёх языках) — только для SELECT / RADIO / CHECKBOX и обязательны для них. Справочник типов с их атрибутами (`has_options`, `multiple`, `min_options` / `max_options`) — `GET /products/field-types`. Готовые тела запросов для каждого типа — в списке примеров. `visible_when` — условие показа: поле SELECT / RADIO / CHECKBOX, расположенное раньше в анкете, и его варианты; иначе 400 `field_condition`. `null` — показывать всегда. Возвращает продукт целиком. Если по продукту уже есть заявки, этапы и поля менять нельзя (`product_locked`): скопируйте продукт (`POST /fund/products/{id}/copy`).": "Turlar: STRING (matn), NUMBER (son), DATE (sana), PHONE (+998XXXXXXXXX), EMAIL, PHOTO (JPG/PNG/WEBP), FILE (PDF/DOCX), SELECT / RADIO (roʻyxatdan bitta variant), CHECKBOX (bir nechta variant). `max_files` — faqat PHOTO va FILE uchun. `options` (uch tildagi nomli 2–50 ta variant) — faqat SELECT / RADIO / CHECKBOX uchun va ular uchun majburiy. Turlar maʼlumotnomasi va ularning atributlari (`has_options`, `multiple`, `min_options` / `max_options`) — `GET /products/field-types`. Har bir tur uchun tayyor soʻrov tanalari — misollar roʻyxatida. `visible_when` — koʻrsatish sharti: anketada oldinroq joylashgan SELECT / RADIO / CHECKBOX maydoni va uning variantlari; aks holda 400 `field_condition`. `null` — doim koʻrsatish. Mahsulotni toʻliq qaytaradi. Agar mahsulot boʻyicha arizalar boʻlsa, bosqich va maydonlarni oʻzgartirib boʻlmaydi (`product_locked`): mahsulotdan nusxa oling (`POST /fund/products/{id}/copy`).",
    "Изменить поле: тип, название, обязательность, лимит файлов, порядок, условие показа": "Maydonni oʻzgartirish: tur, nom, majburiylik, fayllar limiti, tartib, koʻrsatish sharti",
    "Смена типа между SELECT / RADIO / CHECKBOX сохраняет варианты. Смена на тип без вариантов удаляет их; если поле управляет показом других полей или этапов — 409 `field_in_use_by_condition`. `visible_when` — условие показа: поле SELECT / RADIO / CHECKBOX, расположенное раньше в анкете, и его варианты; иначе 400 `field_condition`. `null` — показывать всегда. Возвращает продукт целиком. Если по продукту уже есть заявки, этапы и поля менять нельзя (`product_locked`): скопируйте продукт (`POST /fund/products/{id}/copy`).": "SELECT / RADIO / CHECKBOX orasida tur almashtirilsa, variantlar saqlanadi. Variantsiz turga oʻtilsa, ular oʻchiriladi; agar maydon boshqa maydon yoki bosqichlarning koʻrsatilishini boshqarsa — 409 `field_in_use_by_condition`. `visible_when` — koʻrsatish sharti: anketada oldinroq joylashgan SELECT / RADIO / CHECKBOX maydoni va uning variantlari; aks holda 400 `field_condition`. `null` — doim koʻrsatish. Mahsulotni toʻliq qaytaradi. Agar mahsulot boʻyicha arizalar boʻlsa, bosqich va maydonlarni oʻzgartirib boʻlmaydi (`product_locked`): mahsulotdan nusxa oling (`POST /fund/products/{id}/copy`).",
    "Возвращает продукт целиком. Если по продукту уже есть заявки, этапы и поля менять нельзя (`product_locked`): скопируйте продукт (`POST /fund/products/{id}/copy`). Если поле управляет показом других полей или этапов — 409 `field_in_use_by_condition`: сначала снимите эти условия.": "Mahsulotni toʻliq qaytaradi. Agar mahsulot boʻyicha arizalar boʻlsa, bosqich va maydonlarni oʻzgartirib boʻlmaydi (`product_locked`): mahsulotdan nusxa oling (`POST /fund/products/{id}/copy`). Agar maydon boshqa maydon yoki bosqichlarning koʻrsatilishini boshqarsa — 409 `field_in_use_by_condition`: avval bu shartlarni olib tashlang.",
    "Добавить вариант ответа в поле SELECT / RADIO / CHECKBOX": "SELECT / RADIO / CHECKBOX maydoniga javob varianti qoʻshish",
    "Название на трёх языках и порядок. Для других типов полей — 400 `field_options`. Возвращает продукт целиком. Если по продукту уже есть заявки, этапы и поля менять нельзя (`product_locked`): скопируйте продукт (`POST /fund/products/{id}/copy`).": "Uch tildagi nom va tartib. Boshqa turdagi maydonlar uchun — 400 `field_options`. Mahsulotni toʻliq qaytaradi. Agar mahsulot boʻyicha arizalar boʻlsa, bosqich va maydonlarni oʻzgartirib boʻlmaydi (`product_locked`): mahsulotdan nusxa oling (`POST /fund/products/{id}/copy`).",
    "Изменить название или порядок варианта ответа": "Javob varianti nomi yoki tartibini oʻzgartirish",
    "Удалить вариант ответа": "Javob variantini oʻchirish",
    "Возвращает продукт целиком. Если по продукту уже есть заявки, этапы и поля менять нельзя (`product_locked`): скопируйте продукт (`POST /fund/products/{id}/copy`). Если вариант используется в условии показа — 409 `field_in_use_by_condition`: сначала снимите это условие.": "Mahsulotni toʻliq qaytaradi. Agar mahsulot boʻyicha arizalar boʻlsa, bosqich va maydonlarni oʻzgartirib boʻlmaydi (`product_locked`): mahsulotdan nusxa oling (`POST /fund/products/{id}/copy`). Agar variant koʻrsatish shartida ishlatilsa — 409 `field_in_use_by_condition`: avval bu shartni olib tashlang.",
    "`values` — словарь «id поля → значение». Меняются только переданные поля; `null` или пустая строка очищает поле. Проверка по типу: NUMBER — число, DATE — ГГГГ-ММ-ДД, PHONE — +998XXXXXXXXX, EMAIL — адрес почты, SELECT / RADIO — id варианта, CHECKBOX — список id вариантов. Обязательность проверяется при отправке заявки. Файлы полей PHOTO / FILE загружаются через `POST .../fields/{field_id}/files`. Возвращает всю анкету (`form`): ответ на поле с вариантами может показать или скрыть другие поля и этапы (`visible_when`); ответы скрывшихся полей удаляются сразу. Скрытому этапу — 400 `stage_hidden`, скрытому полю — ошибка в `errors`.": "`values` — «maydon id → qiymat» lugʻati. Faqat yuborilgan maydonlar oʻzgaradi; `null` yoki boʻsh satr maydonni tozalaydi. Tur boʻyicha tekshiruv: NUMBER — son, DATE — YYYY-OO-KK, PHONE — +998XXXXXXXXX, EMAIL — pochta manzili, SELECT / RADIO — variant id, CHECKBOX — variant id lari roʻyxati. Majburiylik ariza yuborilganda tekshiriladi. PHOTO / FILE maydonlari fayllari `POST .../fields/{field_id}/files` orqali yuklanadi. Butun anketani (`form`) qaytaradi: variantli maydonga javob boshqa maydon va bosqichlarni koʻrsatishi yoki yashirishi mumkin (`visible_when`); yashirilgan maydonlar javoblari darhol oʻchiriladi. Yashirin bosqichga — 400 `stage_hidden`, yashirin maydonga — `errors` dagi xato.",
    "PHOTO — JPG/PNG/WEBP до 5 МБ, FILE — PDF/DOCX до 10 МБ. Не больше `max_files` файлов на поле. В скрытое условием поле — 400 `field_hidden`.": "PHOTO — JPG/PNG/WEBP 5 MB gacha, FILE — PDF/DOCX 10 MB gacha. Har bir maydonga `max_files` tadan koʻp boʻlmagan fayl. Shart bilan yashirilgan maydonga — 400 `field_hidden`.",
    "Только для SELECT / RADIO / CHECKBOX: варианты ответа (2–50), обязательно.": "Faqat SELECT / RADIO / CHECKBOX uchun: javob variantlari (2–50), majburiy.",
    "Условие показа: `field_id` — поле SELECT / RADIO / CHECKBOX, расположенное раньше в анкете (более ранний этап или то же поле выше по `sort_order`), `option_ids` — его варианты; показывается, если выбран хотя бы один из них. `null` — показывать всегда.": "Koʻrsatish sharti: `field_id` — anketada oldinroq joylashgan SELECT / RADIO / CHECKBOX maydoni (oldingi bosqich yoki shu bosqichda `sort_order` boʻyicha yuqoridagi maydon), `option_ids` — uning variantlari; ulardan kamida bittasi tanlangan boʻlsa koʻrsatiladi. `null` — doim koʻrsatish.",
    "Условие показа: `field_id` — поле SELECT / RADIO / CHECKBOX, расположенное раньше в анкете (более ранний этап или то же поле выше по `sort_order`), `option_ids` — его варианты; показывается, если выбран хотя бы один из них. `null` — показывать всегда. Не передано — условие не меняется.": "Koʻrsatish sharti: `field_id` — anketada oldinroq joylashgan SELECT / RADIO / CHECKBOX maydoni (oldingi bosqich yoki shu bosqichda `sort_order` boʻyicha yuqoridagi maydon), `option_ids` — uning variantlari; ulardan kamida bittasi tanlangan boʻlsa koʻrsatiladi. `null` — doim koʻrsatish. Yuborilmasa — shart oʻzgarmaydi.",
    "Порядок варианта в списке.": "Variantning roʻyxatdagi tartibi.",
    'Значения полей этапа: ключ — id поля, значение — строка; `null` или "" очищает поле.\nSELECT / RADIO — id варианта, CHECKBOX — список id вариантов. Меняются только\nпереданные поля. Файлы (PHOTO / FILE) загружаются отдельно.': 'Bosqich maydonlari qiymatlari: kalit — maydon id, qiymat — satr; `null` yoki "" maydonni tozalaydi. SELECT / RADIO — variant id, CHECKBOX — variant id lari roʻyxati. Faqat yuborilgan maydonlar oʻzgaradi. Fayllar (PHOTO / FILE) alohida yuklanadi.',
    "Поле SELECT / RADIO / CHECKBOX, расположенное раньше в анкете.": "Anketada oldinroq joylashgan SELECT / RADIO / CHECKBOX maydoni.",
    "Варианты этого поля; достаточно одного выбранного.": "Shu maydonning variantlari; bittasi tanlangani yetarli.",
    "Условие показа этапа или поля.": "Bosqich yoki maydonni koʻrsatish sharti.",
    # ---------- примеры тел запросов: этапы, поля, варианты ----------
    "Этап без условия": "Shartsiz bosqich",
    "Этап с условием показа": "Koʻrsatish sharti bor bosqich",
    "Этап виден, только если в поле 10 выбран вариант 21.": "Bosqich faqat 10-maydonda 21-variant tanlanganda koʻrinadi.",
    "Сведения о производстве": "Ishlab chiqarish haqida maʼlumot",
    "STRING — текст": "STRING — matn",
    "NUMBER — число": "NUMBER — son",
    "FILE / PHOTO — файлы с лимитом": "FILE / PHOTO — limitli fayllar",
    "`max_files` (1–10) учитывается только для PHOTO и FILE.": "`max_files` (1–10) faqat PHOTO va FILE uchun hisobga olinadi.",
    "Бизнес-план": "Biznes-reja",
    "SELECT — выпадающий список": "SELECT — ochiluvchi roʻyxat",
    "Один вариант из списка. `options` — от 2 до 50 вариантов.": "Roʻyxatdan bitta variant. `options` — 2 tadan 50 tagacha variant.",
    "Торговля": "Savdo",
    "RADIO — один вариант (радиокнопки)": "RADIO — bitta variant (radiotugmalar)",
    "Как SELECT, но фронт показывает все варианты сразу; удобно для 2–5 вариантов.": "SELECT kabi, lekin front barcha variantlarni birdaniga koʻrsatadi; 2–5 ta variant uchun qulay.",
    "Есть ли у вас опыт в бизнесе?": "Biznes tajribangiz bormi?",
    "Да": "Ha",
    "Нет": "Yoʻq",
    "CHECKBOX — несколько вариантов": "CHECKBOX — bir nechta variant",
    "Заявитель может отметить несколько вариантов.": "Ariza beruvchi bir nechta variantni belgilashi mumkin.",
    "Каналы продаж": "Sotuv kanallari",
    "Офлайн-магазин": "Oflayn doʻkon",
    "Интернет-магазин": "Internet-doʻkon",
    "Маркетплейсы": "Marketpleyslar",
    "Поле с условием показа": "Koʻrsatish sharti bor maydon",
    "Поле видно, только если в поле 10 (SELECT / RADIO / CHECKBOX выше в анкете) выбран вариант 21.": "Maydon faqat 10-maydonda (anketada yuqoridagi SELECT / RADIO / CHECKBOX) 21-variant tanlanganda koʻrinadi.",
    "Сделать поле необязательным": "Maydonni ixtiyoriy qilish",
    "Переименовать поле": "Maydon nomini oʻzgartirish",
    "Передаются все три перевода.": "Uchala tarjima ham yuboriladi.",
    "Сменить SELECT на RADIO": "SELECT ni RADIO ga almashtirish",
    "Между SELECT / RADIO / CHECKBOX варианты сохраняются.": "SELECT / RADIO / CHECKBOX orasida variantlar saqlanadi.",
    "Задать условие показа": "Koʻrsatish shartini belgilash",
    "Снять условие показа": "Koʻrsatish shartini olib tashlash",
    "`null` — показывать всегда.": "`null` — doim koʻrsatish.",
    "Новый вариант ответа": "Yangi javob varianti",
    "Сельское хозяйство": "Qishloq xoʻjaligi",
    # ---------- бюллетени Совета и E-IMZO ----------
    "E-IMZO: параметры страницы-моста для фронтенда": "E-IMZO: frontend uchun koʻprik sahifasi parametrlari",
    "Фронтенд открывает `bridge_url?client_id=…&origin=…&state=…` во всплывающем окне (`window.open`, без `noopener`), ждёт `postMessage` только от `bridge_origin` и передаёт полученный `code` в `POST /auth/eimzo/login` или в подписание бюллетеня. При `mock=true` вместо моста используется code `mock-<ПИНФЛ>`.": "Frontend `bridge_url?client_id=…&origin=…&state=…` sahifasini qalqib chiquvchi oynada ochadi (`window.open`, `noopener`siz), `postMessage`ni faqat `bridge_origin`dan kutadi va olingan `code`ni `POST /auth/eimzo/login`ga yoki byulletenni imzolashga uzatadi. `mock=true` boʻlganda koʻprik oʻrniga `mock-<JShShIR>` code ishlatiladi.",
    "E-IMZO: вход члена Совета ключом ЭЦП (обмен code на токены)": "E-IMZO: Kengash aʼzosining ERI kaliti bilan kirishi (code ni tokenlarga almashtirish)",
    "Единственный способ входа для роли «Член Совета»: вход через YIA Portal и по паролю для неё закрыт (403 `council_login_via_eimzo`). Пользователь ищется по ПИНФЛ сертификата и должен быть заранее заведён Super Admin с ролью «Член Совета».": "«Kengash aʼzosi» roli uchun yagona kirish usuli: YIA Portal va parol orqali kirish yopiq (403 `council_login_via_eimzo`). Foydalanuvchi sertifikatdagi JShShIR boʻyicha qidiriladi va Super Admin tomonidan «Kengash aʼzosi» roli bilan oldindan yaratilgan boʻlishi kerak.",
    "Бюллетени: рабочее окно Фонда": "Byulletenlar: Jamgʻarma ish oynasi",
    "Бюллетени: поиск по статусу, заявке, номеру или названию": "Byulletenlar: holat, ariza, raqam yoki nom boʻyicha qidiruv",
    "Создать бюллетень (multipart/form-data): сразу отправить или отложить": "Byulleten yaratish (multipart/form-data): darhol yuborish yoki keyinga qoldirish",
    "`status=PUBLISHED` — бюллетень сразу уходит всем активным членам Совета; `status=PENDING` — уйдёт автоматически в `send_at`. Файл `file` — PDF или DOCX до 10 МБ, необязателен. Если указан `application_id`, заявка должна быть на рассмотрении Фонда: она переходит в COUNCIL_REVIEW, а подписи членов Совета решают её («Против» любого — отказ, «Согласен» всех — отправка в банк). QR-код страницы проверки доступен сразу: `qr_url`, `verify_url`.": "`status=PUBLISHED` — byulleten darhol barcha faol Kengash aʼzolariga yuboriladi; `status=PENDING` — `send_at` vaqtida avtomatik yuboriladi. `file` fayli — 10 MB gacha PDF yoki DOCX, ixtiyoriy. `application_id` koʻrsatilsa, ariza Jamgʻarma koʻrib chiqishida boʻlishi kerak: u COUNCIL_REVIEW holatiga oʻtadi, Kengash aʼzolarining imzolari esa uni hal qiladi (birortasining «Qarshiman»i — rad etish, hammaning «Roziman»i — bankka yuborish). Tekshirish sahifasining QR kodi darhol mavjud: `qr_url`, `verify_url`.",
    "Счётчики бюллетеней по статусам и просроченные": "Holatlar boʻyicha va muddati oʻtgan byulletenlar hisoblagichlari",
    "Календарь Фонда: даты отправки (и плановые) и сроки подписания": "Jamgʻarma kalendari: yuborish sanalari (rejalashtirilganlari ham) va imzolash muddatlari",
    "Дни без событий не возвращаются. Диапазон — не больше 93 дней.": "Hodisasiz kunlar qaytarilmaydi. Oraliq — 93 kundan oshmasligi kerak.",
    "Первый день (по Ташкенту); по умолчанию — начало месяца.": "Birinchi kun (Toshkent vaqti boʻyicha); standart — oy boshi.",
    "Последний день включительно; по умолчанию — конец месяца.": "Oxirgi kun (shu kun ham kiradi); standart — oy oxiri.",
    "Бюллетень: кто подписал, а кто нет, решения и сертификаты ЭЦП": "Byulleten: kim imzolagan va kim imzolamagan, qarorlar va ERI sertifikatlari",
    "Изменить бюллетень: до отправки — всё, после — только срок подписания": "Byulletenni oʻzgartirish: yuborilgunga qadar — hammasi, keyin — faqat imzolash muddati",
    "Удалить неотправленный бюллетень (PENDING)": "Yuborilmagan byulletenni oʻchirish (PENDING)",
    "Связанная заявка возвращается Фонду (COUNCIL_REVIEW → FUND_REVIEW).": "Bogʻlangan ariza Jamgʻarmaga qaytariladi (COUNCIL_REVIEW → FUND_REVIEW).",
    "Прикрепить или заменить файл (PDF / DOCX) — только до отправки": "Fayl biriktirish yoki almashtirish (PDF / DOCX) — faqat yuborilgunga qadar",
    "Убрать файл — только до отправки": "Faylni olib tashlash — faqat yuborilgunga qadar",
    "Скачать файл бюллетеня": "Byulleten faylini yuklab olish",
    "QR-код страницы проверки бюллетеня (SVG)": "Byulletenni tekshirish sahifasining QR kodi (SVG)",
    "QR ведёт на `verify_url`: название, описание, данные файла, кто подписал и статус.": "QR `verify_url`ga olib boradi: nomi, tavsifi, fayl maʼlumotlari, kim imzolagani va holati.",
    "Отправить отложенный бюллетень сейчас (PENDING → PUBLISHED)": "Keyinga qoldirilgan byulletenni hozir yuborish (PENDING → PUBLISHED)",
    "Получатели — все активные члены Совета с правом решения и ПИНФЛ.": "Qabul qiluvchilar — qaror qabul qilish huquqi va JShShIRga ega barcha faol Kengash aʼzolari.",
    "Аннулировать бюллетень": "Byulletenni bekor qilish",
    "Подписи сохраняются, страница проверки по QR показывает «Аннулирован». Заявка, которую Совет ещё не решил, возвращается Фонду (COUNCIL_REVIEW → FUND_REVIEW).": "Imzolar saqlanadi, QR orqali tekshirish sahifasi «Bekor qilingan» deb koʻrsatadi. Kengash hali hal qilmagan ariza Jamgʻarmaga qaytariladi (COUNCIL_REVIEW → FUND_REVIEW).",
    "Бюллетени: рабочее окно Совета": "Byulletenlar: Kengash ish oynasi",
    "Мои бюллетени: новые, на подпись, подписанные, просроченные": "Mening byulletenlarim: yangi, imzolash uchun, imzolangan, muddati oʻtgan",
    "Только бюллетени, отправленные этому члену Совета. Видны только собственный статус и решение — чужие подписи не показываются.": "Faqat shu Kengash aʼzosiga yuborilgan byulletenlar. Faqat oʻz holati va qarori koʻrinadi — boshqalarning imzolari koʻrsatilmaydi.",
    "`new` — ещё не открытые; `to_sign` — ждут моей подписи (срок не прошёл); `signed` — подписанные; `overdue` — срок прошёл без подписи; `all` — все.": "`new` — hali ochilmaganlar; `to_sign` — imzoimni kutayotganlar (muddat oʻtmagan); `signed` — imzolanganlar; `overdue` — imzosiz muddati oʻtganlar; `all` — hammasi.",
    "Счётчики вкладок: новые, на подпись, подписанные, просроченные": "Boʻlimlar hisoblagichlari: yangi, imzolash uchun, imzolangan, muddati oʻtgan",
    "Мой календарь: когда пришёл бюллетень и до какого дня его подписать": "Mening kalendarim: byulleten qachon kelgani va uni qaysi kungacha imzolash kerakligi",
    "Открыть бюллетень (просмотр фиксируется)": "Byulletenni ochish (koʻrish qayd etiladi)",
    "`my.can_sign` и `my.sign_blockers` показывают, можно ли подписать. Если бюллетень относится к заявке, её можно открыть по `application.url`.": "`my.can_sign` va `my.sign_blockers` imzolash mumkinligini koʻrsatadi. Byulleten arizaga tegishli boʻlsa, uni `application.url` orqali ochish mumkin.",
    "Открыть файл бюллетеня (просмотр файла фиксируется)": "Byulleten faylini ochish (faylni koʻrish qayd etiladi)",
    "Подписать бюллетень ключом E-IMZO: «Согласен» или «Против»": "Byulletenni E-IMZO kaliti bilan imzolash: «Roziman» yoki «Qarshiman»",
    "Сначала откройте бюллетень и прикреплённый файл. Затем фронтенд открывает страницу-мост E-IMZO (`GET /auth/eimzo/config`), член Совета подписывает своим ключом, и полученный `code` передаётся сюда вместе с решением. ПИНФЛ сертификата должен совпасть с ПИНФЛ члена Совета. Подписать можно один раз и до срока. Если бюллетень относится к заявке: «Против» — заявка отклоняется Советом, «Согласен» всех членов — заявка уходит в банк.": "Avval byulletenni va biriktirilgan faylni oching. Soʻng frontend E-IMZO koʻprik sahifasini ochadi (`GET /auth/eimzo/config`), Kengash aʼzosi oʻz kaliti bilan imzolaydi va olingan `code` qaror bilan birga shu yerga uzatiladi. Sertifikatdagi JShShIR Kengash aʼzosining JShShIRiga mos kelishi kerak. Bir marta va muddatgacha imzolash mumkin. Byulleten arizaga tegishli boʻlsa: «Qarshiman» — ariza Kengash tomonidan rad etiladi, barcha aʼzolarning «Roziman»i — ariza bankka yuboriladi.",
    "Бюллетени: проверка по QR": "Byulletenlar: QR orqali tekshirish",
    "Проверка бюллетеня по QR: данные документа, кто подписал и статус": "Byulletenni QR orqali tekshirish: hujjat maʼlumotlari, kim imzolagani va holati",
    "Публичная ручка без авторизации. `validity`: `VALID` — документ действителен, `CANCELLED` — аннулирован. Неизвестный `public_id` — 404.": "Avtorizatsiyasiz ochiq endpoint. `validity`: `VALID` — hujjat haqiqiy, `CANCELLED` — bekor qilingan. Notanish `public_id` — 404.",
    "PDF или DOCX, до 10 МБ.": "PDF yoki DOCX, 10 MB gacha.",
    "Причина аннулирования.": "Bekor qilish sababi.",
    "Название бюллетеня.": "Byulleten nomi.",
    "Описание / текст бюллетеня.": "Byulleten tavsifi / matni.",
    "`PUBLISHED` — отправить членам Совета сразу; `PENDING` — отправить автоматически в `send_at`.": "`PUBLISHED` — Kengash aʼzolariga darhol yuborish; `PENDING` — `send_at` vaqtida avtomatik yuborish.",
    "Дата отправки членам Совета; обязательна для `PENDING`. Дата и время ISO 8601; без часового пояса — по Ташкенту (UTC+5).": "Kengash aʼzolariga yuborish sanasi; `PENDING` uchun majburiy. ISO 8601 sana va vaqt; vaqt mintaqasisiz — Toshkent vaqti (UTC+5).",
    "Срок подписания. Дата и время ISO 8601; без часового пояса — по Ташкенту (UTC+5).": "Imzolash muddati. ISO 8601 sana va vaqt; vaqt mintaqasisiz — Toshkent vaqti (UTC+5).",
    "Заявка на рассмотрении Фонда (FUND_REVIEW), если бюллетень относится к ней. Заявка сразу переходит в COUNCIL_REVIEW, решения по бюллетеню решают заявку.": "Byulleten tegishli boʻlsa, Jamgʻarma koʻrib chiqayotgan ariza (FUND_REVIEW). Ariza darhol COUNCIL_REVIEW holatiga oʻtadi, byulleten boʻyicha qarorlar arizani hal qiladi.",
    "Поля формы создания бюллетеня (multipart/form-data, файл — полем `file`).": "Byulleten yaratish formasi maydonlari (multipart/form-data, fayl — `file` maydonida).",
    "`AGREE` — «Согласен», `AGAINST` — «Против».": "`AGREE` — «Roziman», `AGAINST` — «Qarshiman».",
    "Комментарий к решению.": "Qarorga izoh.",
    "Одноразовый code страницы-моста E-IMZO, полученный при подписании (60 секунд). ПИНФЛ сертификата должен совпадать с ПИНФЛ члена Совета. При `EIMZO_MOCK=true` — `mock-<ПИНФЛ>`.": "Imzolashda olingan E-IMZO koʻprik sahifasining bir martalik code i (60 soniya). Sertifikatdagi JShShIR Kengash aʼzosining JShShIRiga mos kelishi kerak. `EIMZO_MOCK=true` boʻlganda — `mock-<JShShIR>`.",
    "Дата и время ISO 8601; без часового пояса — по Ташкенту (UTC+5).": "ISO 8601 sana va vaqt; vaqt mintaqasisiz — Toshkent vaqti (UTC+5).",
    "До отправки (PENDING) меняется всё; после отправки — только срок подписания.": "Yuborilgunga qadar (PENDING) hammasi oʻzgaradi; yuborilgandan keyin — faqat imzolash muddati.",
    "Вкладки рабочего окна члена Совета.": "Kengash aʼzosi ish oynasining boʻlimlari.",
    "Одноразовый code из сообщения `eimzo:result` страницы-моста E-IMZO (живёт 60 секунд). При `EIMZO_MOCK=true` — `mock-<ПИНФЛ>`.": "E-IMZO koʻprik sahifasining `eimzo:result` xabaridagi bir martalik code (60 soniya amal qiladi). `EIMZO_MOCK=true` boʻlganda — `mock-<JShShIR>`.",
    "Создание, отправка членам Совета, статус подписания, QR-код, аннулирование.": "Yaratish, Kengash aʼzolariga yuborish, imzolash holati, QR kod, bekor qilish.",
    "Мои бюллетени, календарь, просмотр и подпись ключом E-IMZO.": "Mening byulletenlarim, kalendar, koʻrish va E-IMZO kaliti bilan imzolash.",
    "Публичная проверка документа по QR-коду.": "Hujjatni QR kod orqali ochiq tekshirish.",
    "FAQ: сайт": "FAQ: sayt",
    "Вопросы и ответы для сайта (только активные)": "Sayt uchun savol-javoblar (faqat faollari)",
    "Без авторизации. Порядок — по `sort_order`, затем по `id`. Переводы ru / uz / en.": "Avtorizatsiyasiz. Tartib — `sort_order`, soʻng `id` boʻyicha. Tarjimalar ru / uz / en.",
    "Кто может подать заявку?": "Kim ariza topshirishi mumkin?",
    "Молодёжь от 18 до 30 лет, зарегистрированная в Узбекистане.": "Oʻzbekistonda roʻyxatdan oʻtgan 18 yoshdan 30 yoshgacha boʻlgan yoshlar.",
    "FAQ: управление (маркетинг)": "FAQ: boshqaruv (marketing)",
    "Все вопросы, включая неактивные": "Barcha savollar, nofaollari ham",
    "Создать вопрос: вопрос и ответ на ru / uz / en": "Savol yaratish: ru / uz / en tillarida savol va javob",
    "Вопрос по ID": "ID boʻyicha savol",
    "Изменить переводы, активность или порядок вопроса": "Savol tarjimalari, faolligi yoki tartibini oʻzgartirish",
    "Удалить вопрос": "Savolni oʻchirish",
    "Чтобы временно скрыть вопрос с сайта, достаточно `is_active=false`.": "Savolni saytdan vaqtincha yashirish uchun `is_active=false` yetarli.",
    "Неактивный вопрос не показывается на сайте.": "Nofaol savol saytda koʻrsatilmaydi.",
    "Порядок на сайте: меньше — выше.": "Saytdagi tartib: kichigi — yuqorida.",
    "Вопрос, до 500 символов.": "Savol, 500 belgigacha.",
    "Ответ, до 10 000 символов.": "Javob, 10 000 belgigacha.",
    "Вопросы и ответы, которые показывает сайт.": "Sayt koʻrsatadigan savol-javoblar.",
    "Ведение вопросов и ответов отделом маркетинга (права faq.*).": "Savol-javoblarni marketing boʻlimi yuritadi (faq.* huquqlari).",
    "Новости: сайт": "Yangiliklar: sayt",
    "Лента новостей сайта (опубликованные), новые сверху": "Sayt yangiliklari lentasi (eʼlon qilinganlari), yangilari yuqorida",
    "Без авторизации. Отложенные новости появляются в ленте сами, когда наступает время публикации. Фото — по `photo.url`.": "Avtorizatsiyasiz. Kechiktirilgan yangiliklar eʼlon vaqti kelganda lentada oʻzi paydo boʻladi. Rasm — `photo.url` boʻyicha.",
    "Фонд открыл приём заявок": "Jamgʻarma arizalar qabulini boshladi",
    "С 1 декабря молодёжь может подать заявку на льготный кредит.": "1-dekabrdan yoshlar imtiyozli kreditga ariza topshirishi mumkin.",
    "Новость для сайта": "Sayt uchun yangilik",
    "Без авторизации. Черновик и ещё не опубликованная новость — 404.": "Avtorizatsiyasiz. Qoralama va hali eʼlon qilinmagan yangilik — 404.",
    "Фото опубликованной новости": "Eʼlon qilingan yangilik rasmi",
    "Новости: управление (маркетинг)": "Yangiliklar: boshqaruv (marketing)",
    "Все новости: черновики, отложенные и опубликованные": "Barcha yangiliklar: qoralamalar, kechiktirilganlar va eʼlon qilinganlar",
    "Создать новость (multipart/form-data): сразу, в выбранное время или черновик": "Yangilik yaratish (multipart/form-data): darhol, tanlangan vaqtda yoki qoralama",
    "Заголовок и текст — на трёх языках: `title_ru`, `title_uz`, `title_en`, `text_ru`, `text_uz`, `text_en`. `status=PUBLISHED` — новость сразу на сайте; `status=SCHEDULED` + `publish_at` — появится на сайте в это время; `status=DRAFT` — черновик. Фото `photo` (JPEG / PNG / WEBP) необязательно.": "Sarlavha va matn — uch tilda: `title_ru`, `title_uz`, `title_en`, `text_ru`, `text_uz`, `text_en`. `status=PUBLISHED` — yangilik darhol saytda; `status=SCHEDULED` + `publish_at` — saytda shu vaqtda paydo boʻladi; `status=DRAFT` — qoralama. `photo` rasmi (JPEG / PNG / WEBP) majburiy emas.",
    "Новость по ID": "ID boʻyicha yangilik",
    "Изменить переводы, дату, публикацию новости": "Yangilik tarjimalari, sanasi va eʼlonini oʻzgartirish",
    "`status=PUBLISHED` — опубликовать сейчас (у уже опубликованной дата публикации не меняется); `SCHEDULED` + `publish_at` — перенести публикацию; `DRAFT` — снять с сайта. Фото — `PUT` / `DELETE /{news_id}/photo`.": "`status=PUBLISHED` — hozir eʼlon qilish (eʼlon qilinganining eʼlon sanasi oʻzgarmaydi); `SCHEDULED` + `publish_at` — eʼlonni koʻchirish; `DRAFT` — saytdan olish. Rasm — `PUT` / `DELETE /{news_id}/photo`.",
    "Удалить новость вместе с фото": "Yangilikni rasmi bilan oʻchirish",
    "Чтобы только убрать новость с сайта, переведите её в `DRAFT`.": "Yangilikni faqat saytdan olish uchun uni `DRAFT` holatiga oʻtkazing.",
    "Фото новости (любой, в том числе черновика)": "Yangilik rasmi (har qanday, qoralamaniki ham)",
    "Загрузить или заменить фото новости": "Yangilik rasmini yuklash yoki almashtirish",
    "Удалить фото новости": "Yangilik rasmini oʻchirish",
    "Заголовок (ru).": "Sarlavha (ru).",
    "Заголовок (uz).": "Sarlavha (uz).",
    "Заголовок (en).": "Sarlavha (en).",
    "Текст (ru).": "Matn (ru).",
    "Текст (uz).": "Matn (uz).",
    "Текст (en).": "Matn (en).",
    "Дата новости для сайта. Не указана — дата публикации (по Ташкенту).": "Sayt uchun yangilik sanasi. Koʻrsatilmasa — eʼlon sanasi (Toshkent vaqti).",
    "`PUBLISHED` — опубликовать сразу; `SCHEDULED` — опубликовать в `publish_at` (обязательна, в будущем); `DRAFT` — черновик, на сайте не виден.": "`PUBLISHED` — darhol eʼlon qilish; `SCHEDULED` — `publish_at` vaqtida eʼlon qilish (majburiy, kelajakda); `DRAFT` — qoralama, saytda koʻrinmaydi.",
    "Дата и время публикации для `SCHEDULED`. Дата и время ISO 8601; без часового пояса — по Ташкенту (UTC+5).": "`SCHEDULED` uchun eʼlon sanasi va vaqti. Sana va vaqt ISO 8601; vaqt mintaqasisiz — Toshkent vaqti (UTC+5).",
    "Фото JPEG / PNG / WEBP, необязательно.": "JPEG / PNG / WEBP rasm, majburiy emas.",
    "Поля формы создания новости (multipart/form-data, фото — полем `photo`).": "Yangilik yaratish formasi maydonlari (multipart/form-data, rasm — `photo` maydonida).",
    "Что видит маркетинг: черновик, ждёт публикации или уже на сайте.": "Marketing koʻradigan holat: qoralama, eʼlonni kutmoqda yoki saytda.",
    "Заголовок, до 500 символов.": "Sarlavha, 500 belgigacha.",
    "Текст новости, до 50 000 символов.": "Yangilik matni, 50 000 belgigacha.",
    "Дата новости для сайта.": "Sayt uchun yangilik sanasi.",
    "Новое время публикации: вместе со `status=SCHEDULED` или для новости, которая ещё ждёт публикации. Дата и время ISO 8601; без часового пояса — по Ташкенту (UTC+5).": "Yangi eʼlon vaqti: `status=SCHEDULED` bilan birga yoki hali eʼlonni kutayotgan yangilik uchun. Sana va vaqt ISO 8601; vaqt mintaqasisiz — Toshkent vaqti (UTC+5).",
    "Фото меняется отдельно: `PUT` / `DELETE /marketing/news/{id}/photo`.": "Rasm alohida oʻzgartiriladi: `PUT` / `DELETE /marketing/news/{id}/photo`.",
    "Фильтры: `state`, `search` (по заголовку), `source` — `MARKETING` (созданы в админке) или `TELEGRAM` (посты канала, сохранённые ботом; у них `telegram_url` — ссылка на пост).": "Filtrlar: `state`, `search` (sarlavha boʻyicha), `source` — `MARKETING` (admin panelda yaratilgan) yoki `TELEGRAM` (bot saqlagan kanal postlari; ularda `telegram_url` — postga havola).",
    "Календарь событий: дни, в которые есть события (точки в календаре)": "Tadbirlar kalendari: tadbir boʻlgan kunlar (kalendardagi nuqtalar)",
    "Без авторизации. Возвращает только дни с активными событиями и их число; дни без событий не приходят. По умолчанию — текущий месяц; диапазон — не больше 93 дней. События выбранного дня — `GET /events?date=YYYY-MM-DD`.": "Avtorizatsiyasiz. Faqat faol tadbirlar boʻlgan kunlar va ularning soni qaytariladi; tadbirsiz kunlar kelmaydi. Standart — joriy oy; oraliq — 93 kundan oshmasligi kerak. Tanlangan kun tadbirlari — `GET /events?date=YYYY-MM-DD`.",
    "Без авторизации. Фильтр: `date` — события одного дня (клик по дню календаря) или диапазон `date_from`, `date_to`.": "Avtorizatsiyasiz. Filtr: `date` — bir kunning tadbirlari (kalendardagi kunni bosish) yoki `date_from`, `date_to` oraligʻi.",
    "Календарь событий для админки: дни с событиями, включая неактивные": "Admin panel uchun tadbirlar kalendari: tadbirli kunlar, nofaollari ham",
    "По умолчанию — текущий месяц; диапазон — не больше 93 дней.": "Standart — joriy oy; oraliq — 93 kundan oshmasligi kerak.",
    "Первый день; по умолчанию — 1-е число текущего месяца.": "Birinchi kun; standart — joriy oyning 1-sanasi.",
    "События одного дня — для выбранного дня в календаре.": "Bir kunning tadbirlari — kalendarda tanlangan kun uchun.",
    "Фото события": "Tadbir surati",
    "Создать событие (multipart/form-data)": "Tadbir yaratish (multipart/form-data)",
    "Заголовок и текст — на трёх языках: `title_ru`, `title_uz`, `title_en`, `text_ru`, `text_uz`, `text_en`; `date` — дата события. Необязательно: `is_active`, `photo` (JPEG / PNG / WEBP).": "Sarlavha va matn — uch tilda: `title_ru`, `title_uz`, `title_en`, `text_ru`, `text_uz`, `text_en`; `date` — tadbir sanasi. Ixtiyoriy: `is_active`, `photo` (JPEG / PNG / WEBP).",
    "Фото — `PUT` / `DELETE /{event_id}/photo`.": "Surat — `PUT` / `DELETE /{event_id}/photo`.",
    "Фото события (в том числе неактивного)": "Tadbir surati (nofaol tadbirniki ham)",
    "Загрузить или заменить фото события": "Tadbir suratini yuklash yoki almashtirish",
    "Удалить фото события": "Tadbir suratini oʻchirish",
    "Удалить событие вместе с фото": "Tadbirni surati bilan birga oʻchirish",
    "Фото меняется отдельно: `PUT` / `DELETE /{id}/photo`.": "Surat alohida oʻzgartiriladi: `PUT` / `DELETE /{id}/photo`.",
    "Общий статус бюллетеня.\n\nPENDING — создан, ждёт даты отправки (`send_at`) и членам Совета не виден;\nPUBLISHED — отправлен всем активным членам Совета, подписей ещё нет;\nPARTIALLY_SIGNED — подписала часть членов; COMPLETED — подписали все;\nEXPIRED — срок подписания прошёл, подписали не все (подписи закрыты);\nCANCELLED — аннулирован Фондом (страница QR показывает «Аннулирован»).": "Byulletenning umumiy holati.\n\nPENDING — yaratilgan, yuborish sanasini (`send_at`) kutmoqda va Kengash aʼzolariga koʻrinmaydi;\nPUBLISHED — barcha faol Kengash aʼzolariga yuborilgan, hali imzo yoʻq;\nPARTIALLY_SIGNED — aʼzolarning bir qismi imzolagan; COMPLETED — hammasi imzolagan;\nEXPIRED — imzolash muddati oʻtgan, hammasi imzolamagan (imzolash yopilgan);\nCANCELLED — Jamgʻarma tomonidan bekor qilingan (QR sahifasi «Bekor qilingan» deb koʻrsatadi).",
    "PDF бюллетеня: все сведения, решения членов Совета и QR-код внизу": "Byulleten PDF: barcha maʼlumotlar, Kengash aʼzolarining qarorlari va pastda QR kod",
    "Документ собирается из текущих данных: статус, подписи и срок — на момент выгрузки. Доступен сразу после создания (`pdf_url` в ответе). QR внизу ведёт на `verify_url`.": "Hujjat joriy maʼlumotlardan yigʻiladi: holat, imzolar va muddat — yuklab olish paytidagi. Yaratilgandan soʻng darhol mavjud (javobdagi `pdf_url`). Pastdagi QR `verify_url` ga olib boradi.",
    "Подписи сохраняются, страница проверки по QR показывает «Аннулирован». Заявка, которую Совет ещё не решил, возвращается Фонду (COUNCIL_REVIEW → FUND_REVIEW). Завершённый бюллетень (COMPLETED) аннулировать нельзя — 400 `bulletin_status`.": "Imzolar saqlanadi, QR orqali tekshirish sahifasi «Bekor qilingan» deb koʻrsatadi. Kengash hali hal qilmagan ariza Jamgʻarmaga qaytariladi (COUNCIL_REVIEW → FUND_REVIEW). Yakunlangan byulletenni (COMPLETED) bekor qilib boʻlmaydi — 400 `bulletin_status`.",
    "Документ из текущих данных. Просмотр PDF не заменяет просмотр файла для подписи.": "Hujjat joriy maʼlumotlardan. PDF ni koʻrish imzolash uchun faylni koʻrish oʻrnini bosmaydi.",
    "PDF бюллетеня: все сведения, решения и QR-код внизу.": "Byulleten PDF: barcha maʼlumotlar, qarorlar va pastda QR kod.",
    "PDF бюллетеня: все сведения и QR-код внизу.": "Byulleten PDF: barcha maʼlumotlar va pastda QR kod.",
    "Опубликованные новости для сайта.": "Sayt uchun eʼlon qilingan yangiliklar.",
    "Новости на трёх языках с фото: черновик, отложенная или сразу на сайте.": "Uch tildagi rasmli yangiliklar: qoralama, kechiktirilgan yoki darhol saytda.",
    "Черновики, отложенные или на сайте.": "Qoralamalar, kechiktirilganlar yoki saytdagilar.",
    "Поиск по заголовку.": "Sarlavha boʻyicha qidiruv.",
    "События: сайт": "Tadbirlar: sayt",
    "События для сайта (активные), сначала поздние по дате": "Sayt uchun tadbirlar (faollari), avval sanasi kechroqlari",
    "Без авторизации. Фильтр по дате: `date_from`, `date_to`.": "Avtorizatsiyasiz. Sana boʻyicha filtr: `date_from`, `date_to`.",
    "День открытых дверей": "Ochiq eshiklar kuni",
    "Приглашаем молодёжь в офис Фонда.": "Yoshlarni Jamgʻarma ofisiga taklif qilamiz.",
    "Событие для сайта": "Sayt uchun tadbir",
    "Без авторизации. Неактивное событие — 404.": "Avtorizatsiyasiz. Nofaol tadbir — 404.",
    "События: управление (маркетинг)": "Tadbirlar: boshqaruv (marketing)",
    "Все события, включая неактивные": "Barcha tadbirlar, nofaollari ham",
    "Создать событие: заголовок и текст на ru / uz / en, дата": "Tadbir yaratish: ru / uz / en tillarida sarlavha va matn, sana",
    "Событие по ID": "ID boʻyicha tadbir",
    "Изменить переводы, дату или активность события": "Tadbir tarjimalari, sanasi yoki faolligini oʻzgartirish",
    "Удалить событие": "Tadbirni oʻchirish",
    "О нас: сайт": "Biz haqimizda: sayt",
    "Разделы страницы «О нас» (активные), по порядку": "«Biz haqimizda» sahifasi boʻlimlari (faollari), tartib boʻyicha",
    "Без авторизации. Порядок — по `sort_order`, затем по `id`.": "Avtorizatsiyasiz. Tartib — `sort_order`, soʻng `id` boʻyicha.",
    "Наша миссия": "Bizning vazifamiz",
    "Поддержка молодёжного предпринимательства.": "Yoshlar tadbirkorligini qoʻllab-quvvatlash.",
    "О нас: управление (маркетинг)": "Biz haqimizda: boshqaruv (marketing)",
    "Все разделы «О нас», включая неактивные": "«Biz haqimizda»ning barcha boʻlimlari, nofaollari ham",
    "Создать раздел «О нас»: заголовок и текст на ru / uz / en": "«Biz haqimizda» boʻlimini yaratish: ru / uz / en tillarida sarlavha va matn",
    "Раздел «О нас» по ID": "ID boʻyicha «Biz haqimizda» boʻlimi",
    "Изменить переводы, порядок или активность раздела «О нас»": "«Biz haqimizda» boʻlimi tarjimalari, tartibi yoki faolligini oʻzgartirish",
    "Удалить раздел «О нас»": "«Biz haqimizda» boʻlimini oʻchirish",
    "Члены Совета: сайт": "Kengash aʼzolari: sayt",
    "Члены Совета для сайта (активные), по `queue_number`": "Sayt uchun Kengash aʼzolari (faollari), `queue_number` boʻyicha",
    "Без авторизации. Фото — по `photo.url`.": "Avtorizatsiyasiz. Rasm — `photo.url` boʻyicha.",
    "Валиев Али Каримович": "Valiyev Ali Karimovich",
    "Председатель Совета": "Kengash raisi",
    "Карточка члена Совета для сайта": "Sayt uchun Kengash aʼzosi kartochkasi",
    "Без авторизации. Неактивная карточка — 404.": "Avtorizatsiyasiz. Nofaol kartochka — 404.",
    "Фото члена Совета": "Kengash aʼzosi rasmi",
    "Члены Совета: управление (маркетинг)": "Kengash aʼzolari: boshqaruv (marketing)",
    "Члены Совета: все карточки, включая неактивные, по `queue_number`": "Kengash aʼzolari: barcha kartochkalar, nofaollari ham, `queue_number` boʻyicha",
    "Добавить члена Совета (multipart/form-data)": "Kengash aʼzosini qoʻshish (multipart/form-data)",
    "Ф.И.О. и описание — на трёх языках: `full_name_ru`, `full_name_uz`, `full_name_en`, `description_ru`, `description_uz`, `description_en`. Необязательно: `phone_number` (+998XXXXXXXXX), `email`, `queue_number` (место в списке; не указано — в конец), `photo` (JPEG / PNG / WEBP).": "F.I.Sh. va tavsif — uch tilda: `full_name_ru`, `full_name_uz`, `full_name_en`, `description_ru`, `description_uz`, `description_en`. Majburiy emas: `phone_number` (+998XXXXXXXXX), `email`, `queue_number` (roʻyxatdagi oʻrni; koʻrsatilmasa — oxiriga), `photo` (JPEG / PNG / WEBP).",
    "Карточка члена Совета по ID": "ID boʻyicha Kengash aʼzosi kartochkasi",
    "Изменить карточку члена Совета: переводы, контакты, место в списке, активность": "Kengash aʼzosi kartochkasini oʻzgartirish: tarjimalar, kontaktlar, roʻyxatdagi oʻrni, faollik",
    "`queue_number` переставляет карточку на это место, остальные сдвигаются. Фото — `PUT` / `DELETE /{person_id}/photo`.": "`queue_number` kartochkani shu oʻringa qoʻyadi, qolganlari suriladi. Rasm — `PUT` / `DELETE /{person_id}/photo`.",
    "Удалить карточку члена Совета вместе с фото": "Kengash aʼzosi kartochkasini rasmi bilan oʻchirish",
    "Номера остальных карточек сдвигаются, пропусков в списке нет.": "Qolgan kartochkalar raqamlari suriladi, roʻyxatda boʻshliq qolmaydi.",
    "Фото члена Совета (в том числе неактивной карточки)": "Kengash aʼzosi rasmi (nofaol kartochkaniki ham)",
    "Загрузить или заменить фото члена Совета": "Kengash aʼzosi rasmini yuklash yoki almashtirish",
    "Удалить фото члена Совета": "Kengash aʼzosi rasmini oʻchirish",
    "Руководство: сайт": "Rahbariyat: sayt",
    "Руководство для сайта (активные), по `queue_number`": "Sayt uchun rahbariyat (faollari), `queue_number` boʻyicha",
    "Карточка руководителя для сайта": "Sayt uchun rahbar kartochkasi",
    "Фото руководителя": "Rahbar rasmi",
    "Руководство: управление (маркетинг)": "Rahbariyat: boshqaruv (marketing)",
    "Руководство: все карточки, включая неактивные, по `queue_number`": "Rahbariyat: barcha kartochkalar, nofaollari ham, `queue_number` boʻyicha",
    "Добавить руководителя (multipart/form-data)": "Rahbarni qoʻshish (multipart/form-data)",
    "Карточка руководителя по ID": "ID boʻyicha rahbar kartochkasi",
    "Изменить карточку руководителя: переводы, контакты, место в списке, активность": "Rahbar kartochkasini oʻzgartirish: tarjimalar, kontaktlar, roʻyxatdagi oʻrni, faollik",
    "Удалить карточку руководителя вместе с фото": "Rahbar kartochkasini rasmi bilan oʻchirish",
    "Фото руководителя (в том числе неактивной карточки)": "Rahbar rasmi (nofaol kartochkaniki ham)",
    "Загрузить или заменить фото руководителя": "Rahbar rasmini yuklash yoki almashtirish",
    "Удалить фото руководителя": "Rahbar rasmini oʻchirish",
    "Порядок на странице: меньше — выше.": "Sahifadagi tartib: kichigi — yuqorida.",
    "Неактивный раздел не показывается на сайте.": "Nofaol boʻlim saytda koʻrsatilmaydi.",
    "Дата события.": "Tadbir sanasi.",
    "Неактивное событие не показывается на сайте.": "Nofaol tadbir saytda koʻrsatilmaydi.",
    "Ф.И.О. (ru).": "F.I.Sh. (ru).",
    "Ф.И.О. (uz).": "F.I.Sh. (uz).",
    "Ф.И.О. (en).": "F.I.Sh. (en).",
    "Описание (ru).": "Tavsif (ru).",
    "Описание (uz).": "Tavsif (uz).",
    "Описание (en).": "Tavsif (en).",
    "Телефон в формате +998XXXXXXXXX.": "Telefon +998XXXXXXXXX formatida.",
    "Место в списке: 1 — первый. Остальные сдвигаются, номера идут без пропусков. Не указано — в конец списка.": "Roʻyxatdagi oʻrni: 1 — birinchi. Qolganlari suriladi, raqamlar boʻshliqsiz ketadi. Koʻrsatilmasa — roʻyxat oxiriga.",
    "Неактивная карточка не показывается на сайте.": "Nofaol kartochka saytda koʻrsatilmaydi.",
    "Поля формы (multipart/form-data, фото — полем `photo`).": "Forma maydonlari (multipart/form-data, rasm — `photo` maydonida).",
    "Ф.И.О.": "F.I.Sh.",
    "Описание: должность, биография.": "Tavsif: lavozim, tarjimai hol.",
    "Фото меняется отдельно: `PUT` / `DELETE /{id}/photo`. `null` в `phone_number` или\n`email` очищает поле.": "Rasm alohida oʻzgartiriladi: `PUT` / `DELETE /{id}/photo`. `phone_number` yoki\n`email`dagi `null` maydonni tozalaydi.",
    "Текст, до 50 000 символов.": "Matn, 50 000 belgigacha.",
    "События Фонда для сайта.": "Jamgʻarma tadbirlari sayt uchun.",
    "Ведение событий (права events.*).": "Tadbirlarni yuritish (events.* huquqlari).",
    "Разделы страницы «О нас».": "«Biz haqimizda» sahifasi boʻlimlari.",
    "Ведение разделов страницы «О нас» (права about.*).": "«Biz haqimizda» sahifasi boʻlimlarini yuritish (about.* huquqlari).",
    "Карточки членов Совета Фонда на сайте.": "Sayt uchun Jamgʻarma Kengashi aʼzolari kartochkalari.",
    "Карточки членов Совета: фото, Ф.И.О., описание, контакты, место в списке.": "Kengash aʼzolari kartochkalari: rasm, F.I.Sh., tavsif, kontaktlar, roʻyxatdagi oʻrni.",
    "Карточки руководства Фонда на сайте.": "Sayt uchun Jamgʻarma rahbariyati kartochkalari.",
    "Карточки руководства: фото, Ф.И.О., описание, контакты, место в списке.": "Rahbariyat kartochkalari: rasm, F.I.Sh., tavsif, kontaktlar, roʻyxatdagi oʻrni.",
    "Контакты: сайт": "Kontaktlar: sayt",
    "Контакты: управление (маркетинг)": "Kontaktlar: boshqaruv (marketing)",
    "Контакты организации (телефон, email) для сайта.": "Sayt uchun tashkilot kontaktlari (telefon, email).",
    "Контакты организации на сайте: телефон, email, порядок, показ (права contacts.*).": "Saytdagi tashkilot kontaktlari: telefon, email, tartib, koʻrsatish (contacts.* huquqlari).",
    "Контакты организации (телефон, email) — активные, по порядку": "Tashkilot kontaktlari (telefon, email) — faollari, tartib boʻyicha",
    "Все контакты, включая неактивные": "Barcha kontaktlar, nofaollari bilan",
    "Добавить контакт: телефон и/или email": "Kontakt qoʻshish: telefon va/yoki email",
    "Телефон — +998XXXXXXXXX, email сохраняется в нижнем регистре. Нужно хотя бы одно из двух, иначе 422.": "Telefon — +998XXXXXXXXX, email kichik harflarda saqlanadi. Ikkalasidan kamida bittasi kerak, aks holda 422.",
    "Контакт по ID": "ID boʻyicha kontakt",
    "Изменить телефон, email, порядок или активность контакта": "Kontakt telefoni, emaili, tartibi yoki faolligini oʻzgartirish",
    "Передаются только изменяемые поля; `null` убирает телефон или email. Если не останется ни того, ни другого — 400 `site_contact_empty`.": "Faqat oʻzgaradigan maydonlar yuboriladi; `null` telefon yoki emailni olib tashlaydi. Ikkalasi ham qolmasa — 400 `site_contact_empty`.",
    "Удалить контакт": "Kontaktni oʻchirish",
    "Неактивный контакт не показывается на сайте.": "Nofaol kontakt saytda koʻrsatilmaydi.",
    "Передаются только изменяемые поля. `null` в `phone` или `email` убирает значение,\nно хотя бы одно должно остаться.": "Faqat oʻzgaradigan maydonlar yuboriladi. `phone` yoki `email`dagi `null` qiymatni olib tashlaydi,\nlekin kamida bittasi qolishi kerak.",
    "Без авторизации. Неактивный отзыв — 404.": "Avtorizatsiyasiz. Nofaol fikr — 404.",
    "Без авторизации. Порядок — по `sort_order`, затем по `id`. Фото — по `photo.url`.": "Avtorizatsiyasiz. Tartib — `sort_order`, soʻng `id` boʻyicha. Rasm — `photo.url` orqali.",
    "Все отзывы, включая неактивные": "Barcha fikrlar, nofaollari bilan",
    "Добавить отзыв (multipart/form-data): фото, Ф.И.О., текст": "Fikr qoʻshish (multipart/form-data): rasm, F.I.Sh., matn",
    "Загрузить или заменить фото автора отзыва": "Fikr muallifi rasmini yuklash yoki almashtirish",
    "Изменить отзыв: переводы, порядок, активность": "Fikrni oʻzgartirish: tarjimalar, tartib, faollik",
    "Каримова Нилуфар": "Karimova Nilufar",
    "Неактивный отзыв не показывается на сайте.": "Nofaol fikr saytda koʻrsatilmaydi.",
    "Отзыв для сайта": "Sayt uchun fikr",
    "Отзыв по ID": "ID boʻyicha fikr",
    "Отзывы для сайта (активные), по порядку": "Sayt uchun fikrlar (faollari), tartib boʻyicha",
    "Отзывы: сайт": "Fikrlar: sayt",
    "Отзывы: управление (маркетинг)": "Fikrlar: boshqaruv (marketing)",
    "Отзывы: фото, Ф.И.О. и текст на трёх языках, порядок, показ (права testimonials.*).": "Fikrlar: rasm, F.I.Sh. va uch tildagi matn, tartib, koʻrsatish (testimonials.* huquqlari).",
    "Передаются только изменяемые поля. Фото — `PUT` / `DELETE /{testimonial_id}/photo`.": "Faqat oʻzgaradigan maydonlar yuboriladi. Rasm — `PUT` / `DELETE /{testimonial_id}/photo`.",
    "Подала заявку онлайн и получила кредит на швейный цех за месяц.": "Arizani onlayn topshirdim va bir oyda tikuv sexi uchun kredit oldim.",
    "Положительные отзывы пользователей сайта.": "Sayt foydalanuvchilarining ijobiy fikrlari.",
    "Текст отзыва (en).": "Fikr matni (en).",
    "Текст отзыва (ru).": "Fikr matni (ru).",
    "Текст отзыва (uz).": "Fikr matni (uz).",
    "Текст отзыва, до 10 000 символов.": "Fikr matni, 10 000 belgigacha.",
    "Удалить отзыв вместе с фото": "Fikrni rasmi bilan oʻchirish",
    "Удалить фото автора отзыва": "Fikr muallifi rasmini oʻchirish",
    "Ф.И.О. автора отзыва.": "Fikr muallifining F.I.Sh.",
    "Ф.И.О. и текст отзыва — на трёх языках: `full_name_ru`, `full_name_uz`, `full_name_en`, `description_ru`, `description_uz`, `description_en`. Необязательно: `sort_order`, `is_active`, `photo` (JPEG / PNG / WEBP).": "F.I.Sh. va fikr matni — uch tilda: `full_name_ru`, `full_name_uz`, `full_name_en`, `description_ru`, `description_uz`, `description_en`. Ixtiyoriy: `sort_order`, `is_active`, `photo` (JPEG / PNG / WEBP).",
    "Фото автора отзыва (в том числе неактивного отзыва)": "Fikr muallifi rasmi (nofaol fikr uchun ham)",
    "Фото автора отзыва": "Fikr muallifi rasmi",
    "Аналитик Фонда": "Jamgʻarma tahlilchisi",
    "Отчёты по заявкам": "Arizalar boʻyicha hisobotlar",
    "Повседневные бизнес-процессы Фонда: заявки, Совет, финансирование": "Jamgʻarmaning kundalik jarayonlari: arizalar, Kengash, moliyalashtirish",
    "Просмотр заявок в рамках scope": "Scope doirasidagi arizalarni koʻrish",
    "Просмотр, поиск и фильтрация профилей": "Profillarni koʻrish, qidirish va saralash",
    "Ровно три перевода — `ru`, `uz`, `en`, каждый язык один раз. Описание — на всех трёх языках или ни на одном. При изменении передаются все три.": "Aynan uchta tarjima — `ru`, `uz`, `en`, har bir til bir marta. Tavsif — uchala tilda yoki hech birida. Oʻzgartirishda uchalasi ham yuboriladi.",
    "Реестр проектов и аналитика": "Loyihalar reestri va tahlil",
    "Справочники реестра: регионы, банки, статусы, отрасли, разрезы аналитики": "Reestr maʼlumotnomalari: hududlar, banklar, holatlar, sohalar, tahlil kesimlari",
    "Программы финансирования (ПҚ-60, ПҚ-400, «Кўмак», …) с числом проектов": "Moliyalashtirish dasturlari (PQ-60, PQ-400, «Koʻmak», …) loyihalar soni bilan",
    "ПҚ-60: льготные кредиты через банки": "PQ-60: banklar orqali imtiyozli kreditlar",
    "ЛОЙИҲАЛАР_19_ноябр.xlsx": "LOYIHALAR_19_noyabr.xlsx",
    "Создать программу: код, направление, шаблон импорта, название на ru / uz / en": "Dastur yaratish: kod, yoʻnalish, import shabloni, ru / uz / en tillaridagi nom",
    "Программа по ID": "ID boʻyicha dastur",
    "Изменить программу": "Dasturni oʻzgartirish",
    "Удалить программу без проектов": "Loyihasiz dasturni oʻchirish",
    "Загрузить Excel отдела: проекты программы заменяются данными файла": "Boʻlim Excel faylini yuklash: dastur loyihalari fayl maʼlumotlari bilan almashtiriladi",
    "multipart/form-data: `program_id`, `file` (.xlsx, до 30 МБ). Файл разбирается по шаблону программы (`import_template`): ПҚ-60 — лист «буюртмалар номма ном», ПҚ-400 — «Свод», «Кўмак» — лист со списком «… рухсат берилган», инкубация — «Svod»; лист ищется по заголовкам. Все ранее импортированные проекты программы удаляются, созданные вручную (`source = MANUAL`) остаются. Суммы приводятся к сўм, регионы, туманы и банки — к справочникам; нераспознанные названия возвращаются в ответе.": "multipart/form-data: `program_id`, `file` (.xlsx, 30 MB gacha). Fayl dastur shabloni (`import_template`) boʻyicha oʻqiladi: PQ-60 — «buyurtmalar nomma nom» varagʻi, PQ-400 — «Svod», «Koʻmak» — «… ruxsat berilgan» roʻyxati varagʻi, inkubatsiya — «Svod»; varaq sarlavhalar boʻyicha topiladi. Dasturning avval import qilingan barcha loyihalari oʻchiriladi, qoʻlda yaratilganlari (`source = MANUAL`) qoladi. Summalar soʻmga, hududlar, tumanlar va banklar maʼlumotnomalarga keltiriladi; aniqlanmagan nomlar javobda qaytariladi.",
    "буюртмалар номма ном": "buyurtmalar nomma nom",
    "Проекты реестра: фильтры, поиск, постранично": "Reestr loyihalari: filtrlar, qidiruv, sahifalab",
    "Андижанская область": "Andijon viloyati",
    "Агробанк": "Agrobank",
    "Добавить проект вручную": "Loyihani qoʻlda qoʻshish",
    "Проект по ID": "ID boʻyicha loyiha",
    "Изменить проект": "Loyihani oʻzgartirish",
    "Передаются только изменяемые поля. Проект из импорта тоже можно править, но следующий импорт программы заменит его данными файла.": "Faqat oʻzgaradigan maydonlar yuboriladi. Importdan kelgan loyihani ham tahrirlash mumkin, lekin dasturning keyingi importi uni fayl maʼlumotlari bilan almashtiradi.",
    "Удалить проект": "Loyihani oʻchirish",
    "Итоги: проекты, запрошено, выделено, выдано, возвраты, рабочие места": "Jami: loyihalar, soʻralgan, ajratilgan, berilgan, qaytarilgan, ish oʻrinlari",
    "Те же фильтры, что у списка проектов. Суммы — в сўм.": "Loyihalar roʻyxatidagi filtrlar. Summalar — soʻmda.",
    "Разрез: по программе, региону, туману, банку, отрасли, полу, статусу, году, месяцу": "Kesim: dastur, hudud, tuman, bank, soha, jins, holat, yil, oy boʻyicha",
    "`group_by` — разрез; фильтры — как у списка проектов (например, `region=ANDIJAN&group_by=district` — туманы области). Строки отсортированы по выделенной сумме, год и месяц — по возрастанию. `total` — итог по тем же фильтрам.": "`group_by` — kesim; filtrlar — loyihalar roʻyxatidagidek (masalan, `region=ANDIJAN&group_by=district` — viloyat tumanlari). Qatorlar ajratilgan summa boʻyicha, yil va oy — oʻsish tartibida saralangan. `total` — shu filtrlar boʻyicha jami.",
    "Разрез аналитики.": "Tahlil kesimi.",
    "Хорезмская область": "Xorazm viloyati",
    "Excel (.xlsx) отдела финансирования.": "Moliyalashtirish boʻlimining Excel fayli (.xlsx).",
    "Шаблон Excel, по которому импортируются проекты программы.": "Dastur loyihalari import qilinadigan Excel shabloni.",
    "Шаблон Excel для `POST /registry/import`; `null` — проекты только через API.": "`POST /registry/import` uchun Excel shabloni; `null` — loyihalar faqat API orqali.",
    "Ровно три перевода — `ru`, `uz`, `en`; описание — на всех трёх языках или ни на одном.": "Aynan uchta tarjima — `ru`, `uz`, `en`; tavsif — uchala tilda yoki hech birida.",
    "Направление финансирования (как на аналитическом сайте отдела).": "Moliyalashtirish yoʻnalishi (boʻlimning tahlil saytidagidek).",
    "МЧЖ / ЯТТ или название проекта.": "MChJ / YaTT yoki loyiha nomi.",
    "СТИР (9 цифр) или ПИНФЛ (14 цифр).": "STIR (9 raqam) yoki JShShIR (14 raqam).",
    "Руководитель: Ф.И.Ш., паспорт, дата рождения (как в файле).": "Rahbar: F.I.Sh., pasport, tugʻilgan sana (fayldagidek).",
    "Код региона из `GET /registry/dictionaries`.": "`GET /registry/dictionaries` dagi hudud kodi.",
    "Туман / город, например «Bo'ston tumani».": "Tuman / shahar, masalan «Bo'ston tumani».",
    "Цель использования средств.": "Mablagʻdan foydalanish maqsadi.",
    "Направление: «Тикувчилик», «Савдо»…": "Yoʻnalish: «Tikuvchilik», «Savdo»…",
    "Планируемые рабочие места.": "Rejalashtirilgan ish oʻrinlari.",
    "Стоимость проекта, сўм.": "Loyiha qiymati, soʻm.",
    "Запрошено у Фонда, сўм.": "Jamgʻarmadan soʻralgan, soʻm.",
    "Выделено Фондом, сўм.": "Jamgʻarma ajratgan, soʻm.",
    "Фактически выдано банком, сўм.": "Bank haqiqatda bergan, soʻm.",
    "Обеспечение: страховка, поручительство…": "Taʼminot: sugʻurta, kafillik…",
    "Код банка из `GET /registry/dictionaries`.": "`GET /registry/dictionaries` dagi bank kodi.",
    "Письмо в коммерческий банк.": "Tijorat bankiga xat.",
    "Требование банка: дата и номер.": "Bank talabnomasi: sana va raqam.",
    "Приказ в финансовый отдел.": "Moliya boʻlimiga buyruq.",
    "Дата заявки (буюртманома).": "Buyurtmanoma sanasi.",
    "Протокол Совета: дата и номер.": "Kengash bayonnomasi: sana va raqam.",
    "Инициатор проекта (Ф.И.Ш. или название).": "Loyiha tashabbuskori (F.I.Sh. yoki nomi).",
    "Передаются только изменяемые поля; `null` очищает поле.": "Faqat oʻzgaradigan maydonlar yuboriladi; `null` maydonni tozalaydi.",
    "Профинансированные проекты по программам (ПҚ-60, ПҚ-400, «Кўмак», инкубация…): импорт Excel отдела, CRUD, итоги и разрезы (права registry.*).": "Dasturlar boʻyicha moliyalashtirilgan loyihalar (PQ-60, PQ-400, «Koʻmak», inkubatsiya…): boʻlim Excel importi, CRUD, jami va kesimlar (registry.* huquqlari).",
    "Фильтры списка проектов и аналитики. Дата и год — по дате решения Совета,\nа если её нет — по дате заявки.": "Loyihalar roʻyxati va tahlil filtrlari. Sana va yil — Kengash qarori sanasi boʻyicha,\nu boʻlmasa — ariza sanasi boʻyicha.",
    "Запрошенная сумма проектов, по которым ресурс вернулся.": "Resursi qaytarilgan loyihalarning soʻralgan summasi.",
    "Средняя выделенная сумма на проект, сўм.": "Bir loyihaga oʻrtacha ajratilgan summa, soʻm.",
    "Загружено строк.": "Yuklangan qatorlar.",
    "Удалено проектов прежнего импорта этой программы.": "Ushbu dasturning oldingi importidan oʻchirilgan loyihalar.",
    "Строк без инициатора — пропущены.": "Tashabbuskori yoʻq qatorlar — oʻtkazib yuborildi.",
    "Названия регионов, которые не распознаны.": "Aniqlanmagan hudud nomlari.",
    "Названия банков, которые не распознаны.": "Aniqlanmagan bank nomlari.",
    "Значение разреза (код, id, год…); `null` — не указано.": "Kesim qiymati (kod, id, yil…); `null` — koʻrsatilmagan.",
    "Подпись на ru / uz / en.": "ru / uz / en tillaridagi nom.",
    "Колонки файла без своего поля.": "Alohida maydoni yoʻq fayl ustunlari.",
    "Туман — в любом написании.": "Tuman — istalgan yozilishda.",
    "Код региона.": "Hudud kodi.",
    "Код банка.": "Bank kodi.",
    "Поиск по инициатору, организации, СТИР / ПИНФЛ, телефону.": "Tashabbuskor, tashkilot, STIR / JShShIR, telefon boʻyicha qidiruv.",
    "`NOT_SPECIFIED` — не указано.": "`NOT_SPECIFIED` — koʻrsatilmagan.",
    "Для формы создания/редактирования сотрудника. Админ направления получает права своей роли, которые есть у него самого (`role_id` можно не передавать). Super Admin передаёт `role_id` и получает все права этой роли. Доступно с `users.create` или `users.update` (форма создания и редактирования).": "Xodim yaratish/tahrirlash formasi uchun. Yoʻnalish admini oʻz rolining oʻzida bor huquqlarini oladi (`role_id` ni yubormasa ham boʻladi). Super Admin `role_id` ni yuboradi va shu rolning barcha huquqlarini oladi. `users.create` yoki `users.update` bilan ochiladi (yaratish va tahrirlash formasi).",
    "Лёгкий список без прав и пагинации: все роли, кроме заявителя (её нельзя назначить вручную). Доступно с `roles.read`, `users.create` или `users.update`.": "Huquqlarsiz va sahifalashsiz yengil roʻyxat: ariza beruvchidan tashqari barcha rollar (uni qoʻlda tayinlab boʻlmaydi). `roles.read`, `users.create` yoki `users.update` bilan ochiladi.",
    "Роли для выбора в форме пользователя (id, код, название)": "Foydalanuvchi formasida tanlash uchun rollar (id, kod, nom)",
    "Сотрудник (Super Admin, Фонд, банк, Совет, маркетинг): можно пускать в админ-панель. Заявитель и пользователь без роли — `false`.": "Xodim (Super Admin, Jamgʻarma, bank, Kengash, marketing): admin panelga kiritish mumkin. Ariza beruvchi va rolsiz foydalanuvchi — `false`.",
    "Админ направления: управляет сотрудниками своего направления через `/users`.": "Yoʻnalish admini: `/users` orqali oʻz yoʻnalishi xodimlarini boshqaradi.",
    "Направление сотрудника: `FUND` | `BANK` | `COUNCIL`; у остальных — `null`.": "Xodimning yoʻnalishi: `FUND` | `BANK` | `COUNCIL`; qolganlarida — `null`.",
    "Итоговые права: личные права ∩ права роли; у Super Admin — весь каталог.": "Yakuniy huquqlar: shaxsiy huquqlar ∩ rol huquqlari; Super Admin'da — butun katalog.",
    "Аналитика: сайт": "Tahlil: sayt",
    "Без авторизации. Только активные программы; суммы — в сўм.": "Avtorizatsiyasiz. Faqat faol dasturlar; summalar — soʻmda.",
    "Без авторизации. Только активные программы; суммы — в сўм. `group_by` — разрез, например `region` для карты или `month` для графика; `region=ANDIJAN&group_by=district` — туманы области.": "Avtorizatsiyasiz. Faqat faol dasturlar; summalar — soʻmda. `group_by` — kesim, masalan xarita uchun `region` yoki grafik uchun `month`; `region=ANDIJAN&group_by=district` — viloyat tumanlari.",
    "Без авторизации. Только активные программы; суммы — в сўм. Фильтры — программа, регион, туман, банк, отрасль, пол, год, период.": "Avtorizatsiyasiz. Faqat faol dasturlar; summalar — soʻmda. Filtrlar — dastur, hudud, tuman, bank, soha, jins, yil, davr.",
    "Итоги для сайта: проекты, запрошено, выделено, выдано, возвраты, рабочие места": "Sayt uchun jami: loyihalar, soʻralgan, ajratilgan, berilgan, qaytarilgan, ish oʻrinlari",
    "Итоги и разрезы реестра профинансированных проектов для сайта — без токена.": "Sayt uchun moliyalashtirilgan loyihalar reestrining jami va kesimlari — tokensiz.",
    "Программы финансирования для сайта: название, число проектов, дата обновления": "Sayt uchun moliyalashtirish dasturlari: nomi, loyihalar soni, yangilangan sana",
    "Разрез для сайта: по программе, региону, туману, банку, отрасли, полу, году, месяцу": "Sayt uchun kesim: dastur, hudud, tuman, bank, soha, jins, yil, oy boʻyicha",
    "Справочники для фильтров: регионы, банки, отрасли, статусы, разрезы": "Filtrlar uchun maʼlumotnomalar: hududlar, banklar, sohalar, holatlar, kesimlar",
    "Когда данные программы обновлены (последний импорт).": "Dastur maʼlumotlari qachon yangilangan (oxirgi import).",
    "Фильтры аналитики. Дата и год — по дате решения Совета, а если её нет — по дате заявки.": "Tahlil filtrlari. Sana va yil — Kengash qarori sanasi boʻyicha, u boʻlmasa — ariza sanasi boʻyicha.",
    "Фильтры списка проектов и аналитики (кабинет). Дата и год — по дате решения Совета,\nа если её нет — по дате заявки.": "Loyihalar roʻyxati va tahlil filtrlari (kabinet). Sana va yil — Kengash qarori sanasi boʻyicha,\nu boʻlmasa — ariza sanasi boʻyicha.",
}

# ---------- договоры и акты выполненных работ ----------
ACT_UZ: dict[str, str] = {
    "ACTIVE — по договору можно составлять акты; CLOSED — договор закрыт, новых актов нет.": "ACTIVE — shartnoma boʻyicha dalolatnoma tuzish mumkin; CLOSED — shartnoma yopilgan, yangi dalolatnomalar yoʻq.",
    "CLOSED — новых актов по договору нет.": "CLOSED — shartnoma boʻyicha yangi dalolatnomalar yoʻq.",
    "JPEG или PNG до 5 МБ; `caption` — подпись, `url` — адрес страницы (необязательно).": "JPEG yoki PNG, 5 MB gacha; `caption` — izoh, `url` — sahifa manzili (ixtiyoriy).",
    "JPEG или PNG, до 5 МБ.": "JPEG yoki PNG, 5 MB gacha.",
    "PDF акта: до подписи руководителя — с водяным знаком «QORALAMA»": "Dalolatnoma PDF: rahbar imzolagunga qadar «QORALAMA» suv belgisi bilan",
    "PDF акта; у подписанного — сохранённый итоговый документ": "Dalolatnoma PDF; imzolanganida — saqlangan yakuniy hujjat",
    "`code` — с моста E-IMZO; ПИНФЛ сертификата должен совпасть с ПИНФЛ исполнителя. Фиксируется SHA-256 содержимого акта: строки, файлы приложения и реквизиты договора.": "`code` — E-IMZO koʻprigidan; sertifikat JShShIR ijrochi JShShIR bilan mos kelishi kerak. Dalolatnoma mazmunining SHA-256 qayd etiladi: qatorlar, ilova fayllari va shartnoma rekvizitlari.",
    "`contractors` — активные пользователи с ролью CONTRACTOR и ПИНФЛ; `approvers` — сотрудники с правом act_signing.approve и ПИНФЛ.": "`contractors` — CONTRACTOR roli va JShShIR boʻlgan faol foydalanuvchilar; `approvers` — act_signing.approve huquqi va JShShIR boʻlgan xodimlar.",
    "id всех файлов приложения в новом порядке.": "Ilovadagi barcha fayllar id lari yangi tartibda.",
    "Адрес страницы на скриншоте.": "Skrinshotdagi sahifa manzili.",
    "Акт: строки, приложение, подписи E-IMZO, история и доступные действия": "Dalolatnoma: qatorlar, ilova, E-IMZO imzolari, tarix va mavjud amallar",
    "Акты выполненных работ: проверка по QR": "Bajarilgan ishlar dalolatnomalari: QR orqali tekshirish",
    "Акты выполненных работ: рабочее окно Фонда": "Bajarilgan ishlar dalolatnomalari: Jamgʻarma ish oynasi",
    "Акты исполнителей: вкладки, статус, договор, исполнитель, поиск": "Ijrochilar dalolatnomalari: varaqlar, holat, shartnoma, ijrochi, qidiruv",
    "Аннулировать акт (до подписи руководителя)": "Dalolatnomani bekor qilish (rahbar imzolagunga qadar)",
    "Вводная часть (предмет работ).": "Kirish qismi (ishlar predmeti).",
    "Вернуть акт исполнителю с замечанием": "Dalolatnomani ijrochiga izoh bilan qaytarish",
    "Вкладки рабочего окна Фонда.": "Jamgʻarma ish oynasi varaqlari.",
    "Все строки таблицы по порядку: список заменяется целиком.": "Jadvalning barcha qatorlari tartib bilan: roʻyxat toʻliq almashtiriladi.",
    "Дата акта; по умолчанию — конец периода.": "Dalolatnoma sanasi; sukut boʻyicha — davr oxiri.",
    "Дата договора.": "Shartnoma sanasi.",
    "Добавить скриншот в приложение (multipart/form-data)": "Ilovaga skrinshot qoʻshish (multipart/form-data)",
    "Договор": "Shartnoma",
    "Договоры исполнителей": "Ijrochilar shartnomalari",
    "Договоры: поиск по номеру и исполнителю, фильтр по статусу": "Shartnomalar: raqam va ijrochi boʻyicha qidiruv, holat boʻyicha filtr",
    "Должность руководителя в акте.": "Dalolatnomada rahbar lavozimi.",
    "Изменить договор или закрыть его (status=CLOSED)": "Shartnomani oʻzgartirish yoki yopish (status=CLOSED)",
    "Изменить период, дату, вводную часть или заголовок приложения": "Davr, sana, kirish qismi yoki ilova sarlavhasini oʻzgartirish",
    "Изменить подпись или адрес скриншота": "Skrinshot izohi yoki manzilini oʻzgartirish",
    "Имена в акте (`contractor_name`, `approver_name`) по умолчанию берутся из Ф.И.О.: фамилия и имя («Ahmadjonov Ziyodbek»).": "Dalolatnomadagi ismlar (`contractor_name`, `approver_name`) sukut boʻyicha F.I.Sh. dan olinadi: familiya va ism («Ahmadjonov Ziyodbek»).",
    "Исполнитель: активный пользователь с ролью CONTRACTOR и ПИНФЛ.": "Ijrochi: CONTRACTOR roli va JShShIR boʻlgan faol foydalanuvchi.",
    "Как исполнитель назван в акте («Ahmadjonov Ziyodbek»); по умолчанию — из Ф.И.О.": "Dalolatnomada ijrochi qanday nomlanadi («Ahmadjonov Ziyodbek»); sukut boʻyicha — F.I.Sh. dan.",
    "Как руководитель назван в акте («Quldoshov Mirzobek»); по умолчанию — из Ф.И.О.": "Dalolatnomada rahbar qanday nomlanadi («Quldoshov Mirzobek»); sukut boʻyicha — F.I.Sh. dan.",
    "Кого можно выбрать в договоре: исполнители и подписывающие руководители": "Shartnomada kimni tanlash mumkin: ijrochilar va imzolovchi rahbarlar",
    "Конец периода работ (включительно).": "Ishlar davri oxiri (shu kun ham).",
    "Конец срока договора (включительно).": "Shartnoma muddati oxiri (shu kun ham).",
    "Мои акты выполненных работ": "Mening bajarilgan ishlar dalolatnomalarim",
    "Мои акты: по статусу и договору, новые периоды сверху": "Mening dalolatnomalarim: holat va shartnoma boʻyicha, yangi davrlar yuqorida",
    "Мои акты: счётчики по статусам": "Mening dalolatnomalarim: holatlar boʻyicha hisoblagichlar",
    "Мои договоры": "Mening shartnomalarim",
    "Мой акт: строки, приложение, подписи, история и доступные действия": "Mening dalolatnomam: qatorlar, ilova, imzolar, tarix va mavjud amallar",
    "Начало периода работ.": "Ishlar davri boshi.",
    "Начало срока договора.": "Shartnoma muddati boshi.",
    "Новый акт по своему договору (черновик)": "Oʻz shartnomasi boʻyicha yangi dalolatnoma (qoralama)",
    "Номер договора (уникален).": "Shartnoma raqami (takrorlanmas).",
    "Номер, дата, исполнитель, сроки и руководитель меняются, пока по договору нет\nподписанных актов; статус и сумма — всегда.": "Raqam, sana, ijrochi, muddatlar va rahbar shartnoma boʻyicha\nimzolangan dalolatnomalar boʻlmaguncha oʻzgaradi; holat va summa — har doim.",
    "Одноразовый код моста E-IMZO (живёт 60 секунд).": "E-IMZO koʻprigining bir martalik kodi (60 soniya amal qiladi).",
    "Отозвать отправленный акт, пока Фонд его не принял": "Yuborilgan dalolatnomani Jamgʻarma qabul qilguncha qaytarib olish",
    "Период — внутри срока договора и без пересечения с другими актами договора (409). Вводная часть берётся из предмета договора. `copy_from_id` — скопировать строки из прошлого акта.": "Davr — shartnoma muddati ichida va shartnomaning boshqa dalolatnomalari bilan kesishmasdan (409). Kirish qismi shartnoma predmetidan olinadi. `copy_from_id` — oldingi dalolatnomadan qatorlarni nusxalash.",
    "Подписать акт ключом E-IMZO и отправить в Фонд": "Dalolatnomani E-IMZO kaliti bilan imzolash va Jamgʻarmaga yuborish",
    "Подписать принятый акт ключом E-IMZO (руководитель по договору)": "Qabul qilingan dalolatnomani E-IMZO kaliti bilan imzolash (shartnoma boʻyicha rahbar)",
    "Подписывает только руководитель, указанный в договоре; ПИНФЛ сертификата должен совпасть с его ПИНФЛ. Подпись связана с подписью исполнителя. Итоговый PDF формируется один раз и больше не меняется.": "Faqat shartnomada koʻrsatilgan rahbar imzolaydi; sertifikat JShShIR uning JShShIR bilan mos kelishi kerak. Imzo ijrochi imzosi bilan bogʻlangan. Yakuniy PDF bir marta shakllantiriladi va boshqa oʻzgarmaydi.",
    "Подпись исполнителя снимается, акт снова становится черновиком.": "Ijrochi imzosi olib tashlanadi, dalolatnoma yana qoralamaga aylanadi.",
    "Подпись под скриншотом.": "Skrinshot ostidagi izoh.",
    "Пока по договору есть отправленные или подписанные акты, номер, дата, исполнитель и имена сторон не меняются (409 `contract_in_use`): они вошли в подписанное содержимое.": "Shartnoma boʻyicha yuborilgan yoki imzolangan dalolatnomalar bor ekan, raqam, sana, ijrochi va tomonlar nomi oʻzgarmaydi (409 `contract_in_use`): ular imzolangan mazmunga kirgan.",
    "Порядок файлов приложения": "Ilova fayllari tartibi",
    "Предмет договора: вводная часть акта («… bo‘yicha quyidagi xizmatlarni bajardi»).": "Shartnoma predmeti: dalolatnomaning kirish qismi («… bo‘yicha quyidagi xizmatlarni bajardi»).",
    "Примечание (колонка «Izoh»).": "Izoh («Izoh» ustuni).",
    "Принять акт после проверки: он уходит на подпись руководителю": "Tekshiruvdan soʻng dalolatnomani qabul qilish: u rahbar imzosiga yuboriladi",
    "Проверка акта по QR: стороны, подписи и неизменность содержимого": "Dalolatnomani QR orqali tekshirish: tomonlar, imzolar va mazmun oʻzgarmaganligi",
    "Проверяющий — из SUBMITTED или ACCEPTED; руководитель — из ACCEPTED по своему договору. Подписи снимаются: исправленный акт исполнитель подписывает заново.": "Tekshiruvchi — SUBMITTED yoki ACCEPTED dan; rahbar — oʻz shartnomasi boʻyicha ACCEPTED dan. Imzolar olib tashlanadi: tuzatilgan dalolatnomani ijrochi qaytadan imzolaydi.",
    "Публичная ручка без авторизации. `validity`: `VALID` — подписан руководителем и не менялся, `NOT_SIGNED` — ещё не подписан, `CANCELLED` — аннулирован, `MODIFIED` — содержимое не совпадает с подписанным. Неизвестный `public_id` или черновик — 404.": "Avtorizatsiyasiz ochiq endpoint. `validity`: `VALID` — rahbar imzolagan va oʻzgarmagan, `NOT_SIGNED` — hali imzolanmagan, `CANCELLED` — bekor qilingan, `MODIFIED` — mazmun imzolangan nusxaga mos emas. Nomaʼlum `public_id` yoki qoralama — 404.",
    "Роль в проекте (PM, Frontend…).": "Loyihadagi roli (PM, Frontend…).",
    "Руководитель, который подписывает акты: право act_signing.approve и ПИНФЛ.": "Dalolatnomalarni imzolaydigan rahbar: act_signing.approve huquqi va JShShIR.",
    "Свой акт по тому же договору: скопировать вводную часть, строки и заголовок приложения (без файлов).": "Shu shartnoma boʻyicha oʻz dalolatnomasi: kirish qismi, qatorlar va ilova sarlavhasini nusxalash (fayllarsiz).",
    "Свой активный договор.": "Oʻz faol shartnomasi.",
    "Содержание выполненной работы.": "Bajarilgan ishning mazmuni.",
    "Создать договор с исполнителем": "Ijrochi bilan shartnoma yaratish",
    "Срок выполнения («3-noyabr – 13-noyabr»).": "Bajarilgan muddat («3-noyabr – 13-noyabr»).",
    "Статус акта выполненных работ.\n\nDRAFT — черновик исполнителя; SUBMITTED — исполнитель подписал E-IMZO и отправил\nна проверку; ACCEPTED — Фонд проверил, ждёт подписи руководителя; SIGNED —\nподписан руководителем (итоговый, неизменяемый); RETURNED — возвращён исполнителю\nс замечанием (подписи сняты, можно править); CANCELLED — аннулирован Фондом.": "Bajarilgan ishlar dalolatnomasi holati.\n\nDRAFT — ijrochi qoralamasi; SUBMITTED — ijrochi E-IMZO bilan imzolab\ntekshiruvga yuborgan; ACCEPTED — Jamgʻarma tekshirgan, rahbar imzosi kutilmoqda; SIGNED —\nrahbar imzolagan (yakuniy, oʻzgarmas); RETURNED — ijrochiga izoh bilan\nqaytarilgan (imzolar olingan, tahrirlash mumkin); CANCELLED — Jamgʻarma bekor qilgan.",
    "Строки таблицы выполненных работ: список заменяется целиком": "Bajarilgan ishlar jadvali qatorlari: roʻyxat toʻliq almashtiriladi",
    "Сумма договора, сўм.": "Shartnoma summasi, soʻm.",
    "Счётчики по статусам и акты, ждущие моей подписи": "Holatlar boʻyicha hisoblagichlar va mening imzoimni kutayotgan dalolatnomalar",
    "Удалить договор без актов": "Dalolatnomasi yoʻq shartnomani oʻchirish",
    "Удалить скриншот из приложения": "Ilovadan skrinshotni oʻchirish",
    "Удалить черновик (не отправлявшийся)": "Qoralamani oʻchirish (yuborilmagan)",
    "Файл скриншота": "Skrinshot fayli",
    "Файл скриншота из приложения": "Ilovadagi skrinshot fayli",
    "Чего не хватает для отправки": "Yuborish uchun nima yetishmaydi",
    "Черновики исполнителей не показываются. Руководитель без права act_review.read видит только акты по договорам, где он подписывает (`mine=true`).": "Ijrochilar qoralamalari koʻrsatilmaydi. act_review.read huquqi boʻlmagan rahbar faqat oʻzi imzolaydigan shartnomalar dalolatnomalarini koʻradi (`mine=true`).",
    "Что исправить: увидит исполнитель.": "Nimani tuzatish kerak: ijrochi koʻradi.",
    "Пароль пользователя вместо ключа E-IMZO — только в режиме `PASSWORD_ONLY_MODE`.": "E-IMZO kaliti oʻrniga foydalanuvchi paroli — faqat `PASSWORD_ONLY_MODE` rejimida.",
    # договор из .docx, онбординг исполнителя, задачи приложения
    'Разобрать готовый договор (.docx): поля исполнителя и договора для проверки': 'Tayyor shartnomani (.docx) tahlil qilish: tekshirish uchun ijrochi va shartnoma maydonlari',
    'Файл, заполненный по шаблону договора ГПД Фонда. Ничего не сохраняет: возвращает найденные поля, `missing` — чего в файле нет, и есть ли уже учётка или карточка в кадрах с этим ПИНФЛ.': 'Jamgʻarmaning FHSH shartnomasi shabloni boʻyicha toʻldirilgan fayl. Hech narsa saqlanmaydi: topilgan maydonlar, `missing` — faylda nima yoʻqligi va shu JShShIR bilan hisob yoki kadrlar kartochkasi allaqachon bormi, qaytariladi.',
    'Новый исполнитель с договором: учётка, карточка ФХШ с паспортом и договор': 'Shartnomali yangi ijrochi: hisob, pasportli FHSH kartochkasi va shartnoma',
    'Учётка (роль CONTRACTOR, вход через YIA Portal по ПИНФЛ) и карточка в кадрах с тем же ПИНФЛ переиспользуются. Задачи (`tasks`) — таблица приложения к договору.': 'Hisob (CONTRACTOR roli, YIA Portal orqali JShShIR boʻyicha kirish) va shu JShShIR bilan kadrlardagi kartochka qayta ishlatiladi. Vazifalar (`tasks`) — shartnoma ilovasining jadvali.',
    'Договор в .docx по шаблону Фонда': 'Jamgʻarma shabloni boʻyicha .docx shartnoma',
    'Паспортные данные берутся из карточки исполнителя в кадрах (просмотр пишется в журнал).': 'Pasport maʼlumotlari kadrlardagi ijrochi kartochkasidan olinadi (koʻrish jurnalga yoziladi).',
    'Приложение к договору.': 'Shartnoma ilovasi.',
    'Ф.И.О. полностью, как в договоре: «Ahmadjonov Ziyodbek Murodjon o‘g‘li».': 'Toʻliq F.I.Sh., shartnomadagidek: «Ahmadjonov Ziyodbek Murodjon o‘g‘li».',
    'Серия и номер: «AE6740878».': 'Seriya va raqam: «AE6740878».',
    'Кем выдан: «Asaka tuman IIB».': 'Kim tomonidan berilgan: «Asaka tuman IIB».',
    'Предмет (п. 1.1) без слова «vazifasini».': 'Predmet (1.1-band) «vazifasini» soʻzisiz.',
    'Исполнитель (учётка с ролью CONTRACTOR, карточка ФХШ в кадрах с паспортом) и договор\nс ним — одним запросом. Учётка и карточка с тем же ПИНФЛ переиспользуются.': 'Ijrochi (CONTRACTOR rolidagi hisob, kadrlardagi pasportli FHSH kartochkasi) va u bilan shartnoma —\nbitta soʻrovda. Shu JShShIR bilan hisob va kartochka qayta ishlatiladi.',
    'Строка приложения к договору: задача исполнителя и срок её выполнения.': 'Shartnoma ilovasi qatori: ijrochi vazifasi va uni bajarish muddati.',
    'Маълумоти одной строкой → запись объективки.': 'Maʼlumoti bitta qatorda → obyektivka yozuvi.',
}

HR_UZ: dict[str, str] = {
    "XLSX — первый лист с шапкой, DOCX — первая таблица с шапкой. Шапка: столбец Ф.И.О. и ещё хотя бы один узнаваемый (ПИНФЛ, телефон, отдел, должность, дата приёма…), на узбекском, русском или английском. Сотрудник ищется по ПИНФЛ: `action` = create / update / skip.": "XLSX — sarlavhali birinchi varaq, DOCX — sarlavhali birinchi jadval. Sarlavha: F.I.Sh. ustuni va yana kamida bitta taniladigan ustun (JShShIR, telefon, boʻlim, lavozim, ishga kirgan sana…), oʻzbek, rus yoki ingliz tilida. Xodim JShShIR boʻyicha qidiriladi: `action` = create / update / skip.",
    "Импорт сотрудников: загрузить выбранные строки": "Xodimlarni import qilish: tanlangan qatorlarni yuklash",
    "Импорт сотрудников: разбор файла Excel / Word без сохранения": "Xodimlarni import qilish: Excel / Word faylini saqlamasdan tahlil qilish",
    "Название должности.": "Lavozim nomi.",
    "Название отдела.": "Boʻlim nomi.",
    "Номер строки в файле (для сообщений).": "Fayldagi qator raqami (xabarlar uchun).",
    "Обновлять сотрудников, найденных по ПИНФЛ (пустые ячейки не стирают данные).": "JShShIR boʻyicha topilgan xodimlarni yangilash (boʻsh kataklar maʼlumotni oʻchirmaydi).",
    "Создавать отделы и должности, которых нет в справочнике.": "Maʼlumotnomada yoʻq boʻlim va lavozimlarni yaratish.",
    "Строка импорта после разбора файла: значения уже приведены к типам, ссылки — по названию.": "Fayl tahlilidan keyingi import qatori: qiymatlar turlarga keltirilgan, havolalar — nomi boʻyicha.",
    "Строки из предпросмотра (можно исправить и убрать лишние). Загружаются одной транзакцией; строки с ошибками пропускаются и возвращаются в `skipped`. При обновлении пустые ячейки не стирают данные сотрудника.": "Oldindan koʻrishdagi qatorlar (tuzatish va keraksizlarini olib tashlash mumkin). Bitta tranzaksiyada yuklanadi; xatoli qatorlar oʻtkazib yuboriladi va `skipped` da qaytariladi. Yangilashda boʻsh kataklar xodim maʼlumotlarini oʻchirmaydi.",
    "Тип для строк без столбца «тип».": "«Turi» ustuni boʻlmagan qatorlar uchun tur.",
    "create — новый сотрудник, update — найден по ПИНФЛ, skip — ошибки.": "create — yangi xodim, update — JShShIR boʻyicha topilgan, skip — xatolar.",
    "xlsx или docx.": "xlsx yoki docx.",
    "Лист Excel / таблица Word, откуда взяты строки.": "Qatorlar olingan Excel varagʻi / Word jadvali.",
    "Поле → заголовок столбца в файле.": "Maydon → fayldagi ustun sarlavhasi.",
    "Столбцы, которые не удалось сопоставить.": "Moslab boʻlmagan ustunlar.",
    "Отделы, которых ещё нет в справочнике.": "Maʼlumotnomada hali yoʻq boʻlimlar.",
    "Должности, которых ещё нет в справочнике.": "Maʼlumotnomada hali yoʻq lavozimlar.",
    "[{row, errors}] — строки, которые не загружены.": "[{row, errors}] — yuklanmagan qatorlar.",
    "Кадры (HR)": "Kadrlar (HR)",
    "Отделы, должности, сотрудники (штат и ГПД), портфолио, паспорт (шифрование, журнал просмотров), файлы сотрудников (права hr_*).": "Boʻlimlar, lavozimlar, xodimlar (shtat va FHSH), portfolio, pasport (shifrlash, koʻrishlar jurnali), xodim fayllari (hr_* huquqlari).",
    "Отделы (с числом работающих сотрудников)": "Boʻlimlar (ishlayotgan xodimlar soni bilan)",
    "Создать отдел": "Boʻlim yaratish",
    "Изменить отдел": "Boʻlimni oʻzgartirish",
    "Удалить отдел без сотрудников, должностей и подотделов": "Xodimlari, lavozimlari va quyi boʻlimlari yoʻq boʻlimni oʻchirish",
    "Должности": "Lavozimlar",
    "Создать должность": "Lavozim yaratish",
    "Изменить должность": "Lavozimni oʻzgartirish",
    "Удалить должность, не назначенную сотрудникам": "Xodimlarga tayinlanmagan lavozimni oʻchirish",
    "Сотрудники: штат (STAFF) и специалисты ГПД (FHSH)": "Xodimlar: shtat (STAFF) va FHSH mutaxassislari (FHSH)",
    "Поиск `q` — по Ф.И.О., ПИНФЛ, телефону, email.": "`q` qidiruvi — F.I.Sh., JSHSHIR, telefon, email boʻyicha.",
    "Добавить сотрудника": "Xodim qoʻshish",
    "Карточка сотрудника": "Xodim kartochkasi",
    "Изменить карточку, объективку или обязанности": "Kartochka, obyektivka yoki vazifalarni oʻzgartirish",
    "Списки (`education`, `experience`, `languages`, `duties`) заменяются целиком.": "Roʻyxatlar (`education`, `experience`, `languages`, `duties`) toʻliq almashtiriladi.",
    "Удалить сотрудника вместе с файлами": "Xodimni fayllari bilan birga oʻchirish",
    "Уволенного сотрудника лучше не удалять, а перевести в `status=DISMISSED`.": "Ishdan boʻshagan xodimni oʻchirmasdan, `status=DISMISSED` holatiga oʻtkazgan maʼqul.",
    "Портфолио: карточка, объективка, обязанности, паспорт (маска), файлы": "Portfolio: kartochka, obyektivka, vazifalar, pasport (niqoblangan), fayllar",
    "`passport` — только с правом `hr_pii.read` (серия и номер замаскированы); `files` — только с правом `hr_files.read`.": "`passport` — faqat `hr_pii.read` huquqi bilan (seriya va raqam niqoblangan); `files` — faqat `hr_files.read` huquqi bilan.",
    "Журнал: кто смотрел паспорт, скачивал файлы, менял карточку": "Jurnal: kim pasportni koʻrgan, fayllarni yuklab olgan, kartochkani oʻzgartirgan",
    "Паспорт полностью (просмотр пишется в журнал)": "Pasport toʻliq (koʻrish jurnalga yoziladi)",
    "Ввести или заменить паспорт (хранится в зашифрованном виде)": "Pasportni kiritish yoki almashtirish (shifrlangan holda saqlanadi)",
    "Фото сотрудника (JPEG / PNG)": "Xodim rasmi (JPEG / PNG)",
    "Фото сотрудника (файл)": "Xodim rasmi (fayl)",
    "Файлы сотрудника: дипломы, сертификаты, сканы": "Xodim fayllari: diplomlar, sertifikatlar, skanlar",
    "Загрузить файл сотрудника": "Xodim faylini yuklash",
    "PDF, DOCX, XLSX, JPEG, PNG до `HR_FILE_MAX_SIZE_MB`. Проверяется содержимое; документы с макросами и архивы-бомбы отклоняются. Файл хранится в закрытом каталоге.": "PDF, DOCX, XLSX, JPEG, PNG, `HR_FILE_MAX_SIZE_MB` gacha. Mazmuni tekshiriladi; makrosli hujjatlar va arxiv-bombalar rad etiladi. Fayl yopiq katalogda saqlanadi.",
    "Скачать файл сотрудника (пишется в журнал)": "Xodim faylini yuklab olish (jurnalga yoziladi)",
    "Удалить файл сотрудника": "Xodim faylini oʻchirish",
    "JPEG или PNG.": "JPEG yoki PNG.",
    "Вышестоящий отдел.": "Yuqori turuvchi boʻlim.",
    "Руководитель отдела.": "Boʻlim rahbari.",
    "Договор ГПД из модуля актов.": "Dalolatnomalar modulidagi FHSH shartnomasi.",
    "Учётная запись для входа на staff.yoshlarfondi.uz.": "staff.yoshlarfondi.uz ga kirish uchun hisob.",
    "STAFF — штат, FHSH — специалист по договору ГПД.": "STAFF — shtat, FHSH — fuqarolik-huquqiy shartnoma boʻyicha mutaxassis.",
    "Штатный сотрудник или специалист по гражданско-правовому договору (FHSH / ГПД).": "Shtat xodimi yoki fuqarolik-huquqiy shartnoma (FHSH) boʻyicha mutaxassis.",
    "Пусто — по н.в.": "Boʻsh — hozirgacha.",
    "null — нет права hr_pii.read.": "null — hr_pii.read huquqi yoʻq.",
    "null — нет права hr_files.read.": "null — hr_files.read huquqi yoʻq.",
    "В портфолио — только маска; полностью — отдельным запросом (пишется в журнал).": "Portfolioda — faqat niqob; toʻliq — alohida soʻrov bilan (jurnalga yoziladi).",
}

MONITORING_UZ: dict[str, str] = {
    "Мониторинг «Кўмак»": "«Koʻmak» monitoringi",
    "Портфель, оплаты, просрочка, статусы мониторинга и заёмщики проекта «Кўмак» из Google Sheets (право monitoring.read).": "«Koʻmak» loyihasi boʻyicha portfel, toʻlovlar, qarzdorlik, monitoring holatlari va qarz oluvchilar — Google Sheets dan (monitoring.read huquqi).",
    "Итоги «Кўмак»: портфель, оплаты, просрочка, статусы мониторинга, риски, регионы": "«Koʻmak» jamlanmasi: portfel, toʻlovlar, qarzdorlik, monitoring holatlari, risklar, hududlar",
    "Цифры из Google Sheets; таблица перечитывается не чаще раза в MONITORING_CACHE_SECONDS. Фильтр по вилояту добавляет разрез по туманам. `source.stale=true` — Google не ответил, показаны прошлые данные.": "Raqamlar Google Sheets dan; jadval MONITORING_CACHE_SECONDS da bir martadan koʻp oʻqilmaydi. Viloyat boʻyicha filtr tumanlar kesimini qoʻshadi. `source.stale=true` — Google javob bermadi, oldingi maʼlumotlar koʻrsatilgan.",
    "Перечитать таблицу Google Sheets сейчас и вернуть итоги": "Google Sheets jadvalini hozir qayta oʻqish va jamlanmani qaytarish",
    "Не дожидаясь срока кэша. Если Google не ответил — 503, прошлые данные остаются.": "Kesh muddatini kutmasdan. Google javob bermasa — 503, oldingi maʼlumotlar saqlanadi.",
    "Заёмщики «Кўмак»: поиск, фильтры по региону, статусу, риску, просрочке": "«Koʻmak» qarz oluvchilari: qidiruv, hudud, holat, risk va qarzdorlik boʻyicha filtrlar",
    "По умолчанию — по убыванию задолженности. `per_page` — до 100 (по умолчанию 20).": "Odatiy holatda — qarzdorlik kamayishi boʻyicha. `per_page` — 100 gacha (odatiy 20).",
    "Карточка заёмщика «Кўмак»: договор, график, просрочка и платежи": "«Koʻmak» qarz oluvchisi kartochkasi: shartnoma, jadval, qarzdorlik va toʻlovlar",
    "`number` — номер строки «№» из таблицы (например, 100001).": "`number` — jadvaldagi «№» qator raqami (masalan, 100001).",
    "Вывод мониторинга (колонка Xulosa).": "Monitoring xulosasi (Xulosa ustuni).",
}

YANGI_AVLOD_UZ: dict[str, str] = {
    "Без авторизации. Анкета: имя и фамилия, дата рождения (14–100 лет), пол, телефон +998XXXXXXXXX, регион, название бизнеса (необязательно), роль, направление, описание продукции или услуг (10–2000 символов), форма бизнеса. Для OTHER нужен свой вариант в `*_other`. Повтор с того же телефона в течение суток обновляет необработанную заявку. Поле `website` должно быть пустым. Пока на сайте старая форма, принимаются и `about_self` + `about_business` без полей анкеты.": "Avtorizatsiyasiz. Anketa: ism va familiya, tugʻilgan sana (14–100 yosh), jinsi, telefon +998XXXXXXXXX, hudud, biznes nomi (ixtiyoriy), maqom, faoliyat yoʻnalishi, mahsulot yoki xizmat tavsifi (10–2000 belgi), biznes shakli. OTHER tanlansa, `*_other` da oʻz variantini yozish kerak. Shu telefondan bir sutka ichida qayta yuborilsa, koʻrib chiqilmagan ariza yangilanadi. `website` maydoni boʻsh boʻlishi kerak. Saytda eski shakl turgan vaqtda anketa maydonlarisiz `about_self` + `about_business` ham qabul qilinadi.",
    "Фильтры по статусу и региону; поиск по имени, названию бизнеса или цифрам телефона. По умолчанию 20 на странице.": "Holat va hudud boʻyicha filtrlar; ism, biznes nomi yoki telefon raqamlari boʻyicha qidiruv. Odatiy holatda sahifada 20 ta.",
    "Форма бизнеса: ООО (MChJ), ИП (YaTT), самозанятый, другое.": "Biznes shakli: MChJ, YaTT, oʻzini oʻzi band qilgan, boshqa.",
    "Роль в бизнесе: основатель, наёмный руководитель, инвестор, автор идеи, другое.": "Biznesdagi maqom: asoschi, yollanma rahbar, investor, gʻoya egasi, boshqa.",
    "Имя и фамилия.": "Ism va familiya.",
    "Дата рождения: возраст от 14 до 100 лет.": "Tugʻilgan sana: yoshi 14 dan 100 gacha.",
    "Регион (14 вариантов).": "Hudud (14 ta variant).",
    "Название бизнеса или бренда; можно не указывать.": "Biznes yoki brend nomi; koʻrsatmasa ham boʻladi.",
    "Роль в бизнесе.": "Biznesdagi maqom.",
    "Своя роль, когда `business_role` = OTHER.": "`business_role` = OTHER boʻlsa, oʻz maqomi.",
    "Направление деятельности: 2–200 символов.": "Faoliyat yoʻnalishi: 2–200 belgi.",
    "Продукция или услуги подробно: 10–2000 символов.": "Mahsulot yoki xizmatlar batafsil: 10–2000 belgi.",
    "Форма бизнеса.": "Biznes shakli.",
    "Своя форма, когда `business_form` = OTHER.": "`business_form` = OTHER boʻlsa, oʻz shakli.",
    "Старая форма: о себе.": "Eski shakl: oʻzi haqida.",
    "Старая форма: о бизнесе.": "Eski shakl: biznesi haqida.",
    "Анкета «Bizga qo'shiling». Пока на сайте может оставаться старая форма, принимается\nи она: `about_self` + `about_business` вместо полей анкеты.": "«Bizga qoʻshiling» anketasi. Saytda eski shakl qolgan vaqtda u ham qabul qilinadi: anketa maydonlari oʻrniga `about_self` + `about_business`.",
    "14 регионов: Ташкент (город и область), 12 областей и Каракалпакстан.": "14 ta hudud: Toshkent (shahar va viloyat), 12 ta viloyat va Qoraqalpogʻiston.",
    "«Yangi avlod tadbirkorlari»: сайт": "«Yangi avlod tadbirkorlari»: sayt",
    "«Yangi avlod tadbirkorlari»: заявки (маркетинг)": "«Yangi avlod tadbirkorlari»: arizalar (marketing)",
    "Отправить заявку «Bizga qo'shiling»": "«Bizga qoʻshiling» arizasini yuborish",
    "Без авторизации. Ф.И.О., телефон +998XXXXXXXXX, о себе и о бизнесе (10–2000 символов). Повторная отправка с того же телефона в течение суток обновляет необработанную заявку, а не создаёт новую. Поле `website` должно быть пустым.": "Avtorizatsiyasiz. F.I.Sh., telefon +998XXXXXXXXX, oʻzi va biznesi haqida (10–2000 belgi). Shu telefondan bir sutka ichida qayta yuborilsa, yangi ariza yaratilmaydi — koʻrib chiqilmagan ariza yangilanadi. `website` maydoni boʻsh boʻlishi kerak.",
    "Заявки «Yangi avlod»: сначала новые по дате": "«Yangi avlod» arizalari: avval sanasi boʻyicha yangilari",
    "Фильтр по статусу; поиск по Ф.И.О. или цифрам телефона. По умолчанию 20 на странице.": "Holat boʻyicha filtr; F.I.Sh. yoki telefon raqamlari boʻyicha qidiruv. Odatiy holatda sahifada 20 ta.",
    "Число заявок «Yangi avlod» по статусам": "«Yangi avlod» arizalari soni holatlar boʻyicha",
    "Заявка «Yangi avlod» по ID": "«Yangi avlod» arizasi ID boʻyicha",
    "Изменить статус или заметку заявки «Yangi avlod»": "«Yangi avlod» arizasining holati yoki izohini oʻzgartirish",
    "Передаются только изменяемые поля; `null` или пустая строка в `note` очищает заметку.": "Faqat oʻzgaradigan maydonlar yuboriladi; `note` da `null` yoki boʻsh satr izohni tozalaydi.",
    "Удалить заявку «Yangi avlod»": "«Yangi avlod» arizasini oʻchirish",
    "О себе: 10–2000 символов.": "Oʻzi haqida: 10–2000 belgi.",
    "О бизнесе или идее: 10–2000 символов.": "Biznesi yoki gʻoyasi haqida: 10–2000 belgi.",
    "Язык сайта: uz / ru / en.": "Sayt tili: uz / ru / en.",
    "Служебное поле, оставьте пустым.": "Xizmat maydoni, boʻsh qoldiring.",
    "Статус заявки «Yangi avlod tadbirkorlari» в работе маркетинга.": "Marketing ishidagi «Yangi avlod tadbirkorlari» arizasining holati.",
    "Передаются только изменяемые поля; `null` в `note` очищает заметку.": "Faqat oʻzgaradigan maydonlar yuboriladi; `note` da `null` izohni tozalaydi.",
}

VACANCY_UZ: dict[str, str] = {
    "Вакансии: сайт": "Boʻsh ish oʻrinlari: sayt",
    "Вакансии: управление": "Boʻsh ish oʻrinlari: boshqaruv",
    "Активные вакансии (5 дней) и архив для сайта.": "Sayt uchun faol eʼlonlar (5 kun) va arxiv.",
    "Вакансии Фонда: черновик, отложенная, на сайте 5 дней, архив (права vacancies.*).": "Jamgʻarma boʻsh ish oʻrinlari: qoralama, rejalashtirilgan, saytda 5 kun, arxiv (vacancies.* huquqlari).",
    "Вакансии на сайте: активные или архив": "Saytdagi boʻsh ish oʻrinlari: faol yoki arxiv",
    "Без авторизации. Вакансия активна 5 дней после публикации, затем уходит в архив (`archived=true`). Активные — новые сверху, архив — по дате окончания.": "Avtorizatsiyasiz. Eʼlon chop etilgandan keyin 5 kun faol boʻladi, soʻng arxivga oʻtadi (`archived=true`). Faollari — yangilari yuqorida, arxiv — tugash sanasi boʻyicha.",
    "Главный специалист (финансы)": "Bosh mutaxassis (moliya)",
    "Обязанности:\n- финансовая отчётность\n\nТребования:\n- высшее образование": "Vazifalar:\n- moliyaviy hisobotlar\n\nTalablar:\n- oliy maʼlumot",
    "Вакансия для сайта (активная или архивная)": "Sayt uchun eʼlon (faol yoki arxivdagi)",
    "Без авторизации. Черновик и ещё не опубликованная — 404.": "Avtorizatsiyasiz. Qoralama va hali chop etilmagan eʼlon — 404.",
    "Все вакансии: черновики, отложенные, на сайте и архив": "Barcha eʼlonlar: qoralamalar, rejalashtirilganlar, saytdagilar va arxiv",
    "Фильтры: `state`, `search` (по названию).": "Filtrlar: `state`, `search` (nomi boʻyicha).",
    "Создать вакансию: сейчас на 5 дней, в выбранное время или черновик": "Eʼlon yaratish: hozir 5 kunga, tanlangan vaqtda yoki qoralama",
    "Вакансия по ID": "Eʼlon ID boʻyicha",
    "Изменить вакансию, опубликовать снова, снять или отправить в архив": "Eʼlonni oʻzgartirish, qayta chop etish, olib tashlash yoki arxivga oʻtkazish",
    "`status=ACTIVE` — опубликовать сейчас на 5 дней (у вакансии, которая уже на сайте, срок не меняется; архивная публикуется снова); `SCHEDULED` + `publish_at` — отложить; `DRAFT` — снять в черновик; `ARCHIVED` — сразу в архив.": "`status=ACTIVE` — hozir 5 kunga chop etish (saytdagi eʼlonning muddati oʻzgarmaydi; arxivdagisi qayta chop etiladi); `SCHEDULED` + `publish_at` — kechiktirish; `DRAFT` — qoralamaga olish; `ARCHIVED` — darhol arxivga.",
    "Удалить вакансию": "Eʼlonni oʻchirish",
    "Чтобы убрать с сайта, но сохранить в архиве, передайте `status=ARCHIVED`.": "Saytdan olib, arxivda saqlash uchun `status=ARCHIVED` yuboring.",
    "Отдел / подразделение.": "Boʻlim / boʻlinma.",
    "Место работы.": "Ish joyi.",
    "Тип занятости.": "Bandlik turi.",
    "Зарплата свободным текстом («Kelishiladi», «8–10 mln soʻm»).": "Ish haqi erkin matnda («Kelishiladi», «8–10 mln soʻm»).",
    "Телефон для связи.": "Aloqa telefoni.",
    "Email для резюме.": "Rezyume uchun email.",
    "Ссылка на форму отклика (http/https).": "Ariza shakliga havola (http/https).",
    "Переводы: `uz` обязателен, `ru` и `en` — по желанию (сайт покажет узбекский). При изменении переданный список заменяет все переводы.": "Tarjimalar: `uz` majburiy, `ru` va `en` — ixtiyoriy (sayt oʻzbekchasini koʻrsatadi). Oʻzgartirishda yuborilgan roʻyxat barcha tarjimalarni almashtiradi.",
    "`ACTIVE` — опубликовать сейчас на 5 дней; `SCHEDULED` — опубликовать в `publish_at` (обязательна, в будущем); `DRAFT` — черновик, на сайте не виден.": "`ACTIVE` — hozir 5 kunga chop etish; `SCHEDULED` — `publish_at` da chop etish (majburiy, kelajakda); `DRAFT` — qoralama, saytda koʻrinmaydi.",
    "Время публикации для `SCHEDULED`. Дата и время ISO 8601; без часового пояса — по Ташкенту (UTC+5).": "`SCHEDULED` uchun chop etish vaqti. Sana va vaqt ISO 8601; vaqt zonasisiz — Toshkent vaqti (UTC+5).",
    "Что видят сотрудники и сайт: черновик, ждёт публикации, на сайте или в архиве.": "Xodimlar va sayt koʻradigan holat: qoralama, chop etilishini kutmoqda, saytda yoki arxivda.",
    "Название должности, до 255 символов.": "Lavozim nomi, 255 belgigacha.",
    "Обязанности, требования, условия — обычный текст с переносами строк.": "Vazifalar, talablar, shartlar — qator koʻchirishli oddiy matn.",
    "`ACTIVE` — опубликовать сейчас на 5 дней (так же снова публикуется архивная); `SCHEDULED` + `publish_at` — отложить; `DRAFT` — снять с сайта в черновик; `ARCHIVED` — сразу в архив.": "`ACTIVE` — hozir 5 kunga chop etish (arxivdagisi ham shunday qayta chop etiladi); `SCHEDULED` + `publish_at` — kechiktirish; `DRAFT` — saytdan qoralamaga olish; `ARCHIVED` — darhol arxivga.",
    "Передаются только меняемые поля; `null` очищает необязательное поле.": "Faqat oʻzgaradigan maydonlar yuboriladi; `null` ixtiyoriy maydonni tozalaydi.",
}

UZ.update(ACT_UZ)
UZ.update(HR_UZ)
UZ.update(MONITORING_UZ)
UZ.update(YANGI_AVLOD_UZ)
UZ.update(VACANCY_UZ)

_CYRILLIC = re.compile(r"[А-Яа-яЁё]")


def _translate(node: Any, table: dict[str, str]) -> Any:
    if isinstance(node, str):
        return table.get(node, node)
    if isinstance(node, dict):
        return {key: _translate(value, table) for key, value in node.items()}
    if isinstance(node, list):
        return [_translate(item, table) for item in node]
    return node


def translate_openapi(
    spec: dict, table: dict[str, str] = UZ, description: str | None = None
) -> dict:
    """Возвращает копию OpenAPI-схемы с переведёнными строками."""
    translated = _translate(copy.deepcopy(spec), table)
    if description is not None:
        translated.setdefault("info", {})["description"] = description
    return translated


def untranslated(spec: dict) -> list[tuple[str, str]]:
    """Строки с кириллицей, оставшиеся в схеме (путь, строка) — для самопроверки."""
    found: list[tuple[str, str]] = []

    def walk(node: Any, path: str) -> None:
        if path == ".info.description":
            return  # пишется вручную целиком (содержит слово «Русский» в примечании о языке)
        if isinstance(node, str):
            if _CYRILLIC.search(node):
                found.append((path, node))
        elif isinstance(node, dict):
            for key, value in node.items():
                walk(value, f"{path}.{key}")
        elif isinstance(node, list):
            for index, value in enumerate(node):
                walk(value, f"{path}[{index}]")

    walk(spec, "")
    return found
