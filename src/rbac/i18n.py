"""Переводы каталога RBAC на узбекский и английский.

Русские названия — источник (`PERMISSIONS`, `MODULE_NAMES`, `ACTION_NAMES`, `ROLE_PRESETS`
в `src/rbac/permissions.py`); здесь — uz и en. Новое право, модуль или системная роль —
добавить перевод сюда, иначе тест `test_rbac_catalog_translated` упадёт.

В БД переводы прав и ролей лежат в `permission_translations` / `role_translations`;
миграция, которая добавляет права, должна заполнить и их переводы
(см. `fill_permission_translations` в `2026_11_23_rbac_translations.py`).
"""

from src.product.enums import Language
from src.rbac.permissions import (
    ACTION_NAMES,
    MODULE_NAMES,
    PERMISSIONS,
    ROLE_PRESETS,
    Action,
    Module,
)

# code -> {language: (name, description)}
PERMISSION_I18N: dict[str, dict[str, tuple[str, str]]] = {
    "users.create": {
        "uz": ("Foydalanuvchilarni yaratish", "Ichki foydalanuvchilarni yaratish"),
        "en": ("Create users", "Create internal users"),
    },
    "users.read": {
        "uz": ("Foydalanuvchilarni koʻrish", "Profillarni koʻrish, qidirish va saralash"),
        "en": ("View users", "View, search and filter profiles"),
    },
    "users.update": {
        "uz": ("Foydalanuvchilarni oʻzgartirish", "Rol va scope tayinlash, bloklash"),
        "en": ("Edit users", "Assign role and scope, block"),
    },
    "users.delete": {
        "uz": ("Foydalanuvchilarni oʻchirish", "Profillarni oʻchirish"),
        "en": ("Delete users", "Delete profiles"),
    },
    "roles.create": {
        "uz": ("Rollarni yaratish", "Rollar katalogini yuritish"),
        "en": ("Create roles", "Maintain the role catalog"),
    },
    "roles.read": {
        "uz": ("Rollarni koʻrish", "Rollar va huquqlar matritsasini koʻrish"),
        "en": ("View roles", "View roles and the permission matrix"),
    },
    "roles.update": {
        "uz": ("Rollarni oʻzgartirish", "Rol huquqlarini modullar boʻyicha sozlash"),
        "en": ("Edit roles", "Configure role permissions by module"),
    },
    "roles.delete": {
        "uz": ("Rollarni oʻchirish", "Foydalanuvchisiz rollarni oʻchirish"),
        "en": ("Delete roles", "Delete roles without users"),
    },
    "banks.create": {
        "uz": ("Banklarni qoʻshish", "Banklar katalogini yuritish"),
        "en": ("Add banks", "Maintain the bank catalog"),
    },
    "banks.read": {
        "uz": ("Banklarni koʻrish", "Hamkor banklar katalogi"),
        "en": ("View banks", "Partner bank catalog"),
    },
    "banks.update": {
        "uz": ("Banklarni oʻzgartirish", "Subyekt turi boʻyicha bank tanlash qoidalari"),
        "en": ("Edit banks", "Bank selection rules by subject type"),
    },
    "banks.delete": {
        "uz": ("Banklarni oʻchirish", "Banklarni nofaol qilish"),
        "en": ("Delete banks", "Deactivate banks"),
    },
    "products.create": {
        "uz": ("Mahsulotlarni yaratish", "Yangi mahsulot va mavjudining nusxasi"),
        "en": ("Create products", "New product or a copy of an existing one"),
    },
    "products.read": {
        "uz": (
            "Mahsulotlarni koʻrish",
            "Mahsulotlar katalogi; ariza beruvchi eʼlon qilinganlarini koʻradi",
        ),
        "en": ("View products", "Product catalog; applicants see published ones"),
    },
    "products.update": {
        "uz": (
            "Mahsulotlarni oʻzgartirish",
            "Nomlar, banklar, muddatlar, anketa bosqichlari va maydonlari",
        ),
        "en": ("Edit products", "Names, banks, dates, form stages and fields"),
    },
    "products.delete": {
        "uz": ("Mahsulotlarni oʻchirish", "Arizasi yoʻq mahsulotni oʻchirish"),
        "en": ("Delete products", "Delete a product without applications"),
    },
    "products.approve": {
        "uz": ("Mahsulotlarni eʼlon qilish", "Eʼlon qilish va eʼlondan olish"),
        "en": ("Publish products", "Publish and unpublish"),
    },
    "applications.create": {
        "uz": ("Ariza yaratish", "Ariza beruvchi tomonidan ariza topshirish"),
        "en": ("Create application", "Submission of an application by the applicant"),
    },
    "applications.read": {
        "uz": ("Arizalarni koʻrish", "Scope doirasidagi arizalarni koʻrish"),
        "en": ("View applications", "View applications within scope"),
    },
    "applications.update": {
        "uz": ("Arizani oʻzgartirish", "Qoralamani tahrirlash, qoʻshimcha soʻrash"),
        "en": ("Edit application", "Edit the draft, request additions"),
    },
    "applications.delete": {
        "uz": ("Arizani oʻchirish", "Qoralamani oʻchirish"),
        "en": ("Delete application", "Delete the draft"),
    },
    "applications.approve": {
        "uz": ("Kengashga yoʻnaltirish", "Arizani tayyorlash va Kengashga yuborish"),
        "en": ("Send to the Council", "Prepare and send the application to the Council"),
    },
    "fund_review.read": {
        "uz": (
            "Jamgʻarma ish oynasidagi arizalar",
            "Jamgʻarma arizalari roʻyxati, hisoblagichlari va kartochkalari (/fund/applications)",
        ),
        "en": (
            "Applications in the Fund workspace",
            "Fund application list, counters and cards (/fund/applications)",
        ),
    },
    "fund_review.approve": {
        "uz": (
            "Jamgʻarmaning ariza boʻyicha rad javobi",
            "Arizani Kengashgacha sababi bilan rad etish",
        ),
        "en": (
            "Fund rejection of an application",
            "Reject an application before the Council with a reason",
        ),
    },
    "scoring.read": {
        "uz": ("Skoringni koʻrish", "KATM natijasining toʻliq sabablari"),
        "en": ("View scoring", "Full reasons of the KATM result"),
    },
    "scoring.update": {
        "uz": ("Qayta skoring", "Texnik xatodan keyin qayta ishlash"),
        "en": ("Re-run scoring", "Reprocess after a technical error"),
    },
    "bank_review.read": {
        "uz": ("Bank arizalarini koʻrish", "Xodimning bankiga yoʻnaltirilgan arizalar"),
        "en": ("View bank applications", "Applications sent to the employee's bank"),
    },
    "bank_review.update": {
        "uz": ("Arizani bank tomonidan qabul qilish", "Arizani koʻrib chiqishga qabul qilish"),
        "en": ("Accept application by bank", "Accept the application for review"),
    },
    "bank_review.approve": {
        "uz": ("Bank qarori", "Sababi bilan maʼqullash yoki rad etish"),
        "en": ("Bank decision", "Approve or reject with a reason"),
    },
    "council_review.read": {
        "uz": ("Kengash arizalarini koʻrish", "Kengash aʼzosiga yoʻnaltirilgan arizalar"),
        "en": ("View Council applications", "Applications sent to the Council member"),
    },
    "council_review.approve": {
        "uz": ("Kengash qarori", "«Roziman» / «Rad etaman» sababi bilan"),
        "en": ("Council decision", "«Agree» / «Reject» with a reason"),
    },
    "allocation.create": {
        "uz": ("Resurs ajratilishini qayd etish", "Resurs ajratilganini kiritish"),
        "en": ("Record resource allocation", "Enter the fact of resource allocation"),
    },
    "allocation.read": {
        "uz": ("Resurs ajratilishini koʻrish", "Ajratish bosqichini koʻrish"),
        "en": ("View resource allocation", "View the allocation stage"),
    },
    "allocation.approve": {
        "uz": ("Arizani yakunlash", "Arizani COMPLETED holatiga oʻtkazish"),
        "en": ("Complete application", "Move the application to COMPLETED"),
    },
    "bulletins.create": {
        "uz": ("Byulletenlarni yaratish", "Kengash aʼzolari uchun yangi byulleten"),
        "en": ("Create bulletins", "New bulletin for Council members"),
    },
    "bulletins.read": {
        "uz": ("Byulletenlarni koʻrish", "Barcha byulletenlar va imzolanish holati"),
        "en": ("View bulletins", "All bulletins and signing status"),
    },
    "bulletins.update": {
        "uz": ("Byulletenlarni oʻzgartirish", "Byulleten maʼlumotlari, fayli va imzolash muddati"),
        "en": ("Edit bulletins", "Bulletin data, file and signing deadline"),
    },
    "bulletins.delete": {
        "uz": ("Byulletenlarni oʻchirish", "Yuborilmagan byulletenni oʻchirish"),
        "en": ("Delete bulletins", "Delete an unsent bulletin"),
    },
    "bulletins.approve": {
        "uz": ("Byulletenlarni yuborish", "Kengash aʼzolariga yuborish va bekor qilish"),
        "en": ("Send bulletins", "Send to Council members and cancel"),
    },
    "faq.create": {
        "uz": ("FAQ savollarini yaratish", "Sayt uchun yangi savol va javob"),
        "en": ("Create FAQ questions", "New question and answer for the website"),
    },
    "faq.read": {
        "uz": ("FAQ savollarini koʻrish", "Barcha savollar, saytdan yashirilganlari bilan"),
        "en": ("View FAQ questions", "All questions, including hidden ones"),
    },
    "faq.update": {
        "uz": ("FAQ savollarini oʻzgartirish", "Matn, tartib va saytda koʻrsatish"),
        "en": ("Edit FAQ questions", "Text, order and visibility on the website"),
    },
    "faq.delete": {
        "uz": ("FAQ savollarini oʻchirish", "Savolni oʻchirish"),
        "en": ("Delete FAQ questions", "Delete a question"),
    },
    "news.create": {
        "uz": ("Yangiliklarni yaratish", "Yangi yangilik: darhol, tanlangan vaqtda yoki qoralama"),
        "en": ("Create news", "New article: now, at a chosen time or as a draft"),
    },
    "news.read": {
        "uz": ("Yangiliklarni koʻrish", "Barcha yangiliklar, qoralama va kechiktirilganlari bilan"),
        "en": ("View news", "All news, including drafts and scheduled"),
    },
    "news.update": {
        "uz": ("Yangiliklarni oʻzgartirish", "Matn, sana, rasm va eʼlon qilish"),
        "en": ("Edit news", "Text, date, photo and publication"),
    },
    "news.delete": {
        "uz": ("Yangiliklarni oʻchirish", "Yangilikni rasmi bilan oʻchirish"),
        "en": ("Delete news", "Delete an article with its photo"),
    },
    "events.create": {
        "uz": ("Tadbirlarni yaratish", "Sayt uchun yangi tadbir"),
        "en": ("Create events", "New event for the website"),
    },
    "events.read": {
        "uz": ("Tadbirlarni koʻrish", "Barcha tadbirlar, yashirinlari bilan"),
        "en": ("View events", "All events, including hidden ones"),
    },
    "events.update": {
        "uz": ("Tadbirlarni oʻzgartirish", "Matn, sana va saytda koʻrsatish"),
        "en": ("Edit events", "Text, date and visibility on the website"),
    },
    "events.delete": {
        "uz": ("Tadbirlarni oʻchirish", "Tadbirni oʻchirish"),
        "en": ("Delete events", "Delete an event"),
    },
    "about.create": {
        "uz": (
            "«Biz haqimizda» boʻlimlarini yaratish",
            "«Biz haqimizda» sahifasining yangi boʻlimi",
        ),
        "en": ("Create «About us» sections", "New section of the «About us» page"),
    },
    "about.read": {
        "uz": ("«Biz haqimizda» boʻlimlarini koʻrish", "Barcha boʻlimlar, yashirinlari bilan"),
        "en": ("View «About us» sections", "All sections, including hidden ones"),
    },
    "about.update": {
        "uz": ("«Biz haqimizda» boʻlimlarini oʻzgartirish", "Matn, tartib va saytda koʻrsatish"),
        "en": ("Edit «About us» sections", "Text, order and visibility on the website"),
    },
    "about.delete": {
        "uz": ("«Biz haqimizda» boʻlimlarini oʻchirish", "Boʻlimni oʻchirish"),
        "en": ("Delete «About us» sections", "Delete a section"),
    },
    "council_profiles.create": {
        "uz": ("Kengash aʼzolarini saytga qoʻshish", "Kengash aʼzosining yangi kartochkasi"),
        "en": ("Add Council members to the website", "New Council member card"),
    },
    "council_profiles.read": {
        "uz": ("Saytdagi Kengash aʼzolarini koʻrish", "Barcha kartochkalar, yashirinlari bilan"),
        "en": ("View Council members on the website", "All cards, including hidden ones"),
    },
    "council_profiles.update": {
        "uz": ("Saytdagi Kengash aʼzolarini oʻzgartirish", "Maʼlumotlar, rasm, roʻyxatdagi oʻrni"),
        "en": ("Edit Council members on the website", "Details, photo, position in the list"),
    },
    "council_profiles.delete": {
        "uz": ("Kengash aʼzolarini saytdan oʻchirish", "Kartochkani rasmi bilan oʻchirish"),
        "en": ("Remove Council members from the website", "Delete a card with its photo"),
    },
    "leadership.create": {
        "uz": ("Rahbariyatni saytga qoʻshish", "Rahbarning yangi kartochkasi"),
        "en": ("Add leadership to the website", "New leader card"),
    },
    "leadership.read": {
        "uz": ("Saytdagi rahbariyatni koʻrish", "Barcha kartochkalar, yashirinlari bilan"),
        "en": ("View leadership on the website", "All cards, including hidden ones"),
    },
    "leadership.update": {
        "uz": ("Saytdagi rahbariyatni oʻzgartirish", "Maʼlumotlar, rasm, roʻyxatdagi oʻrni"),
        "en": ("Edit leadership on the website", "Details, photo, position in the list"),
    },
    "leadership.delete": {
        "uz": ("Rahbariyatni saytdan oʻchirish", "Kartochkani rasmi bilan oʻchirish"),
        "en": ("Remove leadership from the website", "Delete a card with its photo"),
    },
    "contacts.create": {
        "uz": ("Kontaktlarni saytga qoʻshish", "Tashkilotning yangi telefoni va/yoki emaili"),
        "en": ("Add contacts to the website", "New organization phone and/or email"),
    },
    "contacts.read": {
        "uz": ("Sayt kontaktlarini koʻrish", "Barcha kontaktlar, yashirinlari bilan"),
        "en": ("View website contacts", "All contacts, including hidden ones"),
    },
    "contacts.update": {
        "uz": ("Sayt kontaktlarini oʻzgartirish", "Telefon, email, tartib va saytda koʻrsatish"),
        "en": ("Edit website contacts", "Phone, email, order and visibility on the website"),
    },
    "contacts.delete": {
        "uz": ("Kontaktlarni saytdan oʻchirish", "Kontaktni oʻchirish"),
        "en": ("Delete website contacts", "Delete a contact"),
    },
    "testimonials.create": {
        "uz": ("Fikrlarni saytga qoʻshish", "Yangi fikr: rasm, F.I.Sh., matn"),
        "en": ("Add testimonials to the website", "New testimonial: photo, full name, text"),
    },
    "testimonials.read": {
        "uz": ("Saytdagi fikrlarni koʻrish", "Barcha fikrlar, yashirinlari bilan"),
        "en": ("View testimonials on the website", "All testimonials, including hidden ones"),
    },
    "testimonials.update": {
        "uz": ("Saytdagi fikrlarni oʻzgartirish", "Matn, rasm, tartib va koʻrsatish"),
        "en": ("Edit testimonials on the website", "Text, photo, order and visibility"),
    },
    "registry.create": {
        "uz": ("Loyihalar reestriga qoʻshish", "Yangi dastur yoki qoʻlda loyiha"),
        "en": ("Add to the project registry", "New programme or a manual project"),
    },
    "registry.read": {
        "uz": ("Reestr va tahlilni koʻrish", "Loyihalar, dasturlar, jami va kesimlar"),
        "en": ("View registry and analytics", "Projects, programmes, totals and breakdowns"),
    },
    "registry.update": {
        "uz": ("Loyihalar reestrini oʻzgartirish", "Dastur yoki loyiha maʼlumotlari"),
        "en": ("Edit the project registry", "Programme or project data"),
    },
    "registry.delete": {
        "uz": ("Loyihalar reestridan oʻchirish", "Loyihani yoki boʻsh dasturni oʻchirish"),
        "en": ("Delete from the project registry", "Delete a project or an empty programme"),
    },
    "registry.approve": {
        "uz": (
            "Reestrga Excel import qilish",
            "Boʻlim faylini yuklash, dastur maʼlumotlari almashadi",
        ),
        "en": (
            "Import Excel into the registry",
            "Upload the department file, replacing programme data",
        ),
    },
    "testimonials.delete": {
        "uz": ("Fikrlarni saytdan oʻchirish", "Fikrni rasmi bilan oʻchirish"),
        "en": ("Delete testimonials from the website", "Delete a testimonial with its photo"),
    },
    "contracts.create": {
        "uz": ("Shartnomalarni yaratish", "Ijrochi bilan yangi shartnoma"),
        "en": ("Create contracts", "New contract with a contractor"),
    },
    "contracts.read": {
        "uz": ("Shartnomalarni koʻrish", "Ijrochilarning barcha shartnomalari"),
        "en": ("View contracts", "All contractor contracts"),
    },
    "contracts.update": {
        "uz": ("Shartnomalarni oʻzgartirish", "Maʼlumotlar, muddat, rahbar, shartnomani yopish"),
        "en": ("Edit contracts", "Data, term, approver, closing the contract"),
    },
    "contracts.delete": {
        "uz": ("Shartnomalarni oʻchirish", "Dalolatnomasi yoʻq shartnomani oʻchirish"),
        "en": ("Delete contracts", "Delete a contract without reports"),
    },
    "acts.create": {
        "uz": ("Oʻz dalolatnomalarini tuzish", "Oʻz shartnomasi boʻyicha yangi dalolatnoma"),
        "en": ("Draft own reports", "New report under own contract"),
    },
    "acts.read": {
        "uz": ("Oʻz dalolatnomalarini koʻrish", "Oʻz shartnomalari va dalolatnomalari"),
        "en": ("View own reports", "Own contracts and reports"),
    },
    "acts.update": {
        "uz": ("Oʻz dalolatnomalarini oʻzgartirish", "Qatorlar, ilova, imzolash va yuborish"),
        "en": ("Edit own reports", "Rows, appendix, signing and submitting"),
    },
    "acts.delete": {
        "uz": ("Oʻz qoralamalarini oʻchirish", "Yuborilmagan dalolatnomani oʻchirish"),
        "en": ("Delete own drafts", "Delete a report that was not submitted"),
    },
    "act_review.read": {
        "uz": ("Ijrochilar dalolatnomalarini koʻrish", "Barcha dalolatnomalar va tarixi"),
        "en": ("View contractor reports", "All reports and their history"),
    },
    "act_review.approve": {
        "uz": (
            "Ijrochilar dalolatnomalarini tekshirish",
            "Qabul qilish, qayta ishlashga qaytarish va bekor qilish",
        ),
        "en": ("Review contractor reports", "Accept, return for changes and cancel"),
    },
    "act_signing.approve": {
        "uz": (
            "Dalolatnomalarni rahbar sifatida imzolash",
            "U rahbar boʻlgan shartnomalar dalolatnomalarini E-IMZO bilan imzolash",
        ),
        "en": (
            "Sign reports as approver",
            "E-IMZO signature of reports under contracts where they are the approver",
        ),
    },
    "hr_employees.create": {
        "uz": ('Xodim qoʻshish', 'Yangi shtat xodimi yoki FHSH mutaxassisi'),
        "en": ('Add employees', 'New staff employee or civil-contract specialist'),
    },
    "hr_employees.read": {
        "uz": ('Xodimlarni koʻrish', 'Xodimlar roʻyxati va portfoliosi'),
        "en": ('View employees', 'Employee list and portfolios'),
    },
    "hr_employees.update": {
        "uz": ('Xodimlarni oʻzgartirish', 'Maʼlumotlar, obyektivka, vazifalar, import'),
        "en": ('Edit employees', 'Data, CV, duties, import'),
    },
    "hr_employees.delete": {
        "uz": ('Xodimni oʻchirish', 'Xodim kartochkasini oʻchirish'),
        "en": ('Delete employees', 'Delete an employee record'),
    },
    "hr_pii.read": {
        "uz": ('Pasport maʼlumotlarini koʻrish', 'Xodim pasporti; har bir koʻrish jurnalga yoziladi'),
        "en": ('View passport data', 'Employee passport; every view is logged'),
    },
    "hr_pii.update": {
        "uz": ('Pasport maʼlumotlarini oʻzgartirish', 'Xodim pasportini kiritish va oʻzgartirish'),
        "en": ('Edit passport data', 'Enter and change an employee passport'),
    },
    "hr_files.create": {
        "uz": ('Xodim fayllarini yuklash', 'Diplomlar, sertifikatlar, skanlar'),
        "en": ('Upload employee files', 'Diplomas, certificates, scans'),
    },
    "hr_files.read": {
        "uz": ('Xodim fayllarini yuklab olish', 'Fayllarni koʻrish va yuklab olish'),
        "en": ('Download employee files', 'View and download files'),
    },
    "hr_files.delete": {
        "uz": ('Xodim fayllarini oʻchirish', 'Xodim faylini oʻchirish'),
        "en": ('Delete employee files', 'Delete an employee file'),
    },
    "hr_documents.create": {
        "uz": ('Kadr hujjatlarini tayyorlash', 'Shartnomalar, buyruqlar, tabellar'),
        "en": ('Generate HR documents', 'Contracts, orders, timesheets'),
    },
    "hr_documents.read": {
        "uz": ('Kadr hujjatlarini koʻrish', 'Jurnal va hujjatlarni yuklab olish'),
        "en": ('View HR documents', 'Log and document downloads'),
    },
    "hr_documents.delete": {
        "uz": ('Kadr hujjatlarini oʻchirish', 'Tayyorlangan hujjatni oʻchirish'),
        "en": ('Delete HR documents', 'Delete a generated document'),
    },
    "hr_templates.create": {
        "uz": ('Shablon qoʻshish', 'Word / Excel shablonini yuklash'),
        "en": ('Add templates', 'Upload a Word / Excel template'),
    },
    "hr_templates.read": {
        "uz": ('Shablonlarni koʻrish', 'Hujjat shablonlari katalogi'),
        "en": ('View templates', 'Document template catalog'),
    },
    "hr_templates.update": {
        "uz": ('Shablonlarni oʻzgartirish', 'Shablon fayli va maydonlarini almashtirish'),
        "en": ('Edit templates', 'Replace template file and fields'),
    },
    "hr_templates.delete": {
        "uz": ('Shablonni oʻchirish', 'Oʻz shablonini oʻchirish'),
        "en": ('Delete templates', 'Delete a custom template'),
    },
    "hr_tasks.create": {
        "uz": ('Topshiriq berish', 'Xodim yoki boʻlimga yangi topshiriq'),
        "en": ('Create tasks', 'New task for an employee or department'),
    },
    "hr_tasks.read": {
        "uz": ('Topshiriqlarni koʻrish', 'Topshiriqlar va ijro dashbordi'),
        "en": ('View tasks', 'Tasks and completion dashboard'),
    },
    "hr_tasks.update": {
        "uz": ('Topshiriqlarni oʻzgartirish', 'Muddat, ijrochi, holat, foiz'),
        "en": ('Edit tasks', 'Due date, assignee, status, percent'),
    },
    "hr_tasks.delete": {
        "uz": ('Topshiriqni oʻchirish', 'Topshiriqni oʻchirish'),
        "en": ('Delete tasks', 'Delete a task'),
    },
    "hr_attendance.read": {
        "uz": ('Tabelni koʻrish', 'Davomat va tabel'),
        "en": ('View timesheet', 'Attendance and timesheet'),
    },
    "hr_attendance.update": {
        "uz": ('Tabelni oʻzgartirish', 'Verifix bilan sinxronlash va qoʻlda tuzatish'),
        "en": ('Edit timesheet', 'Verifix sync and manual corrections'),
    },
    "hr_ai.create": {
        "uz": ('Kadrlar AI yordamchisi', 'Matn va ovoz orqali buyruqlar, namuna asosida hujjat'),
        "en": ('HR AI assistant', 'Text and voice commands, documents from a sample'),
    },
    "hr_settings.read": {
        "uz": ('Kadr maʼlumotnomalarini koʻrish', 'Boʻlimlar, lavozimlar, bayramlar'),
        "en": ('View HR reference data', 'Departments, positions, holidays'),
    },
    "hr_settings.update": {
        "uz": ('Kadr maʼlumotnomalarini oʻzgartirish', 'Boʻlimlar, lavozimlar, bayramlar'),
        "en": ('Edit HR reference data', 'Departments, positions, holidays'),
    },
    "monitoring.read": {
        "uz": (
            "«Koʻmak» monitoringini koʻrish",
            "Google Sheets dagi portfel, toʻlovlar, qarzdorlik va qarz oluvchilar",
        ),
        "en": (
            "View Komak monitoring",
            "Portfolio, payments, arrears and borrowers from Google Sheets",
        ),
    },
    "yangi_avlod.read": {
        "uz": (
            "«Yangi avlod» arizalarini koʻrish",
            "Saytdagi «Bizga qoʻshiling» arizalari: F.I.Sh., telefon, oʻzi va biznesi haqida",
        ),
        "en": (
            "View «Yangi avlod» requests",
            "«Join us» requests from the website: name, phone, about the person and the business",
        ),
    },
    "yangi_avlod.update": {
        "uz": ("«Yangi avlod» arizalarini koʻrib chiqish", "Ariza holati va xodim izohi"),
        "en": ("Process «Yangi avlod» requests", "Request status and staff note"),
    },
    "yangi_avlod.delete": {
        "uz": ("«Yangi avlod» arizalarini oʻchirish", "Arizani oʻchirish (spam, takror)"),
        "en": ("Delete «Yangi avlod» requests", "Delete a request (spam, duplicate)"),
    },
    "vacancies.create": {
        "uz": (
            "Boʻsh ish oʻrinlarini yaratish",
            "Yangi eʼlon: hozir 5 kunga, keyinroq yoki qoralama",
        ),
        "en": ("Create vacancies", "New vacancy: now for 5 days, later or as a draft"),
    },
    "vacancies.read": {
        "uz": ("Boʻsh ish oʻrinlarini koʻrish", "Barcha eʼlonlar, qoralama va arxiv bilan"),
        "en": ("View vacancies", "All vacancies, including drafts and archive"),
    },
    "vacancies.update": {
        "uz": (
            "Boʻsh ish oʻrinlarini oʻzgartirish",
            "Matn, shartlar, qayta eʼlon qilish va arxivlash",
        ),
        "en": ("Edit vacancies", "Text, conditions, republishing and archiving"),
    },
    "vacancies.delete": {
        "uz": ("Boʻsh ish oʻrinlarini oʻchirish", "Eʼlonni oʻchirish"),
        "en": ("Delete vacancies", "Delete a vacancy"),
    },
    "treasury.read": {
        "uz": (
            "Gʻazna hisoblarini koʻrish",
            "Jamgʻarma shaxsiy hisob raqamlari boʻyicha yillik dashbord, koʻchirmalar va operatsiyalar",
        ),
        "en": (
            "View treasury accounts",
            "Annual dashboard, statements and transactions of the Fund's treasury accounts",
        ),
    },
    "treasury.create": {
        "uz": ("Gʻazna koʻchirmalarini yuklash", "Hisoblar boʻyicha .xlsx / .xlsm koʻchirmalarni yuklash"),
        "en": ("Upload treasury statements", "Upload .xlsx / .xlsm account exports"),
    },
    "treasury.update": {
        "uz": ("Gʻazna hisoblarini oʻzgartirish", "Dashborddagi hisob nomi"),
        "en": ("Edit treasury accounts", "Account name on the dashboard"),
    },
    "treasury.delete": {
        "uz": ("Gʻazna koʻchirmalarini oʻchirish", "Koʻchirmani operatsiyalari bilan oʻchirish"),
        "en": ("Delete treasury statements", "Delete a statement with its transactions"),
    },
    "task_settings.update": {
        "uz": (
            "Vazifalar sozlamalari",
            "Ish kalendari, eslatmalar, vazifa va hisobot qoidalari, KPI ulushlari, bildirishnomalar",
        ),
        "en": (
            "Task settings",
            "Work calendar, reminders, task and report rules, KPI weights, notifications",
        ),
    },
    "tasks.create": {
        "uz": ("Vazifa berish", "Boshqa xodimlarga vazifa biriktirish"),
        "en": ("Assign tasks", "Assign tasks to other people"),
    },
    "tasks.read": {
        "uz": (
            "Barcha vazifa va hisobotlarni koʻrish",
            "Barcha xodimlarning vazifalari, kunlik hisobotlari, jamoa doskasi va KPI",
        ),
        "en": (
            "View all tasks and reports",
            "Everyone's tasks and daily reports, the team board and KPI",
        ),
    },
    "tasks.update": {
        "uz": (
            "Istalgan vazifani oʻzgartirish",
            "Istalgan vazifaning muddati, ijrochisi, tekshiruvchisi; hisobotlarga izoh",
        ),
        "en": (
            "Edit any task",
            "Deadline, assignee and reviewer of any task; comments on reports",
        ),
    },
    "tasks.delete": {
        "uz": ("Vazifalarni oʻchirish", "Istalgan vazifani oʻchirish"),
        "en": ("Delete tasks", "Delete any task"),
    },
    "tasks.approve": {
        "uz": (
            "Vazifa va hisobotlarni baholash",
            "Tekshiruvdagi istalgan vazifaga 0–100% baho va kunlik hisobotlarni baholash",
        ),
        "en": (
            "Grade tasks and reports",
            "Grade any task in review 0–100% and rate daily reports",
        ),
    },
    "tasks.reject": {
        "uz": (
            "Vazifani rad etish (Rahbar qaytardi)",
            "Tekshiruvdagi vazifani sabab bilan ijrochiga qaytarish, rahbar nomidan ham",
        ),
        "en": (
            "Reject tasks (returned by head)",
            "Return a task in review to the assignee with a reason, also on the head's behalf",
        ),
    },
}

MODULE_I18N: dict[str, dict[str, str]] = {
    Module.USERS: {"uz": "Foydalanuvchilar", "en": "Users"},
    Module.ROLES: {"uz": "Rollar va huquqlar", "en": "Roles and permissions"},
    Module.BANKS: {"uz": "Banklar katalogi", "en": "Bank catalog"},
    Module.PRODUCTS: {"uz": "Mahsulotlar", "en": "Products"},
    Module.APPLICATIONS: {"uz": "Arizalar", "en": "Applications"},
    Module.FUND_REVIEW: {
        "uz": "Jamgʻarma ish oynasi (arizalar)",
        "en": "Fund workspace (applications)",
    },
    Module.SCORING: {"uz": "KATM skoringi", "en": "KATM scoring"},
    Module.BANK_REVIEW: {"uz": "Bank bosqichi", "en": "Bank stage"},
    Module.COUNCIL_REVIEW: {"uz": "Kengash bosqichi", "en": "Council stage"},
    Module.ALLOCATION: {"uz": "Resurs ajratish", "en": "Resource allocation"},
    Module.BULLETINS: {"uz": "Kengash byulletenlari", "en": "Council bulletins"},
    Module.FAQ: {"uz": "Sayt FAQ", "en": "Website FAQ"},
    Module.NEWS: {"uz": "Sayt yangiliklari", "en": "Website news"},
    Module.EVENTS: {"uz": "Sayt tadbirlari", "en": "Website events"},
    Module.ABOUT: {"uz": "«Biz haqimizda» sahifasi", "en": "«About us» page"},
    Module.COUNCIL_PROFILES: {
        "uz": "Saytdagi Kengash aʼzolari",
        "en": "Council members on the website",
    },
    Module.LEADERSHIP: {"uz": "Saytdagi rahbariyat", "en": "Leadership on the website"},
    Module.CONTACTS: {"uz": "Saytdagi kontaktlar", "en": "Contacts on the website"},
    Module.TESTIMONIALS: {"uz": "Saytdagi fikrlar", "en": "Testimonials on the website"},
    Module.REGISTRY: {"uz": "Loyihalar reestri va tahlil", "en": "Project registry and analytics"},
    Module.CONTRACTS: {"uz": "Ijrochilar shartnomalari", "en": "Contractor contracts"},
    Module.ACTS: {"uz": "Mening dalolatnomalarim", "en": "My work reports"},
    Module.ACT_REVIEW: {"uz": "Dalolatnomalarni tekshirish", "en": "Work report review"},
    Module.ACT_SIGNING: {"uz": "Dalolatnomalarni rahbar imzolashi", "en": "Approver signing"},
    Module.HR_EMPLOYEES: {"uz": "Kadrlar: xodimlar", "en": "HR: employees"},
    Module.HR_PII: {"uz": "Kadrlar: pasport maʼlumotlari", "en": "HR: passport data"},
    Module.HR_FILES: {"uz": "Kadrlar: xodim fayllari", "en": "HR: employee files"},
    Module.HR_DOCUMENTS: {"uz": "Kadrlar: kadr hujjatlari", "en": "HR: HR documents"},
    Module.HR_TEMPLATES: {"uz": "Kadrlar: hujjat shablonlari", "en": "HR: document templates"},
    Module.HR_TASKS: {"uz": "Kadrlar: topshiriqlar", "en": "HR: tasks"},
    Module.HR_ATTENDANCE: {"uz": "Kadrlar: tabel va Verifix", "en": "HR: timesheet and Verifix"},
    Module.HR_AI: {"uz": "Kadrlar: AI yordamchi", "en": "HR: AI assistant"},
    Module.HR_SETTINGS: {
        "uz": "Kadrlar: boʻlimlar, lavozimlar, bayramlar",
        "en": "HR: departments, positions, holidays",
    },
    Module.MONITORING: {
        "uz": "«Koʻmak» monitoringi (Google Sheets)",
        "en": "Komak monitoring (Google Sheets)",
    },
    Module.YANGI_AVLOD: {
        "uz": "«Yangi avlod tadbirkorlari» arizalari",
        "en": "«Yangi avlod tadbirkorlari» requests",
    },
    Module.VACANCIES: {"uz": "Saytdagi boʻsh ish oʻrinlari", "en": "Website vacancies"},
    Module.TREASURY: {"uz": "Buxgalteriya: gʻazna hisoblari", "en": "Accounting: treasury accounts"},
    Module.TASKS: {"uz": "Vazifalar, kunlik hisobotlar va KPI", "en": "Tasks, daily reports and KPI"},
    Module.TASK_SETTINGS: {"uz": "Vazifalar: modul sozlamalari", "en": "Tasks: module settings"},
}

ACTION_I18N: dict[str, dict[str, str]] = {
    Action.CREATE: {"uz": "Yaratish", "en": "Create"},
    Action.READ: {"uz": "Koʻrish", "en": "View"},
    Action.UPDATE: {"uz": "Oʻzgartirish", "en": "Edit"},
    Action.DELETE: {"uz": "Oʻchirish", "en": "Delete"},
    Action.APPROVE: {"uz": "Tasdiqlash / qaror", "en": "Approve / decide"},
}

# Системные роли: code -> {language: (name, description)}
ROLE_I18N: dict[str, dict[str, tuple[str, str]]] = {
    "SUPER_ADMIN": {
        "uz": (
            "Super Admin",
            "Platformani boshqarish: foydalanuvchilar, RBAC, maʼlumotnomalar, audit",
        ),
        "en": ("Super Admin", "Platform management: users, RBAC, reference data, audit"),
    },
    "FUND_OPERATOR": {
        "uz": (
            "Jamgʻarma operatori",
            "Jamgʻarmaning kundalik jarayonlari: arizalar, Kengash, moliyalashtirish",
        ),
        "en": ("Fund operator", "Day-to-day Fund processes: applications, Council, financing"),
    },
    "BANK_EMPLOYEE": {
        "uz": ("Bankning masʼul xodimi", "Faqat uning bankiga yoʻnaltirilgan arizalar"),
        "en": ("Responsible bank employee", "Only applications sent to their bank"),
    },
    "COUNCIL_MEMBER": {
        "uz": ("Kengash aʼzosi", "Faqat unga yoʻnaltirilgan arizalar"),
        "en": ("Council member", "Only applications assigned to them"),
    },
    "MARKETING": {
        "uz": (
            "Marketing",
            "Sayt kontenti: yangiliklar, tadbirlar, FAQ, «Biz haqimizda», Kengash aʼzolari, "
            "rahbariyat, kontaktlar va fikrlar",
        ),
        "en": (
            "Marketing",
            "Website content: news, events, FAQ, «About us», Council members, leadership, "
            "contacts and testimonials",
        ),
    },
    "CONTRACTOR": {
        "uz": ("Ijrochi", "Shartnoma boʻyicha ijrochi: oʻz shartnomalari va dalolatnomalari"),
        "en": ("Contractor", "Contractor under a contract: own contracts and work reports"),
    },
    "HR_MANAGER": {
        "uz": (
            "Kadrlar boʻyicha mutaxassis",
            "Kadrlar: xodimlar, pasport maʼlumotlari, hujjatlar, shablonlar, topshiriqlar, "
            "tabel, AI",
        ),
        "en": (
            "HR manager",
            "HR: employees, passport data, documents, templates, tasks, timesheet, AI",
        ),
    },
    "HR_OPERATOR": {
        "uz": (
            "Kadrlar operatori",
            "Xodim maʼlumotlarini kiritish va hujjat tayyorlash, pasport maʼlumotlarisiz",
        ),
        "en": ("HR operator", "Enter employee data and generate documents, no passport data"),
    },
    "EMPLOYEE": {
        "uz": (
            "Xodim",
            "staff.yoshlarfondi.uz shaxsiy kabineti: oʻz profili, topshiriqlari, hujjatlari, "
            "tabeli",
        ),
        "en": (
            "Employee",
            "staff.yoshlarfondi.uz self-service: own profile, tasks, documents, timesheet",
        ),
    },
    "APPLICANT": {
        "uz": ("Ariza beruvchi", "Faqat oʻz profili va oʻz arizalari"),
        "en": ("Applicant", "Only own profile and own applications"),
    },
}


def permission_translations(code: str, ru_name: str, ru_description: str | None) -> dict:
    """{language: (name, description)} для права; нет перевода — русский текст."""
    i18n = PERMISSION_I18N.get(code, {})
    ru = PERMISSIONS.get(code, (ru_name, ru_description or ""))
    return {
        Language.RU: ru,
        Language.UZ: i18n.get("uz", ru),
        Language.EN: i18n.get("en", ru),
    }


def role_translations(code: str, ru_name: str, ru_description: str | None) -> dict:
    """{language: (name, description)} для роли: системная — из каталога, своя — русский текст."""
    preset = ROLE_PRESETS.get(code)
    ru = (preset[0], preset[1]) if preset else (ru_name, ru_description)
    i18n = ROLE_I18N.get(code, {})
    return {
        Language.RU: ru,
        Language.UZ: i18n.get("uz", ru),
        Language.EN: i18n.get("en", ru),
    }


def module_translations(module: str) -> dict[Language, str]:
    i18n = MODULE_I18N.get(module, {})
    ru = MODULE_NAMES.get(module, module)
    return {
        Language.RU: ru,
        Language.UZ: i18n.get("uz", ru),
        Language.EN: i18n.get("en", ru),
    }


def action_translations(action: str) -> dict[Language, str]:
    i18n = ACTION_I18N.get(action, {})
    ru = ACTION_NAMES.get(action, action)
    return {
        Language.RU: ru,
        Language.UZ: i18n.get("uz", ru),
        Language.EN: i18n.get("en", ru),
    }


def missing_translations() -> list[str]:
    """Что в каталоге без перевода на uz / en — для теста."""
    missing = [f"permission:{code}" for code in PERMISSIONS if code not in PERMISSION_I18N]
    missing += [f"module:{m.value}" for m in Module if m not in MODULE_I18N]
    missing += [f"action:{a.value}" for a in Action if a not in ACTION_I18N]
    missing += [f"role:{code}" for code in ROLE_PRESETS if code not in ROLE_I18N]
    return missing
